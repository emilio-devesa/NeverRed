import Foundation
import NeverRedCore
import Testing

@testable import NeverRedStore

/// Lo que produce y lo que acepta el código de la 2.9.1.
private struct ExchangeFixture: Decodable {
    struct Totals: Decodable {
        let account: String
        let debit: Int64
        let credit: Int64
    }
    struct LegacyExport: Decodable {
        let text: String
        let totals: [Totals]
    }
    struct Line: Decodable, Equatable {
        let account: String
        let debit: Int64
        let credit: Int64
    }
    struct EntryItem: Decodable, Equatable {
        let id: String
        let n: Int
        let date: String
        let desc: String
        let lines: [Line]
    }
    struct Template: Decodable, Equatable {
        let id: String
        let lastRun: String?
    }
    struct NativeExport: Decodable {
        let text: String
        let alert: String
        let error: String?
        let currency: String
        let seq: Int
        let budgets: [String: Int64]
        let entries: [EntryItem]
        let templates: [Template]
    }

    let legacyExport: LegacyExport
    let nativeExport: NativeExport
    let minimal: String

    static func load() throws -> ExchangeFixture {
        let url = try #require(
            Bundle.module.url(
                forResource: "exchange", withExtension: "json", subdirectory: "Fixtures"))
        return try JSONDecoder().decode(ExchangeFixture.self, from: Data(contentsOf: url))
    }
}

@Suite("Exportar e importar")
struct ExportCoderTests {
    /// Documento con todo lo que admite la app, incluidos los extremos.
    private func fullDocument() throws -> LedgerDocument {
        var document = try sampleDocument(entries: 12, name: "Ana\n\"ñ\" 👩‍💻")
        let bank = try #require(Account.ID("banco"))
        let food = try #require(Account.ID("comida"))
        for (id, text, cents) in [
            ("limite", "Importe máximo", Money.maximumAmount.cents), ("centimo", "=1+1;\\", 30),
        ] as [(String, String, Int64)] {
            try document.ledger.addEntry(
                id: #require(Entry.ID(id)), day: #require(CalendarDay(iso: "2024-02-29")),
                description: text,
                content: BalancedLines([
                    EntryLine(account: food, side: .debit, amount: Money(cents: cents)),
                    EntryLine(account: bank, side: .credit, amount: Money(cents: cents)),
                ]))
        }
        try document.ledger.setBudget(Money(cents: 35_025), for: food)
        let lines = document.ledger.entries[0].content
        for (id, last) in [("pendiente", nil), ("hecha", CalendarMonth(iso: "2026-12"))] {
            document.ledger = try Ledger(
                accounts: document.ledger.accounts, entries: document.ledger.entries,
                budgets: document.ledger.budgets,
                templates: document.ledger.templates + [
                    RecurringTemplate(
                        id: #require(RecurringTemplate.ID(id)), description: id, dayOfMonth: 28,
                        content: lines, lastGenerated: last)
                ],
                nextEntryNumber: document.ledger.nextEntryNumber)
        }
        try document.ledger.removeEntry(#require(Entry.ID("e11")))
        document.currency = try #require(CurrencyCode("GBP"))
        return document
    }

    // MARK: Con la 2.9.1

    /// Archivo real del botón Exportar de la 2.9.1.
    @Test func legacyExportIsImported() throws {
        let fixture = try ExchangeFixture.load().legacyExport
        let imported = try ExportCoder.decode(Data(fixture.text.utf8))
        let ledger = imported.document.ledger
        #expect(imported.document.profileName == "Ana «Ñ»")
        #expect(imported.document.currency.value == "MXN")
        #expect(ledger.accounts.count == 7)
        #expect(ledger.accounts.filter(\.isArchived).map(\.name) == ["Cuenta vieja"])
        #expect(ledger.accounts.last?.code == "")
        #expect(ledger.nextEntryNumber == 9)
        let totals = ledger.accountTotals()
        for item in fixture.totals {
            let sums = try totals[#require(Account.ID(item.account))]
            #expect(sums?.debit.cents ?? 0 == item.debit, "\(item.account)")
            #expect(sums?.credit.cents ?? 0 == item.credit, "\(item.account)")
        }
        // Los límites sin efecto se descartan; la plantilla sin generar, no.
        #expect(ledger.budgets.map(\.value.cents) == [35_025])
        #expect(imported.droppedBudgets == 2)
        #expect(imported.numberedEntries == 0)
        #expect(ledger.templates.map(\.lastGenerated?.iso) == [nil, "2026-03"])
    }

    /// El botón Importar y el servidor de la 2.9.1 aceptan lo que exporta la
    /// app, céntimo a céntimo.
    @Test func legacyAcceptsTheNativeExport() throws {
        let document = try fullDocument()
        let verdict = try ExchangeFixture.load().nativeExport
        // Si cambia lo que se exporta, hay que regenerar el veredicto.
        let text = String(decoding: try ExportCoder.encode(document), as: UTF8.self)
        #expect(text == verdict.text)
        #expect(verdict.error == nil)
        #expect(verdict.alert == "Datos importados correctamente.")
        #expect(verdict.currency == "GBP")
        #expect(verdict.seq == document.ledger.nextEntryNumber)
        #expect(verdict.budgets == ["comida": 35_025])
        #expect(
            verdict.entries
                == document.ledger.entries.map { entry in
                    .init(
                        id: entry.id.value, n: entry.number, date: entry.day.iso,
                        desc: entry.description,
                        lines: entry.lines.map {
                            .init(
                                account: $0.account.value, debit: $0.debit.cents,
                                credit: $0.credit.cents)
                        })
                })
        #expect(
            verdict.templates == [
                .init(id: "pendiente", lastRun: nil), .init(id: "hecha", lastRun: "2026-12"),
            ])
    }

    /// Escribe el archivo que scripts/generate-fixtures.sh da a la 2.9.1.
    @Test(.enabled(if: ProcessInfo.processInfo.environment["NEVERRED_EXPORT_SAMPLE"] != nil))
    func sampleForLegacy() throws {
        let path = try #require(ProcessInfo.processInfo.environment["NEVERRED_EXPORT_SAMPLE"])
        try ExportCoder.encode(fullDocument()).write(to: URL(filePath: path))
    }

    // MARK: Archivos alterados

    private static let entry = ImportError.Item.entry(position: 1, description: "Compra")
    private static let template =
        #""recurring":[{"id":"r1","desc":"Luz","day":5,"lines":[{"accountId":"comida","debit":1},{"accountId":"banco","credit":1}]"#
    private static let templateItem = ImportError.Item.template(position: 1, description: "Luz")

    /// Archivo mínimo que la 2.9.1 acepta, con un fragmento cambiado.
    private func altered(_ original: String, _ new: String) throws -> Data {
        let text = try ExchangeFixture.load().minimal
        try #require(text.contains(original), "\(original)")
        return Data(text.replacingOccurrences(of: original, with: new).utf8)
    }

    @Test(arguments: [
        (#""schema_version":2"#, #""schema_version":3"#, ImportError.unsupportedVersion),
        (#""schema_version":2"#, #""schema_version":0"#, .unsupportedVersion),
        (#""schema_version":2"#, #""schema_version":"2""#, .unsupportedVersion),
        (#""amount_unit":"decimal""#, #""amount_unit":"cents""#, .unsupportedUnit),
        (#""amount_unit":"decimal""#, #""amount_unit":5"#, .unsupportedUnit),
        // Sin unidad podrían ser céntimos: cien veces más.
        (#""amount_unit":"decimal","#, "", .unsupportedUnit),
        (#""accounts":["#, #""accounts":{},"otras":["#, .unknownFormat),
        (#""entries":["#, #""asientos":["#, .unknownFormat),
        (#""budgets":{}"#, #""budgets":[]"#, .unknownFormat),
        (#""recurring":[]"#, #""recurring":{}"#, .unknownFormat),
        (#""currency":"EUR""#, #""currency":"eur""#, .invalid(.currency, .malformed)),
        (
            #""debit":12.5"#, #""debit":12.51"#,
            .invalid(
                entry,
                .rule(
                    .unbalanced(debit: Money(cents: 1251), credit: Money(cents: 1250))))
        ),
        (#"12.5"#, #"12.505"#, .invalid(entry, .tooManyDecimals)),
        (#"12.5"#, #"12.500000000000001"#, .invalid(entry, .tooManyDecimals)),
        (#"12.5"#, #"1e-30"#, .invalid(entry, .tooManyDecimals)),
        (#"12.5"#, #"10000000000000"#, .invalid(entry, .rule(.amountTooLarge))),
        (#"12.5"#, #"1e30"#, .invalid(entry, .rule(.amountTooLarge))),
        (#"12.5"#, #"-12.5"#, .invalid(entry, .rule(.negativeAmount))),
        (#"12.5"#, #"true"#, .invalid(.entry(position: 1, description: ""), .malformed)),
        (#""debit":0"#, #""debit":12.5"#, .invalid(entry, .rule(.debitAndCreditInLine))),
        (#""accountId":"banco""#, #""accountId":"otra""#, .invalid(entry, .unknownAccount)),
        (#""date":"2026-12-15""#, #""date":"2026-02-30""#, .invalid(entry, .invalidDate)),
        (#""id":"e1""#, #""id":"con espacio""#, .invalid(entry, .malformed)),
        (
            #""type":"Activo""#, #""type":"activo""#,
            .invalid(.account(position: 1, name: ""), .malformed)
        ),
        (
            #""id":"comida""#, #""id":"banco""#,
            .invalid(.account(position: 2, name: "Comida"), .duplicated)
        ),
        (
            #""name":"Banco""#, #""name":" ""#,
            .invalid(.account(position: 1, name: " "), .rule(.emptyAccountName))
        ),
        (
            #""budgets":{}"#, #""budgets":{"comida":-1}"#,
            .invalid(.budget(account: "Comida"), .rule(.budgetNotPositive(Account.ID("comida")!)))
        ),
        (
            #""budgets":{}"#, #""budgets":{"comida":"cien"}"#,
            .invalid(.budget(account: "Comida"), .malformed)
        ),
        (
            #""budgets":{}"#, #""budgets":{"comida":10000000000000}"#,
            .invalid(.budget(account: "Comida"), .rule(.amountTooLarge))
        ),
        (
            #""recurring":[]"#, template + #","lastRun":"2026-13"}]"#,
            .invalid(templateItem, .invalidDate)
        ),
        (
            #""recurring":[]"#, template.replacing("5", with: "31") + "}]",
            .invalid(templateItem, .rule(.invalidTemplateDay(31)))
        ),
    ])
    func invalidFilesAreRejected(original: String, new: String, error: ImportError) throws {
        let data = try altered(original, new)
        #expect(throws: error) { try ExportCoder.decode(data) }
    }

    @Test func duplicatedEntriesAreLocated() throws {
        let same =
            #"{"id":"e1","n":9,"date":"2026-01-01","desc":"Otra","lines":[{"accountId":"comida","debit":1},{"accountId":"banco","credit":1}]}"#
        let data = try altered(#""entries":["#, #""entries":[\#(same),"#)
        let place = ImportError.Item.entry(position: 2, description: "Compra")
        #expect(throws: ImportError.invalid(place, .duplicated)) { try ExportCoder.decode(data) }
    }

    @Test func duplicatedTemplatesAreLocated() throws {
        let item = Self.template.replacing(#""recurring":["#, with: "") + "}"
        let data = try altered(#""recurring":[]"#, #""recurring":[\#(item),\#(item)]"#)
        let place = ImportError.Item.template(position: 2, description: "Luz")
        #expect(throws: ImportError.invalid(place, .duplicated)) { try ExportCoder.decode(data) }
    }

    @Test func otherFilesAreRejected() throws {
        let minimal = try ExchangeFixture.load().minimal
        for text in ["", "[]", "hola", #"{"accounts":1,"entries":2}"#] {
            #expect(throws: ImportError.unknownFormat) { try ExportCoder.decode(Data(text.utf8)) }
        }
        // Cortado por cualquier sitio.
        for length in 0..<minimal.utf8.count {
            #expect(throws: ImportError.unknownFormat) {
                try ExportCoder.decode(Data(minimal.utf8.prefix(length)))
            }
        }
        #expect(throws: ImportError.empty) {
            try ExportCoder.decode(Data(#"{"accounts":[],"entries":[]}"#.utf8))
        }
        // El documento que guarda la app lleva céntimos: no se puede importar.
        #expect(throws: ImportError.self) {
            try ExportCoder.decode(DocumentCoder.encode(fullDocument()))
        }
        #expect(throws: ImportError.tooLarge) {
            try ExportCoder.decode(Data(count: ExportCoder.maximumBytes + 1))
        }
    }

    /// Entre la 2.3 y la 2.8 el archivo no llevaba versión ni unidad.
    @Test func versionOneIsDecimal() throws {
        let expected = try ExportCoder.decode(Data(ExchangeFixture.load().minimal.utf8))
        for header in ["", #""schema_version":1,"#, #""schema_version":null,"amount_unit":null,"#] {
            let data = try altered(#""schema_version":2,"amount_unit":"decimal","#, header)
            #expect(try ExportCoder.decode(data) == expected)
        }
        #expect(expected.document.ledger.entries.first?.total == Money(cents: 1250))
    }

    @Test func currencyOnTopWins() throws {
        let top = #""currency":"EUR","user":{"name":"Ana","currency":"EUR"}"#
        for (text, code) in [
            (#""currency":"USD","user":{"currency":"GBP"}"#, "USD"),
            (#""user":{"currency":"GBP"}"#, "GBP"), (#""user":null"#, "EUR"),
        ] {
            let imported = try ExportCoder.decode(altered(top, text))
            #expect(imported.document.currency.value == code)
        }
    }

    /// La 2.9.1 admite asientos sin número: lo reciben por orden de fecha,
    /// detrás de los que ya lo tienen.
    @Test func entriesWithoutNumberAreNumbered() throws {
        func item(_ id: String, _ date: String, _ extra: String) -> String {
            #"{"id":"\#(id)","date":"\#(date)"\#(extra),"lines":[{"accountId":"comida","debit":1},{"accountId":"banco","credit":1}]}"#
        }
        let added = [
            item("b", "2026-03-01", #","n":"7""#), item("a", "2026-03-01", ""),
            item("c", "2026-01-01", #","n":0"#), item("d", "2025-01-01", #","n":40"#),
        ].joined(separator: ",")
        let imported = try ExportCoder.decode(altered(#""entries":["#, #""entries":[\#(added),"#))
        let numbers = imported.document.ledger.entries.map { "\($0.id.value)\($0.number)" }
        #expect(numbers == ["d40", "c41", "b42", "a43", "e11"])
        #expect(imported.numberedEntries == 3)
        #expect(imported.document.ledger.nextEntryNumber == 44)
    }

    @Test func budgetsWithoutEffectAreDropped() throws {
        let imported = try ExportCoder.decode(
            altered(#""budgets":{}"#, #""budgets":{"comida":0,"banco":5,"borrada":7.123}"#))
        #expect(imported.document.ledger.budgets.isEmpty)
        #expect(imported.droppedBudgets == 2)
    }

    /// Solo las cuentas de gasto tienen presupuesto.
    @Test(arguments: [AccountType.asset, .liability, .equity, .income])
    func budgetsNeedAnExpenseAccount(type: AccountType) throws {
        let text = try ExchangeFixture.load().minimal
            .replacing(#""budgets":{}"#, with: #""budgets":{"comida":5}"#)
        let expense = try ExportCoder.decode(Data(text.utf8))
        #expect(expense.document.ledger.budgets.map(\.value.cents) == [500])
        #expect(expense.droppedBudgets == 0)
        let other = text.replacing(#""type":"Gasto""#, with: #""type":"\#(type.rawValue)""#)
        try #require(other != text)
        let imported = try ExportCoder.decode(Data(other.utf8))
        #expect(imported.document.ledger.budgets.isEmpty)
        #expect(imported.droppedBudgets == 1)
    }

    @Test func templatesWithoutIdentifierReceiveOne() throws {
        let template = Self.template.replacing(#""id":"r1","#, with: "") + "}]"
        let imported = try ExportCoder.decode(altered(#""recurring":[]"#, template))
        #expect(imported.document.ledger.templates.map(\.description) == ["Luz"])
    }

    // MARK: Archivos

    @Test func filesAreReadAndChecked() async throws {
        let directory = TemporaryDirectory()
        try DiskFiles().createDirectory(at: directory.url)
        let file = directory.url.appending(path: "copia.json")
        await #expect(throws: ImportError.unreadable) { try await ExportCoder.read(from: file) }
        await #expect(throws: ImportError.self) {
            try await ExportCoder.read(from: directory.url)
        }

        let document = try fullDocument()
        try ExportCoder.encode(document).write(to: file)
        #expect(try await ExportCoder.read(from: file).document == document)

        // Uno enorme se rechaza sin cargarlo, aunque la URL recuerde que antes
        // era pequeño.
        _ = try file.resourceValues(forKeys: [.fileSizeKey])
        let handle = try FileHandle(forWritingTo: file)
        try handle.truncate(atOffset: 1 << 40)
        try handle.close()
        await #expect(throws: ImportError.tooLarge) { try await ExportCoder.read(from: file) }
    }
}
