import Testing

@testable import NeverRedCore

@Suite("Simuladores")
struct SimulationsTests {
    /// Mismas cifras que la 2.9.1, céntimo a céntimo, y mismos rechazos.
    @Test(arguments: Fixtures.accounting.simulations.loans)
    func loanParity(_ item: LoanCase) throws {
        let quote = try? LoanQuote(
            principal: Money(cents: item.amount), annualRate: item.rate, years: item.years)
        guard let expected = item.result else {
            #expect(quote == nil)
            return
        }
        let actual = try #require(quote)
        #expect(actual.monthlyPayment.cents == expected.monthly)
        #expect(actual.total.cents == expected.total)
        #expect(actual.interest.cents == expected.interest)
        #expect(
            actual.years.map { [Int64($0.number), $0.principal.cents, $0.interest.cents] }
                == expected.years)
    }

    @Test(arguments: Fixtures.accounting.simulations.savings)
    func savingsParity(_ item: SavingsCase) throws {
        let growth = try? SavingsGrowth(
            initial: Money(cents: item.initial), monthly: Money(cents: item.monthly),
            annualRate: item.rate, years: item.years)
        guard let expected = item.result else {
            #expect(growth == nil)
            return
        }
        let actual = try #require(growth)
        #expect(actual.contributed.cents == expected.contributed)
        #expect(actual.finalValue.cents == expected.value)
        #expect(actual.gain.cents == expected.gain)
        #expect(
            actual.years.map { [Int64($0.number), $0.contributed.cents, $0.value.cents] }
                == expected.years)
    }

    /// Valores de referencia de la especificación, para leerlos sin el archivo.
    @Test func knownValues() throws {
        let loan = try LoanQuote(principal: Money(cents: 12_000_000), annualRate: 3, years: 25)
        #expect(loan.monthlyPayment.cents == 56_905)
        #expect(loan.yearlyPayment.cents == 682_860)
        #expect(loan.years.reduce(0) { $0 + $1.principal.cents } == 12_000_000)

        let savings = try SavingsGrowth(
            initial: Money(cents: 1_000_000), monthly: Money(cents: 20_000), annualRate: 5,
            years: 10)
        #expect(savings.contributed.cents == 3_400_000)
        #expect(savings.finalValue.cents == 4_752_656)
        #expect(savings.years.count == 10)
    }

    @Test func errorsNameTheProblem() {
        let amount = Money(cents: 100_000)
        func loan(_ principal: Money, _ rate: Double, _ years: Int) -> SimulationError? {
            do throws(SimulationError) {
                _ = try LoanQuote(principal: principal, annualRate: rate, years: years)
                return nil
            } catch { return error }
        }
        #expect(loan(.zero, 3, 5) == .amountOutOfRange)
        #expect(loan(amount, 100.5, 5) == .rateOutOfRange)
        #expect(loan(amount, .nan, 5) == .rateOutOfRange)
        #expect(loan(amount, 3, 0) == .yearsOutOfRange)
        #expect(loan(amount, 3, 50) == nil)
        #expect(throws: SimulationError.contributionOutOfRange) {
            try SavingsGrowth(
                initial: amount, monthly: Money(cents: 1_000_000_001), annualRate: 3, years: 5)
        }
    }

    /// La 2.9.1 enseña cifras de 30 dígitos. Aquí no caben y se avisa.
    @Test func hugeResultsAreReported() {
        #expect(throws: SimulationError.resultTooLarge) {
            try SavingsGrowth(
                initial: SimulationLimits.amount, monthly: SimulationLimits.contribution,
                annualRate: 100, years: 50)
        }
        // A un lado y a otro del mayor importe: 9,7 y 10,2 billones.
        func final(_ rate: Double) throws -> Money {
            try SavingsGrowth(
                initial: SimulationLimits.amount, monthly: .zero, annualRate: rate, years: 50
            ).finalValue
        }
        #expect(throws: Never.self) { try final(18.5) }
        #expect(throws: SimulationError.resultTooLarge) { try final(18.6) }
    }
}
