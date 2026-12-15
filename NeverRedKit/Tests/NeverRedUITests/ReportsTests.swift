import Foundation
import NeverRedCore
import NeverRedStore
import SwiftUI
import Testing

@testable import NeverRedUI

@MainActor
@Suite("Informes")
struct ReportsTests {
    private let directory = TemporaryDirectory()

    /// Apertura en noviembre, gastos en dos meses y un sueldo en diciembre.
    private func ledger() throws -> Ledger {
        var ledger = try sampleLedger()
        try ledger.spend(30_000, on: "2026-11-30", "Compra")
        try ledger.spend(5_000, on: "2026-12-01", "Café")
        try ledger.move(20_000, from: "700", to: "572", on: "2026-12-10")
        return ledger
    }

    // MARK: Gráfica de Inicio

    @Test func flowsCoverSixMonthsAcrossTheYear() throws {
        let flows = try ledger().monthlyFlows(through: month("2027-01"))
        #expect(
            flows.map(\.id) == ["2026-08", "2026-09", "2026-10", "2026-11", "2026-12", "2027-01"])
        #expect(flows.map(\.income.cents) == [0, 0, 0, 0, 20_000, 0])
        #expect(flows.map(\.expenses.cents) == [0, 0, 0, 30_000, 5_000, 0])
    }

    /// Una devolución resta: el gasto del mes puede ser negativo.
    @Test func refundsAreSubtracted() throws {
        var ledger = try ledger()
        try ledger.move(8_000, from: "601", to: "572", on: "2026-12-11")
        #expect(
            try ledger.monthlyFlows(through: month("2026-12")).last?.expenses.cents == -3_000)
    }

    // MARK: Resultados y balance

    /// Los resultados son del mes y el balance, acumulado. La 2.9.1 suma en el
    /// balance solo los movimientos del mes.
    @Test func monthlyResultsAndCumulativeBalance() throws {
        let ledger = try ledger()
        let december = try ledger.report(for: month("2026-12"))
        #expect(december.results.result.cents == 15_000)
        #expect(december.balance[.asset].cents == 85_000)
        #expect(december.balance.result.cents == -15_000)
        let november = try ledger.report(for: month("2026-11"))
        #expect(november.results.result.cents == -30_000)
        #expect(november.balance.netWorth.cents == 70_000)
        #expect(november.balance.isBalanced)
        let october = try ledger.report(for: month("2026-10"))
        #expect(october.balance.netWorth == .zero)
        let all = ledger.report(for: nil)
        #expect(all.results.result.cents == -15_000)
        #expect(all.balance == december.balance)
    }

    @Test func resultMessages() throws {
        let ledger = try ledger()
        func text(_ totals: TypeTotals) -> String { String(localized: totals.resultMessage) }
        #expect(
            try text(ledger.typeTotals(in: month("2026-12"))) == "Ingresas más de lo que gastas.")
        #expect(
            try text(ledger.typeTotals(in: month("2026-11"))) == "Gastas más de lo que ingresas.")
        #expect(try text(ledger.typeTotals(in: month("2026-10"))) == "Sin ingresos ni gastos.")
        var even = ledger
        try even.move(15_000, from: "572", to: "601", on: "2026-12-12")
        #expect(
            try text(even.typeTotals(in: month("2026-12"))) == "Ingresas lo mismo que gastas.")
    }

    // MARK: Evolución

    @Test func evolutionLeavesOutUnusedAccountsAndEndsWithTheTotal() throws {
        var ledger = try ledger()
        try ledger.move(40_000, from: "520", to: "570", on: "2026-12-15")
        let (cash, bank) = (try ledger.id("570"), try ledger.id("572"))
        let evolution = try Evolution(
            ledger.balanceSeries(of: .assets, endingOn: day("2026-12-15")))
        #expect(
            evolution.lines.map(\.id) == [.account(cash), .account(bank), .total])
        #expect(evolution.days.count == 180)
        #expect(evolution.lines.allSatisfy { $0.balances.count == 180 })
        // El total es el patrimonio neto: la deuda nueva no lo cambia.
        #expect(evolution.lines.map { $0.balances.last?.cents } == [40_000, 85_000, 85_000])
        #expect(!evolution.isEmpty)
    }

    @Test func manyAccountsAreGrouped() throws {
        var ledger = try sampleLedger()
        for number in 1...7 {
            let account = try Account(
                id: .random(), code: "58\(number)", name: "Cuenta \(number)", type: .asset)
            try ledger.addAccount(account)
            try ledger.move(Int64(number), from: "572", to: account.code, on: "2026-12-01")
        }
        let series = try ledger.balanceSeries(of: .assets, endingOn: day("2026-12-15"))
        let evolution = Evolution(series)
        #expect(evolution.lines.count == Evolution.maximumAccounts + 2)
        #expect(Color.accountSeries.count == Evolution.maximumAccounts)
        let others = try #require(evolution.lines.first { $0.id == .others })
        #expect(others.balances.last?.cents == 18)
        #expect(others.balances.first == .zero)
        // Sin pasivos, las líneas suman el total todos los días.
        for index in evolution.days.indices {
            let sum = evolution.lines.dropLast().reduce(0) { $0 + $1.balances[index].cents }
            #expect(sum == evolution.lines.last?.balances[index].cents)
        }
    }

    @Test func evolutionWithoutBalancesIsEmpty() throws {
        let ledger = try ledger()
        #expect(
            try Evolution(ledger.balanceSeries(of: .liabilities, endingOn: day("2026-12-15")))
                .isEmpty)
    }

    /// Con deudas y ningún activo, el patrimonio negativo también se dibuja.
    @Test func debtsAloneStillHaveNetWorth() throws {
        var ledger = try Ledger.starting(
            cash: .zero, bank: .zero, debt: Money(cents: 5_000), on: day("2026-12-01"),
            description: "Apertura")
        try ledger.move(1_000, from: "520", to: "601", on: "2026-12-02")
        let evolution = try Evolution(
            ledger.balanceSeries(of: .assets, endingOn: day("2026-12-15")))
        #expect(evolution.lines.map(\.id) == [.total])
        #expect(evolution.lines.last?.balances.last?.cents == -6_000)
        #expect(!evolution.isEmpty)
    }

    @Test func axisMarksTheFirstDayOfEachMonth() throws {
        let evolution = try Evolution(
            ledger().balanceSeries(of: .assets, endingOn: day("2026-12-15")))
        let starts = evolution.monthStarts.map { evolution.days[$0].iso }
        #expect(
            starts == [
                "2026-07-01", "2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01",
                "2026-12-01",
            ])
    }

    /// Cada mes lleva el saldo acumulado a su último día, no solo su movimiento.
    @Test func monthEndBalancesAreCumulative() throws {
        let ledger = try ledger()
        let months = try ledger.monthEndBalances(of: .assets, through: month("2026-12"))
        #expect(
            months.map { $0.days.last?.iso } == [
                "2026-12-31", "2026-11-30", "2026-10-31", "2026-09-30", "2026-08-31",
                "2026-07-31",
            ])
        #expect(months.map { $0.total.last?.cents } == [85_000, 70_000, 0, 0, 0, 0])
        let bank = try ledger.id("572")
        #expect(
            months.first?.lines.first { $0.account.id == bank }?.balances == [Money(cents: 85_000)])
    }

    // MARK: Navegación

    /// Al borrar una cuenta se cierra su pantalla, también en Informes.
    @Test func removingAnAccountClosesItsScreenEverywhere() async throws {
        let model = makeModel(directory, clock: try TestClock())
        await model.start()
        try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
        let food = try model.ledger.id("601")
        let bank = try model.ledger.id("572")
        model.navigator.reportsPath = [.trialBalance, .account(food)]
        model.navigator.accountsPath = [.account(bank)]
        try await model.removeAccount(food)
        #expect(model.navigator.reportsPath == [.trialBalance])
        #expect(model.navigator.accountsPath == [.account(bank)])
    }
}
