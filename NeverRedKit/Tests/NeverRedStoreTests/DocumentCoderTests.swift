import Foundation
import NeverRedCore
import Testing

@testable import NeverRedStore

@Suite("Formato del documento")
struct DocumentCoderTests {
    private func fullDocument() throws -> LedgerDocument {
        var document = try sampleDocument(entries: 3, name: "Ana\n\u{0} \"ñ\"")
        let food = try #require(Account.ID("comida"))
        try document.ledger.setBudget(.maximumAmount, for: food)
        try document.ledger.addTemplate(from: document.ledger.entries[0].id)
        try document.ledger.addTemplate(from: document.ledger.entries[1].id)
        try document.ledger.removeEntry(document.ledger.entries[2].id)
        document.currency = try #require(CurrencyCode("USD"))
        return document
    }

    @Test func roundTrip() throws {
        var document = try fullDocument()
        #expect(try DocumentCoder.decode(DocumentCoder.encode(document)) == document)
        // Con plantillas ya generadas.
        try document.ledger.generateRecurring(in: #require(CalendarMonth(iso: "2027-01")))
        let copy = try DocumentCoder.decode(DocumentCoder.encode(document))
        #expect(copy == document)
        #expect(copy.ledger.nextEntryNumber == 6)
        #expect(copy.ledger.templates.allSatisfy { $0.lastGenerated?.iso == "2027-01" })
    }

    @Test func amountsAreStoredAsCents() throws {
        let text = String(decoding: try DocumentCoder.encode(fullDocument()), as: UTF8.self)
        #expect(text.contains(#""amountUnit":"cents""#))
        #expect(text.contains(#""comida":999999999999999"#))
        #expect(text.contains(#"{"account":"comida","debit":1}"#))
    }

    @Test func outputIsDeterministic() throws {
        let document = try fullDocument()
        #expect(try DocumentCoder.encode(document) == DocumentCoder.encode(document))
    }

    /// Cualquier archivo cortado se detecta.
    @Test func truncatedDocumentsAreDamaged() throws {
        let data = try DocumentCoder.encode(fullDocument())
        for length in 0..<data.count {
            #expect(throws: DocumentCoder.Failure.damaged) {
                try DocumentCoder.decode(data.prefix(length))
            }
        }
    }

    @Test(arguments: [
        (#""amountUnit":"cents""#, #""amountUnit":"decimal""#),
        (#""format":"neverred-ledger""#, #""format":"otro""#),
        (#""version":1"#, #""version":0"#),
        (#""version":1"#, #""version":"1""#),
        (#""currency":"USD""#, #""currency":"usd""#),
        (#""debit":1}"#, #""debit":2}"#),
        (#""debit":1}"#, #""debit":1.5}"#),
        (#""debit":1}"#, #""debit":-1}"#),
        (#""debit":1}"#, #""debit":99999999999999999999}"#),
        (#""debit":1}"#, #""debit":1,"credit":1}"#),
        (#""day":"2026-12-15""#, #""day":"2026-02-30""#),
        (#""type":"Activo""#, #""type":"activo""#),
        (#""id":"banco""#, #""id":"otro""#),
        (#""budgets":{"comida""#, #""budgets":{"banco""#),
        (#""dayOfMonth":15"#, #""dayOfMonth":31"#),
        (#""number":1}"#, #""number":0}"#),
    ])
    func alteredDocumentsAreDamaged(original: String, altered: String) throws {
        let text = String(decoding: try DocumentCoder.encode(fullDocument()), as: UTF8.self)
        let range = try #require(text.range(of: original))
        let data = Data(text.replacingCharacters(in: range, with: altered).utf8)
        #expect(throws: DocumentCoder.Failure.damaged) { try DocumentCoder.decode(data) }
    }

    @Test func newerVersionIsNotDamage() {
        let data = Data(#"{"format":"neverred-ledger","version":2,"entries":"otra cosa"}"#.utf8)
        #expect(throws: DocumentCoder.Failure.newerVersion(2)) { try DocumentCoder.decode(data) }
    }

    /// Una exportación de la 2.9.1 usa decimales: aquí no se puede abrir.
    @Test func legacyExportIsNotAStoredDocument() {
        let data = Data(
            #"{"schema_version":2,"amount_unit":"decimal","accounts":[],"entries":[]}"#.utf8)
        #expect(throws: DocumentCoder.Failure.damaged) { try DocumentCoder.decode(data) }
    }
}
