import Foundation
import Testing

@testable import NeverRedCore

@Suite("Libro inicial")
struct StartingLedgerTests {
    private func start(cash: Int64 = 0, bank: Int64 = 0, debt: Int64 = 0) throws -> Ledger {
        try Ledger.starting(
            cash: Money(cents: cash), bank: Money(cents: bank), debt: Money(cents: debt),
            on: day("2026-12-15"), description: "Apertura")
    }

    /// Código, lado y céntimos de cada línea del asiento de apertura.
    private func opening(_ ledger: Ledger) -> [String] {
        ledger.entries.flatMap(\.lines).map {
            let code = ledger.account($0.account)?.code ?? "?"
            return "\(code) \($0.side) \($0.amount.cents)"
        }
    }

    @Test func basePlanMatchesLegacy() throws {
        let plan = try Account.basePlan()
        #expect(
            plan.map { "\($0.code) \($0.name) \($0.type.rawValue)" } == [
                "570 Caja · Efectivo Activo", "572 Banco cuenta principal Activo",
                "573 Ahorros Activo", "520 Tarjeta de crédito Pasivo",
                "521 Préstamos por pagar Pasivo", "101 Capital inicial Patrimonio",
                "700 Sueldos y salarios Ingreso", "701 Ingresos extra Ingreso",
                "600 Alquiler / Vivienda Gasto", "601 Comida y supermercado Gasto",
                "602 Transporte Gasto", "603 Ocio y suscripciones Gasto", "604 Salud Gasto",
            ])
        #expect(Set(plan.map(\.id)).count == 13)
        #expect(try Account.basePlan().first?.id != plan.first?.id)
    }

    @Test func positiveCapital() throws {
        let ledger = try start(cash: 50_000, bank: 200_000, debt: 30_000)
        #expect(
            opening(ledger) == [
                "570 debit 50000", "572 debit 200000", "520 credit 30000", "101 credit 220000",
            ])
        #expect(ledger.typeTotals().isBalanced)
    }

    /// La 2.9.1 dejaba este asiento descuadrado: 100 al debe y 500 al haber.
    @Test func debtLargerThanAssets() throws {
        let ledger = try start(cash: 10_000, debt: 50_000)
        #expect(
            opening(ledger) == ["570 debit 10000", "520 credit 50000", "101 debit 40000"])
        #expect(ledger.typeTotals().netWorth == Money(cents: -40_000))
        #expect(opening(try start(debt: 500)) == ["520 credit 500", "101 debit 500"])
    }

    @Test func edges() throws {
        #expect(try start().entries.isEmpty)
        #expect(try start().accounts.count == 13)
        #expect(opening(try start(cash: 500, debt: 500)) == ["570 debit 500", "520 credit 500"])
        let maximum = Money.maximumAmount.cents
        #expect(throws: LedgerError.amountTooLarge) { try start(cash: maximum, bank: maximum) }
    }

    @Test func missingBaseAccountsAreAdded() throws {
        var ledger = try start(cash: 100)
        #expect(try ledger.addMissingBaseAccounts().isEmpty)
        let cash = try #require(ledger.accounts.first { $0.code == "570" })
        let health = try #require(ledger.accounts.first { $0.code == "604" })
        // Archivada: sigue existiendo, así que no se repite ni se recupera.
        #expect(try ledger.removeAccount(cash.id) == .archived)
        #expect(try ledger.removeAccount(health.id) == .removed)
        #expect(try ledger.addMissingBaseAccounts().map(\.code) == ["604"])
        #expect(ledger.accounts.count == 13)
        #expect(ledger.account(cash.id)?.isArchived == true)
    }

    @Test func todayAlwaysGivesADay() throws {
        let now = try Date("2026-12-14T23:30:00Z", strategy: .iso8601)
        let madrid = try #require(TimeZone(identifier: "Europe/Madrid"))
        #expect(CalendarDay.today(at: now, in: madrid).iso == "2026-12-15")
        #expect(CalendarDay.today(at: .distantPast, in: .gmt).month.year >= 1)
        let impossible = Date(timeIntervalSince1970: 400_000_000_000)
        #expect(CalendarDay.today(at: impossible, in: .gmt).iso == "9999-12-31")
    }
}
