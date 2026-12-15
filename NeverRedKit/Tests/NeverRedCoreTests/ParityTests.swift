import Testing

@testable import NeverRedCore

/// La app nativa debe dar lo mismo que el código original de la 2.9.1.
/// Los valores esperados los genera `scripts/generate-fixtures.sh`.
@Suite("Paridad con la 2.9.1")
struct ParityTests {
    @Test func amounts() throws {
        for item in Fixtures.accounting.amounts {
            #expect(try Money(userInput: item.text).cents == item.cents, "\(item.text)")
        }
    }

    @Test func monthArithmetic() throws {
        for item in Fixtures.accounting.months {
            #expect(try month(item.month).adding(months: item.offset)?.iso == item.result)
        }
        for item in Fixtures.accounting.monthEnds {
            #expect(try month(item.month).lastDay.iso == item.end)
        }
    }

    @Test(arguments: Fixtures.accounting.ledgers)
    func totals(_ fixture: LedgerFixture) throws {
        let ledger = try fixture.ledger()
        let totals = ledger.accountTotals()
        #expect(totals.count == fixture.accountTotals.count)
        for expected in fixture.accountTotals {
            let account = try #require(ledger.account(accountID(expected.account)))
            let actual = try #require(totals[account.id])
            #expect(actual.debit.cents == expected.debit)
            #expect(actual.credit.cents == expected.credit)
            #expect(actual.balance(for: account.type).cents == expected.balance)
        }
        #expect(ledger.typeTotals().byName == fixture.typeTotals)
        #expect(ledger.typeTotals().isBalanced == fixture.balanced)
        #expect(ledger.firstMonth?.iso == fixture.firstMonth)
    }

    @Test(arguments: Fixtures.accounting.ledgers)
    func monthlyTotals(_ fixture: LedgerFixture) throws {
        let ledger = try fixture.ledger()
        for expected in fixture.monthly {
            let month = try month(expected.month)
            #expect(ledger.entries(in: month).count == expected.entryCount)
            #expect(ledger.typeTotals(in: month).byName == expected.flow)
            #expect(ledger.typeTotals(through: month.lastDay).byName == expected.throughEnd)
        }
    }

    @Test(arguments: Fixtures.accounting.ledgers)
    func accountLedgers(_ fixture: LedgerFixture) throws {
        let ledger = try fixture.ledger()
        for expected in fixture.ledgers {
            let actual = try #require(
                try ledger.accountLedger(
                    for: accountID(expected.account), in: expected.month.map(month)))
            #expect(actual.opening.cents == expected.opening)
            #expect(actual.closing.cents == expected.closing)
            #expect(
                actual.movements.map {
                    LedgerFixture.Movement(
                        date: $0.entry.day.iso, debit: $0.line.debit.cents,
                        credit: $0.line.credit.cents, balance: $0.balance.cents)
                } == expected.movements)
        }
    }

    @Test(arguments: Fixtures.accounting.ledgers)
    func balanceSeries(_ fixture: LedgerFixture) throws {
        let ledger = try fixture.ledger()
        for expected in fixture.series {
            let actual = ledger.balanceSeries(
                of: expected.type == .asset ? .assets : .liabilities, dayCount: expected.days,
                endingOn: try day(expected.today))
            #expect(actual.days.count == expected.days)
            #expect(actual.days.first?.iso == expected.first)
            #expect(actual.days.last?.iso == expected.last)
            #expect(actual.lines.map(\.account.id.value) == expected.accounts.map(\.account))
            #expect(
                actual.lines.map { $0.balances.map(\.cents) } == expected.accounts.map(\.points))
            #expect(actual.total.map(\.cents) == expected.total)
        }
    }

    @Test(arguments: Fixtures.validation.entries)
    func entryValidation(_ item: ValidationFixture.EntryCase) throws {
        var ledger = try sampleLedger()
        var rejection: LedgerError?
        do {
            try ledger.addEntry(
                day: day("2026-12-15"), description: "x",
                content: BalancedLines(item.lines.map { try $0.line() }))
        } catch let error as LedgerError {
            rejection = error
        }
        #expect(rejection?.legacyMessage == item.error)
    }

    @Test func datesIdentifiersAndTemplateDays() throws {
        for item in Fixtures.validation.dates {
            #expect((CalendarDay(iso: item.text) != nil) == item.valid, "\(item.text)")
        }
        for item in Fixtures.validation.identifiers {
            #expect((Account.ID(item.text) != nil) == item.valid, "\(item.text)")
        }
        for item in Fixtures.validation.templateDays {
            #expect(RecurringTemplate.validDays.contains(item.day) == item.valid, "\(item.day)")
        }
    }
}

extension TypeTotals {
    fileprivate var byName: [String: Int64] {
        Dictionary(uniqueKeysWithValues: AccountType.allCases.map { ($0.rawValue, self[$0].cents) })
    }
}

extension LedgerError {
    /// Mensaje con el que la 2.9.1 rechaza el mismo defecto.
    fileprivate var legacyMessage: String? {
        switch self {
        case .tooFewLines: "Todo asiento necesita al menos 2 líneas."
        case .unknownAccount: "Línea con cuenta desconocida."
        case .negativeAmount: "Importes inválidos en un asiento."
        case .debitAndCreditInLine: "Una línea no puede tener debe y haber."
        case .lineWithoutAmount: "Línea sin importe."
        case .unbalanced: "Asiento descuadrado: debe ≠ haber."
        default: "Sin equivalente: \(self)"
        }
    }
}
