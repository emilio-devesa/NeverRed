import Foundation
import NeverRedCore
import Testing

@testable import NeverRedUI

@Suite("Borradores")
struct DraftTests {
    // MARK: Asiento rápido

    /// Código de cuenta y lado de cada línea.
    private func summary(_ content: BalancedLines, _ ledger: Ledger) -> [String] {
        content.lines.map { "\(ledger.account($0.account)?.code ?? "?") \($0.side)" }
    }

    @Test(arguments: [
        (QuickEntryDraft.Kind.expense, ["601 debit", "572 credit"]),
        (.income, ["572 debit", "700 credit"]),
        (.transfer, ["573 debit", "572 credit"]),
    ])
    func quickEntryDirections(kind: QuickEntryDraft.Kind, expected: [String]) throws {
        let ledger = try sampleLedger()
        var draft = try QuickEntryDraft(kind: kind, day: day("2026-12-15"), ledger: ledger)
        #expect(draft.amount.isEmpty)
        #expect(draft.issue == .missingAmount)
        draft.amount = "12,50"
        #expect(draft.issue == .missingDescription)
        draft.description = "x"
        #expect(draft.issue == nil)
        let content = try draft.content()
        #expect(summary(content, ledger) == expected)
        #expect(content.total == Money(cents: 1250))
    }

    @Test func quickEntryIssues() throws {
        let ledger = try sampleLedger()
        var draft = try QuickEntryDraft(kind: .transfer, day: day("2026-12-15"), ledger: ledger)
        draft.description = "x"
        for (text, issue) in [
            ("0", DraftIssue.missingAmount), ("1.234", .amount(.ambiguousSeparator)),
            ("1,005", .amount(.ambiguousSeparator)), ("1e3", .amount(.malformed)),
            ("-5", .amount(.negative)),
        ] {
            draft.amount = text
            #expect(draft.issue == issue, "\(text)")
        }
        draft.amount = "5"
        draft.destination = draft.source
        #expect(draft.issue == .sameAccount)
        draft.destination = nil
        #expect(draft.issue == .missingAccount)
    }

    @Test func suggestionsSurviveAChangedPlan() throws {
        var ledger = try sampleLedger()
        try ledger.removeAccount(ledger.id("601"))
        let draft = try QuickEntryDraft(kind: .expense, day: day("2026-12-15"), ledger: ledger)
        #expect(draft.destination == (try ledger.id("600")))
        let empty = try QuickEntryDraft(kind: .expense, day: day("2026-12-15"), ledger: Ledger())
        #expect(empty.destination == nil)
    }

    // MARK: Asiento completo

    @Test func fullEntryNeedsToBalance() throws {
        let ledger = try sampleLedger()
        var draft = try EntryDraft(day: day("2026-12-15"), ledger: ledger)
        #expect(draft.lines.map(\.side) == [.debit, .credit])
        #expect(draft.issue == .ledger(.tooFewLines))
        draft.lines[0].amount = "10"
        draft.lines[1].amount = "9,99"
        #expect(
            draft.issue
                == .ledger(.unbalanced(debit: Money(cents: 1000), credit: Money(cents: 999))))
        #expect(draft.total(.debit) == Money(cents: 1000))
        #expect(draft.total(.credit) == Money(cents: 999))
        draft.lines[1].amount = "10,00"
        #expect(draft.issue == .missingDescription)
        draft.description = " \n"
        #expect(draft.issue == .missingDescription)
        draft.description = "x"
        #expect(draft.issue == nil)

        // Una línea sin importe se ignora; con importe necesita cuenta.
        draft.lines.append(.init(side: .debit))
        #expect(try draft.content().lines.count == 2)
        draft.lines[2].amount = "1"
        #expect(draft.issue == .missingAccount)
        draft.lines[2].amount = "x"
        #expect(draft.issue == .amount(.malformed))
    }

    /// Abrir un asiento para editarlo y guardarlo sin tocar nada no lo cambia.
    @Test(arguments: [",", "."])
    func editingRoundTrip(separator: String) throws {
        var ledger = try sampleLedger()
        for cents: Int64 in [1, 10, 100, 123_400, 123_456, 100_000_000, Money.maximumAmount.cents] {
            let entry = try ledger.spend(cents, on: "2026-12-01", "x")
            let draft = EntryDraft(
                entry: entry, day: entry.day, description: entry.description, separator: separator)
            #expect(try draft.content() == entry.content, "\(cents)")
        }
    }

    /// La 2.9.1 no ofrecía la cuenta archivada y podía cambiarla por otra.
    @Test func archivedAccountIsKeptWhenEditing() throws {
        var ledger = try sampleLedger()
        let entry = try ledger.spend(100, on: "2026-12-01", "x")
        let food = try ledger.id("601")
        #expect(try ledger.removeAccount(food) == .archived)
        let draft = EntryDraft(entry: entry, day: entry.day, description: "x", separator: ",")
        #expect(draft.lines.first?.account == food)
        #expect(ledger.selectableAccounts(keeping: food).contains { $0.id == food })
        #expect(!ledger.selectableAccounts(keeping: nil).contains { $0.id == food })
        #expect(ledger.suggestedAccount(.expense, code: "601") != food)
    }

    // MARK: Bienvenida

    @Test func welcomeRejectsBadAmounts() throws {
        var draft = WelcomeDraft()
        let today = try day("2026-12-15")
        #expect(try draft.document(on: today, openingDescription: "A").ledger.entries.isEmpty)
        draft.bank = "1.234"
        #expect(throws: DraftIssue.amount(.ambiguousSeparator)) {
            try draft.document(on: today, openingDescription: "A")
        }
        draft.bank = "10"
        draft.debt = "30"
        let document = try draft.document(on: today, openingDescription: "A")
        #expect(document.ledger.typeTotals().netWorth == Money(cents: -2000))
        #expect(document.ledger.entries.first?.description == "A")
        #expect(document.ledger.entries.first?.day == today)
    }
}
