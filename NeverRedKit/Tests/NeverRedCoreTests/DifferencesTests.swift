import Foundation
import Testing

@testable import NeverRedCore

/// Comportamientos que cambian a propósito respecto a la 2.9.1.
/// No son fallos de paridad: cada prueba explica el motivo.
@Suite("Diferencias aprobadas con la 2.9.1")
struct DifferencesTests {
    /// La 2.9.1 desempata por identificador, que es aleatorio: un gasto podía
    /// aparecer antes que el ingreso que lo cubre.
    @Test func sameDayEntriesFollowTheirNumber() throws {
        var ledger = try sampleLedger()
        let day = try day("2026-12-01")
        try ledger.addEntry(
            id: #require(Entry.ID("z")), day: day, description: "Ingreso",
            content: transfer(1000, to: "banco", from: "sueldo"))
        try ledger.addEntry(
            id: #require(Entry.ID("a")), day: day, description: "Gasto",
            content: transfer(300, to: "comida", from: "banco"))
        let report = try #require(try ledger.accountLedger(for: accountID("banco")))
        #expect(report.movements.map(\.balance.cents) == [1000, 700])
    }

    /// La vista mensual de la 2.9.1 sumaba solo los movimientos del mes y
    /// mostraba un activo de −200 € teniendo 4.800 € en el banco.
    @Test func monthlyBalanceSheetIsCumulative() throws {
        var ledger = try sampleLedger()
        try ledger.addEntry(
            day: day("2026-11-01"), description: "Apertura",
            content: transfer(500_000, to: "banco", from: "capital"))
        try ledger.addEntry(
            day: day("2026-12-03"), description: "Compra",
            content: transfer(20_000, to: "comida", from: "banco"))
        let december = try month("2026-12")
        let sheet = ledger.typeTotals(through: december.lastDay)
        #expect(sheet[.asset] == Money(cents: 480_000))
        #expect(sheet.netWorth == Money(cents: 480_000))
        #expect(sheet.isBalanced)
        #expect(ledger.typeTotals(in: december).result == Money(cents: -20_000))
    }

    /// La 2.9.1 calculaba la gráfica en UTC: a las 00:30 en España omitía el
    /// mes en curso y terminaba el día anterior.
    @Test func chartsUseTheLocalDay() throws {
        let madrid = try #require(TimeZone(identifier: "Europe/Madrid"))
        let now = try Date("2026-12-14T23:30:00Z", strategy: .iso8601)
        let today = try #require(CalendarDay(containing: now, in: madrid))
        #expect(
            today.month.trailing(6).map(\.iso)
                == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"])
        let series = try sampleLedger().balanceSeries(of: .assets, dayCount: 2, endingOn: today)
        #expect(series.days.map(\.iso) == ["2026-12-14", "2026-12-15"])
    }

    /// Informes avisaba desde el 79,5 % e Inicio desde el 80 %.
    @Test(arguments: [
        (7949, BudgetStatus.Level.normal, 79), (7950, .normal, 79), (7999, .normal, 79),
        (8000, .warning, 80), (10_000, .warning, 100), (10_001, .exceeded, 100),
    ])
    func budgetWarningStartsAtEightyPercent(
        spent: Int64, level: BudgetStatus.Level, percentage: Int
    ) throws {
        var ledger = try sampleLedger()
        try ledger.setBudget(Money(cents: 10_000), for: accountID("comida"))
        try ledger.addEntry(
            day: day("2026-12-31"), description: "a",
            content: transfer(spent, to: "comida", from: "banco"))
        // Otro mes no cuenta.
        try ledger.addEntry(
            day: day("2027-01-01"), description: "b",
            content: transfer(9000, to: "comida", from: "banco"))
        let status = try #require(try ledger.budgetStatuses(in: month("2026-12")).first)
        #expect(status.spent.cents == spent)
        #expect(status.level == level)
        #expect(status.usedPercentage == percentage)
    }

    /// Las devoluciones restan, y sin límite no hay porcentaje.
    @Test func budgetWithRefundsOrWithoutLimit() throws {
        var ledger = try sampleLedger()
        try ledger.addEntry(
            day: day("2026-12-31"), description: "a",
            content: transfer(500, to: "banco", from: "comida"))
        let december = try month("2026-12")
        let unlimited = try #require(ledger.budgetStatuses(in: december).first)
        #expect(unlimited.level == .unlimited)
        #expect(unlimited.usedPercentage == nil)
        try ledger.setBudget(Money(cents: 100), for: accountID("comida"))
        let limited = try #require(ledger.budgetStatuses(in: december).first)
        #expect(limited.spent == Money(cents: -500))
        #expect(limited.level == .normal)
        #expect(limited.usedPercentage == 0)
    }

    /// La 2.9.1 borraba la cuenta usada solo en una plantilla y el servidor
    /// rechazaba después todos los datos.
    @Test func accountUsedOnlyByATemplateIsArchived() throws {
        var ledger = try sampleLedger()
        let entry = try ledger.addEntry(
            day: day("2026-12-01"), description: "a",
            content: transfer(1, to: "comida", from: "banco"))
        try ledger.addTemplate(from: entry.id)
        try ledger.removeEntry(entry.id)
        #expect(try ledger.removeAccount(accountID("comida")) == .archived)
        #expect(try ledger.generateRecurring(in: month("2027-01")).count == 1)
    }

    /// La 2.9.1 guardaba una marca vacía que su propio servidor rechazaba.
    /// Aquí es un estado válido: lo tienen las plantillas nunca generadas.
    @Test func templateWithoutMarkIsPending() throws {
        let template = try RecurringTemplate(
            id: .random(), description: "a", dayOfMonth: 1,
            content: transfer(1, to: "comida", from: "banco"))
        #expect(template.lastGenerated == nil)
        #expect(template.isPending(in: try month("2026-12")))
    }

    /// La 2.9.1 volvía a generar el asiento del que salía la plantilla.
    @Test func sourceEntryCountsAsGenerated() throws {
        var ledger = try sampleLedger()
        let entry = try ledger.addEntry(
            day: day("2026-12-01"), description: "a",
            content: transfer(1, to: "comida", from: "banco"))
        #expect(try ledger.addTemplate(from: entry.id).lastGenerated?.iso == "2026-12")
        #expect(try ledger.generateRecurring(in: month("2026-12")).isEmpty)
        #expect(try ledger.generateRecurring(in: month("2027-01")).count == 1)
    }

    /// La 2.9.1 comparaba solo si el mes era distinto: con el reloj atrasado
    /// volvía a generar meses ya hechos.
    @Test func movingTheClockBackDoesNotDuplicate() throws {
        var ledger = try sampleLedger()
        let entry = try ledger.addEntry(
            day: day("2026-12-01"), description: "a",
            content: transfer(1, to: "comida", from: "banco"))
        try ledger.addTemplate(from: entry.id)
        try ledger.generateRecurring(in: month("2027-01"))
        #expect(try ledger.generateRecurring(in: month("2026-12")).isEmpty)
        #expect(ledger.entries.count == 2)
    }
}
