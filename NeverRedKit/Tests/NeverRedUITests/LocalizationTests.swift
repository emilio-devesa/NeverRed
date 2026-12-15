import Foundation
import NeverRedCore
import Testing

@testable import NeverRedUI

@Suite("Textos")
struct LocalizationTests {
    /// Un recurso que no llega al paquete deja la clave en pantalla.
    @Test("El catálogo en español viaja con el módulo")
    func spanishCatalog() {
        #expect(String(localized: .sectionJournal) == "Diario")
        #expect(String(localized: .homeGreeting(name: "Ana")) == "Hola, Ana")
        #expect(String(localized: .journalCount(count: 1)) == "1 asiento")
        #expect(String(localized: .journalCount(count: 2)) == "2 asientos")
        #expect(String(localized: .budgetUsed(percentage: 80)) == "80 % usado")
        #expect(String(localized: .recurringGenerated(count: 1)) == "Se ha creado 1 asiento.")
    }

    @Test func everyProblemHasAMessage() throws {
        let unbalanced = DraftIssue.ledger(
            .unbalanced(debit: Money(cents: 1000), credit: Money(cents: 999)))
        let text = String(localized: unbalanced.message(.euro))
        #expect(text.contains("10") && text.contains("9") && text.contains("€"))
        let issues: [DraftIssue] = [
            .missingDescription, .missingAccount, .missingAmount, .sameAccount,
            .amount(.ambiguousSeparator), .amount(.tooManyDecimals), .amount(.tooLarge),
            .amount(.malformed), .amount(.negative), .ledger(.tooFewLines),
            .missingAccountName, .ledger(.templateAlreadyExists(.random())),
        ]
        let texts = issues.map { String(localized: $0.message(.euro)) }
        #expect(Set(texts).count == issues.count)
        #expect(texts.allSatisfy { $0.contains(" ") && $0.hasSuffix(".") })
    }
}
