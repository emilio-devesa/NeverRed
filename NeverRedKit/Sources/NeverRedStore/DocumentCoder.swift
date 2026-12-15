import Foundation
import NeverRedCore

/// Convierte el documento en los bytes que se guardan y al revés.
///
/// Es un formato propio de la app, distinto del que exporta la 2.9.1: aquí los
/// importes son céntimos enteros y allí decimales. `format` y `amountUnit`
/// impiden confundirlos.
enum DocumentCoder {
    static let format = "neverred-ledger"
    static let currentVersion = 1
    static let amountUnit = "cents"

    enum Failure: Error, Equatable {
        case damaged
        case newerVersion(Int)
    }

    static func encode(_ document: LedgerDocument) throws(Failure) -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        guard let data = try? encoder.encode(StoredDocument(document)) else { throw .damaged }
        // Se comprueba que lo que va a escribirse se podrá volver a leer.
        guard try decode(data) == document else { throw .damaged }
        return data
    }

    static func decode(_ data: Data) throws(Failure) -> LedgerDocument {
        let decoder = JSONDecoder()
        // La cabecera va primero: otra versión puede tener otros campos.
        guard let header = try? decoder.decode(Header.self, from: data),
            header.format == format, header.version >= 1
        else { throw .damaged }
        guard header.version <= currentVersion else { throw .newerVersion(header.version) }
        do {
            return try decoder.decode(StoredDocument.self, from: data).document()
        } catch {
            throw .damaged
        }
    }
}

private struct Header: Decodable {
    let format: String
    let version: Int
}

/// Contenido del archivo. Cambiarlo exige subir `currentVersion`.
private struct StoredDocument: Codable {
    struct AccountItem: Codable {
        let id: String
        let code: String
        let name: String
        let type: AccountType
        let archived: Bool
    }
    struct LineItem: Codable {
        let account: String
        let debit: Int64?
        let credit: Int64?
    }
    struct EntryItem: Codable {
        let id: String
        let number: Int
        let day: String
        let description: String
        let lines: [LineItem]
    }
    struct TemplateItem: Codable {
        let id: String
        let description: String
        let dayOfMonth: Int
        let lastGenerated: String?
        let lines: [LineItem]
    }

    /// Un valor guardado que no cumple las reglas del modelo.
    struct InvalidValue: Error {}

    let format: String
    let version: Int
    let amountUnit: String
    let profileName: String
    let currency: String
    let accounts: [AccountItem]
    let entries: [EntryItem]
    let nextEntryNumber: Int
    let budgets: [String: Int64]
    let templates: [TemplateItem]

    init(_ document: LedgerDocument) {
        let ledger = document.ledger
        format = DocumentCoder.format
        version = DocumentCoder.currentVersion
        amountUnit = DocumentCoder.amountUnit
        profileName = document.profileName
        currency = document.currency.value
        accounts = ledger.accounts.map {
            AccountItem(
                id: $0.id.value, code: $0.code, name: $0.name, type: $0.type,
                archived: $0.isArchived)
        }
        entries = ledger.entries.map {
            EntryItem(
                id: $0.id.value, number: $0.number, day: $0.day.iso, description: $0.description,
                lines: $0.lines.map(LineItem.init))
        }
        nextEntryNumber = ledger.nextEntryNumber
        budgets = Dictionary(
            uniqueKeysWithValues: ledger.budgets.map { ($0.key.value, $0.value.cents) })
        templates = ledger.templates.map {
            TemplateItem(
                id: $0.id.value, description: $0.description, dayOfMonth: $0.dayOfMonth,
                lastGenerated: $0.lastGenerated?.iso, lines: $0.lines.map(LineItem.init))
        }
    }

    func document() throws -> LedgerDocument {
        guard amountUnit == DocumentCoder.amountUnit else { throw InvalidValue() }
        let ledger = try Ledger(
            accounts: accounts.map {
                try Account(
                    id: valid(Account.ID($0.id)), code: $0.code, name: $0.name, type: $0.type,
                    isArchived: $0.archived)
            },
            entries: entries.map {
                try Entry(
                    id: valid(Entry.ID($0.id)), number: $0.number,
                    day: valid(CalendarDay(iso: $0.day)), description: $0.description,
                    content: BalancedLines($0.lines.map { try $0.line() }))
            },
            budgets: Dictionary(
                uniqueKeysWithValues: budgets.map {
                    (try valid(Account.ID($0.key)), Money(cents: $0.value))
                }),
            templates: templates.map {
                try RecurringTemplate(
                    id: valid(RecurringTemplate.ID($0.id)), description: $0.description,
                    dayOfMonth: $0.dayOfMonth,
                    content: BalancedLines($0.lines.map { try $0.line() }),
                    lastGenerated: $0.lastGenerated.map { try valid(CalendarMonth(iso: $0)) })
            },
            nextEntryNumber: nextEntryNumber)
        return LedgerDocument(
            ledger: ledger, profileName: profileName, currency: try valid(CurrencyCode(currency)))
    }
}

extension StoredDocument.LineItem {
    init(_ line: EntryLine) {
        self.init(
            account: line.account.value,
            debit: line.side == .debit ? line.amount.cents : nil,
            credit: line.side == .credit ? line.amount.cents : nil)
    }

    func line() throws -> EntryLine {
        try EntryLine(
            account: valid(Account.ID(account)), debit: Money(cents: debit ?? 0),
            credit: Money(cents: credit ?? 0))
    }
}

private func valid<Value>(_ value: Value?) throws -> Value {
    guard let value else { throw StoredDocument.InvalidValue() }
    return value
}
