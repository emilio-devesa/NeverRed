import Foundation
import Testing

@testable import NeverRedCore

/// Resultados de `lib/contabilidad.js` de la 2.9.1, con importes en céntimos.
struct AccountingFixture: Decodable {
    struct Amount: Decodable {
        let text: String
        let cents: Int64
    }
    struct MonthOffset: Decodable {
        let month: String
        let offset: Int
        let result: String
    }
    struct MonthEnd: Decodable {
        let month: String
        let end: String
    }

    struct Simulations: Decodable {
        let loans: [LoanCase]
        let savings: [SavingsCase]
    }

    let amounts: [Amount]
    let months: [MonthOffset]
    let monthEnds: [MonthEnd]
    let simulations: Simulations
    let ledgers: [LedgerFixture]
}

/// Cada año es `[número, capital o aportado, intereses o valor]`.
struct LoanCase: Decodable, CustomTestStringConvertible {
    struct Result: Decodable {
        let monthly: Int64
        let total: Int64
        let interest: Int64
        let years: [[Int64]]
    }
    let amount: Int64
    let rate: Double
    let years: Int
    let result: Result?

    var testDescription: String { "\(amount) al \(rate) %, \(years) años" }
}

struct SavingsCase: Decodable, CustomTestStringConvertible {
    struct Result: Decodable {
        let contributed: Int64
        let value: Int64
        let gain: Int64
        let years: [[Int64]]
    }
    let initial: Int64
    let monthly: Int64
    let rate: Double
    let years: Int
    let result: Result?

    var testDescription: String { "\(initial) + \(monthly) al \(rate) %, \(years) años" }
}

struct LedgerFixture: Decodable, CustomTestStringConvertible {
    struct AccountItem: Decodable {
        let id: String
        let code: String
        let name: String
        let type: AccountType
        let archived: Bool
    }
    struct EntryItem: Decodable {
        let id: String
        let n: Int
        let date: String
        let desc: String
        let lines: [LineItem]
    }
    struct Totals: Decodable {
        let account: String
        let debit: Int64
        let credit: Int64
        let balance: Int64
    }
    struct Monthly: Decodable {
        let month: String
        let entryCount: Int
        let flow: [String: Int64]
        let throughEnd: [String: Int64]
    }
    struct Movement: Decodable, Equatable {
        let date: String
        let debit: Int64
        let credit: Int64
        let balance: Int64

        init(date: String, debit: Int64, credit: Int64, balance: Int64) {
            self.date = date
            self.debit = debit
            self.credit = credit
            self.balance = balance
        }

        init(from decoder: any Decoder) throws {
            var values = try decoder.unkeyedContainer()
            date = try values.decode(String.self)
            debit = try values.decode(Int64.self)
            credit = try values.decode(Int64.self)
            balance = try values.decode(Int64.self)
        }
    }
    struct AccountMovements: Decodable {
        let account: String
        let month: String?
        let opening: Int64
        let closing: Int64
        let movements: [Movement]
    }
    struct Series: Decodable {
        struct Line: Decodable {
            let account: String
            let points: [Int64]
        }
        let type: AccountType
        let today: String
        let days: Int
        let first: String
        let last: String
        let accounts: [Line]
        let total: [Int64]
    }

    let name: String
    let accounts: [AccountItem]
    let entries: [EntryItem]
    let balanced: Bool
    let firstMonth: String?
    let accountTotals: [Totals]
    let typeTotals: [String: Int64]
    let monthly: [Monthly]
    let ledgers: [AccountMovements]
    let series: [Series]

    var testDescription: String { name }

    func ledger() throws -> Ledger {
        try Ledger(
            accounts: accounts.map {
                try Account(
                    id: accountID($0.id), code: $0.code, name: $0.name, type: $0.type,
                    isArchived: $0.archived)
            },
            entries: entries.map {
                try Entry(
                    id: #require(Entry.ID($0.id)), number: $0.n, day: day($0.date),
                    description: $0.desc, content: BalancedLines($0.lines.map { try $0.line() }))
            })
    }
}

struct LineItem: Decodable {
    let account: String
    let debit: Int64
    let credit: Int64

    func line() throws -> EntryLine {
        try EntryLine(
            account: accountID(account), debit: Money(cents: debit), credit: Money(cents: credit))
    }
}

/// Veredictos de `backend/auth.py` de la 2.9.1.
struct ValidationFixture: Decodable {
    struct EntryCase: Decodable, CustomTestStringConvertible {
        let name: String
        let lines: [LineItem]
        let error: String?
        var testDescription: String { name }
    }
    struct TextCase: Decodable {
        let text: String
        let valid: Bool
    }
    struct DayCase: Decodable {
        let day: Int
        let valid: Bool
    }

    let entries: [EntryCase]
    let dates: [TextCase]
    let identifiers: [TextCase]
    let templateDays: [DayCase]
}

enum Fixtures {
    static let accounting = load(AccountingFixture.self, "accounting")
    static let validation = load(ValidationFixture.self, "validation")

    private static func load<T: Decodable>(_ type: T.Type, _ name: String) -> T {
        do {
            let url = try #require(
                Bundle.module.url(
                    forResource: name, withExtension: "json", subdirectory: "Fixtures"))
            return try JSONDecoder().decode(type, from: Data(contentsOf: url))
        } catch {
            fatalError("No se pueden leer los casos «\(name)»: \(error)")
        }
    }
}

// MARK: - Atajos para construir datos sintéticos

func accountID(_ text: String) throws -> Account.ID {
    try #require(Account.ID(text))
}

func day(_ iso: String) throws -> CalendarDay {
    try #require(CalendarDay(iso: iso))
}

func month(_ iso: String) throws -> CalendarMonth {
    try #require(CalendarMonth(iso: iso))
}

/// Traspaso de `amount` céntimos del haber de una cuenta al debe de otra.
func transfer(_ amount: Int64, to debit: String, from credit: String) throws -> BalancedLines {
    try BalancedLines([
        EntryLine(account: accountID(debit), side: .debit, amount: Money(cents: amount)),
        EntryLine(account: accountID(credit), side: .credit, amount: Money(cents: amount)),
    ])
}

/// Libro con una cuenta de cada tipo y sin asientos.
func sampleLedger() throws -> Ledger {
    let accounts: [(String, AccountType)] = [
        ("banco", .asset), ("tarjeta", .liability), ("capital", .equity),
        ("sueldo", .income), ("comida", .expense),
    ]
    return try Ledger(
        accounts: accounts.map { try Account(id: accountID($0), code: $0, name: $0, type: $1) })
}
