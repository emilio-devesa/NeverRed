import Foundation
import NeverRedCore
import Testing

@testable import NeverRedUI

@Suite("Simuladores en pantalla")
struct SimulationDraftTests {
    private func issue(_ draft: LoanDraft) -> SimulationIssue? {
        do throws(SimulationIssue) {
            _ = try draft.quote()
            return nil
        } catch { return error }
    }

    private func issue(_ draft: SavingsDraft) -> SimulationIssue? {
        do throws(SimulationIssue) {
            _ = try draft.growth()
            return nil
        } catch { return error }
    }

    /// Los de la 2.9.1, con sus resultados.
    @Test func startingValues() throws {
        #expect(try LoanDraft().quote().monthlyPayment.cents == 56_905)
        #expect(try SavingsDraft().growth().finalValue.cents == 4_752_656)
    }

    @Test(arguments: ["3,25", "3.25", " 3,25 ", "03,250"])
    func ratesAcceptCommaAndPoint(_ text: String) throws {
        let expected = try LoanQuote(
            principal: Money(cents: 12_000_000), annualRate: 3.25, years: 25)
        #expect(try LoanDraft(rate: text).quote() == expected)
        // Tres decimales son corrientes en un TIN y no son miles.
        #expect(issue(LoanDraft(rate: "2,375")) == nil)
    }

    @Test(arguments: ["", " ", "-1", "1e1", "0x3", "3,", ",5", "1,2,3", "3 %", "٣", "inf", "nan"])
    func malformedRates(_ text: String) {
        #expect(issue(LoanDraft(rate: text)) == .rate)
        #expect(issue(SavingsDraft(rate: text)) == .rate)
    }

    @Test(arguments: ["", "2,5", "-3", "diez", "+5", "99999999999999999999"])
    func malformedYears(_ text: String) {
        #expect(issue(LoanDraft(years: text)) == .years)
        #expect(issue(SavingsDraft(years: text)) == .years)
    }

    @Test func amounts() throws {
        #expect(issue(LoanDraft(amount: "")) == .amount(.empty))
        #expect(issue(LoanDraft(amount: "0")) == .amount(.empty))
        #expect(issue(LoanDraft(amount: "120.000")) == .amount(.ambiguousSeparator))
        #expect(issue(LoanDraft(amount: "1000000000,01")) == .simulation(.amountOutOfRange))
        #expect(issue(SavingsDraft(initial: "-1")) == .amount(.negative))
        #expect(issue(SavingsDraft(monthly: "10000000,01")) == .simulation(.contributionOutOfRange))
        let empty = try SavingsDraft(initial: "", monthly: "").growth()
        #expect(empty.finalValue == .zero)
    }

    @Test func limitsAreChecked() {
        #expect(issue(LoanDraft(rate: "100,01")) == .simulation(.rateOutOfRange))
        #expect(issue(LoanDraft(years: "51")) == .simulation(.yearsOutOfRange))
        #expect(
            issue(SavingsDraft(initial: "1000000000", rate: "100", years: "50"))
                == .simulation(.resultTooLarge))
    }

    @Test func everyProblemHasAMessage() {
        let issues: [SimulationIssue] = [
            .amount(.empty), .amount(.negative), .rate, .years, .simulation(.amountOutOfRange),
            .simulation(.contributionOutOfRange), .simulation(.resultTooLarge),
        ]
        let texts = issues.map { String(localized: $0.message) }
        #expect(Set(texts).count == issues.count)
        #expect(texts.allSatisfy { $0.contains(" ") && $0.hasSuffix(".") })
    }

    @Test func yearsOfTheChart() throws {
        let loan = try LoanDraft().quote().simulatedYears
        #expect(loan.count == 25)
        #expect(loan[0].base > .zero && loan[0].top > loan[24].top)
        #expect(loan.allSatisfy { $0.total.cents == 682_860 })
        let savings = try SavingsDraft().growth().simulatedYears
        #expect(savings.allSatisfy { $0.base.cents + $0.top.cents == $0.total.cents })
        #expect(savings.last?.total.cents == 4_752_656)
    }

    @Test func axisNeverShowsMoreThanSixYears() throws {
        for count in SimulationLimits.years {
            let years = try SavingsDraft(years: String(count)).growth().simulatedYears
            #expect((1...6).contains(years.axisYears.count))
            #expect(Set(years.axisYears).isSubset(of: years.map(\.id)))
        }
        #expect(try SavingsDraft(years: "10").growth().simulatedYears.axisYears.last == "10")
    }

    /// Importar conserva lo escrito; borrarlo todo lo devuelve a su inicio.
    @MainActor @Test func navigationKeepsTheDrafts() throws {
        let month = try #require(CalendarMonth(iso: "2026-12"))
        let navigator = Navigator(month: month)
        navigator.loan.amount = "5000"
        navigator.savings.years = "3"
        navigator.toolsPath = [.loan]
        navigator.closeAll()
        #expect(navigator.toolsPath.isEmpty)
        #expect(navigator.loan.amount == "5000")
        navigator.reset(month: month)
        #expect(navigator.loan == LoanDraft())
        #expect(navigator.savings == SavingsDraft())
    }
}
