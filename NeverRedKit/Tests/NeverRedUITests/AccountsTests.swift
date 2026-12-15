import Foundation
import NeverRedCore
import NeverRedStore
import Testing

@testable import NeverRedUI

@MainActor
@Suite("Cuentas, presupuestos y recurrentes")
struct AccountsTests {
    let directory = TemporaryDirectory()
    let clock: TestClock

    init() throws {
        clock = try TestClock()
    }

    private func readyModel(_ ledger: Ledger? = nil) async throws -> AppModel {
        let model = makeModel(directory, clock: clock)
        await model.start()
        try await model.begin(with: LedgerDocument(ledger: ledger ?? sampleLedger()))
        return model
    }

    private func draft(_ name: String, _ code: String, _ type: AccountType) -> AccountDraft {
        var draft = AccountDraft()
        draft.name = name
        draft.code = code
        draft.type = type
        return draft
    }

    // MARK: Cuentas

    @Test func accountsAreCreatedAndEdited() async throws {
        let model = try await readyModel()
        #expect(AccountDraft().issue == .missingAccountName)
        try await model.saveAccount(draft("  Conjunta ", " 574 ", .asset), replacing: nil)
        let created = try #require(model.ledger.accounts.last)
        #expect(created.title == "574 · Conjunta")
        #expect(AccountDraft(created).issue == nil)

        try await model.saveAccount(draft("Común", "", .asset), replacing: created.id)
        #expect(model.ledger.account(created.id)?.title == "Común")
        #expect(model.ledger.accounts.count == 14)
        await #expect(throws: AppModel.ChangeError.ledger(.emptyAccountName)) {
            try await model.saveAccount(draft(" ", "1", .asset), replacing: created.id)
        }
    }

    /// Sin asientos se borra; con asientos se archiva y se puede recuperar.
    @Test func removingAndRestoring() async throws {
        let model = try await readyModel()
        let food = try model.ledger.id("601")
        let bank = try model.ledger.id("572")
        model.navigator.accountsPath = [.account(food)]
        #expect(try await model.removeAccount(food) == .removed)
        #expect(model.ledger.account(food) == nil)
        #expect(model.navigator.accountsPath.isEmpty)

        let worth = model.ledger.typeTotals().netWorth
        model.navigator.accountsPath = [.account(bank)]
        #expect(try await model.removeAccount(bank) == .archived)
        #expect(model.navigator.accountsPath == [.account(bank)])
        #expect(model.ledger.typeTotals().netWorth == worth)

        // Editar una cuenta archivada no la recupera.
        try await model.saveAccount(draft("Banco viejo", "572", .asset), replacing: bank)
        #expect(model.ledger.account(bank)?.isArchived == true)
        try await model.restoreAccount(bank)
        #expect(model.ledger.account(bank)?.isArchived == false)
        #expect(model.ledger.account(bank)?.name == "Banco viejo")
    }

    @Test func basePlanIsRecovered() async throws {
        let model = try await readyModel()
        #expect(try await model.addMissingBaseAccounts() == 0)
        try await model.removeAccount(model.ledger.id("601"))
        #expect(try await model.addMissingBaseAccounts() == 1)
        #expect(model.ledger.accounts.count == 13)
    }

    @Test func movementsAreNewestFirstWithTheirRealBalance() throws {
        var ledger = try sampleLedger()
        try ledger.spend(100, on: "2026-12-01", "Café")
        try ledger.spend(200, on: "2026-12-02", "Compra")
        // Dos líneas de la misma cuenta en un solo asiento.
        let bank = try ledger.id("572")
        let food = try ledger.id("601")
        try ledger.addEntry(
            day: day("2026-12-03"), description: "Doble",
            content: BalancedLines([
                EntryLine(account: food, side: .debit, amount: Money(cents: 50)),
                EntryLine(account: bank, side: .credit, amount: Money(cents: 30)),
                EntryLine(account: bank, side: .credit, amount: Money(cents: 20)),
            ]))
        let statement = try #require(ledger.accountLedger(for: bank))
        let items = statement.items(matching: "")
        #expect(
            items.map(\.movement.balance.cents) == [99_650, 99_670, 99_700, 99_900, 100_000])
        #expect(Set(items.map(\.id)).count == 5)
        let found = statement.items(matching: " CAFE ")
        #expect(found.map(\.movement.balance.cents) == [99_900])
        #expect(statement.items(matching: "nada").isEmpty)
    }

    // MARK: Presupuestos

    @Test func budgetsAreSetAndRemoved() async throws {
        let model = try await readyModel()
        let food = try model.ledger.id("601")
        try await model.saveBudget(BudgetDraft(amount: "250,50"), for: food)
        #expect(model.ledger.budgets == [food: Money(cents: 25_050)])

        await #expect(throws: AppModel.ChangeError.draft(.amount(.ambiguousSeparator))) {
            try await model.saveBudget(BudgetDraft(amount: "1.234"), for: food)
        }
        #expect(BudgetDraft(amount: "1.234").issue == .amount(.ambiguousSeparator))
        #expect(BudgetDraft().issue == nil)
        #expect(model.ledger.budgets[food] == Money(cents: 25_050))

        try await model.saveBudget(BudgetDraft(amount: "0"), for: food)
        #expect(model.ledger.budgets.isEmpty)
        try await model.saveBudget(BudgetDraft(amount: "1"), for: food)
        try await model.saveBudget(BudgetDraft(), for: food)
        #expect(model.ledger.budgets.isEmpty)
    }

    /// Al cambiar de tipo, la cuenta pierde el presupuesto.
    @Test func changingTheTypeDropsTheBudget() async throws {
        let model = try await readyModel()
        let food = try model.ledger.id("601")
        try await model.saveBudget(BudgetDraft(amount: "10"), for: food)
        try await model.saveAccount(draft("Comida", "601", .asset), replacing: food)
        #expect(model.ledger.budgets.isEmpty)
    }

    @Test(arguments: [(7999, 0, 0), (8000, 1, 0), (10_000, 1, 0), (10_001, 1, 1)])
    func alertsStartAtEightyPercent(spent: Int64, alerts: Int, excess: Int64) throws {
        var ledger = try sampleLedger()
        try ledger.setBudget(Money(cents: 10_000), for: ledger.id("601"))
        try ledger.spend(spent, on: "2026-12-01", "Compra")
        let found = try ledger.budgetAlerts(in: month("2026-12"))
        #expect(found.count == alerts)
        #expect((found.first?.excess ?? .zero) == Money(cents: excess))
        #expect(try ledger.budgetAlerts(in: month("2027-01")).isEmpty)
    }

    @Test func alertsOpenBudgets() async throws {
        let model = try await readyModel()
        model.navigator.accountsPath = [.account(try model.ledger.id("601"))]
        model.navigator.showBudgets()
        #expect(model.navigator.section == .accounts)
        model.navigator.accountsAppeared()
        #expect(model.navigator.accountsPath == [.budgets])
        // Solo una vez: al volver a Cuentas se queda donde estaba.
        model.navigator.accountsPath = []
        model.navigator.accountsAppeared()
        #expect(model.navigator.accountsPath.isEmpty)
        // Con Cuentas ya delante no hay nada que esperar.
        model.navigator.showBudgets()
        #expect(model.navigator.accountsPath == [.budgets])
    }

    // MARK: Recurrentes

    @Test func monthlyEntriesAreGeneratedOnce() async throws {
        var ledger = try sampleLedger()
        let entry = try ledger.spend(70_000, on: "2026-12-05", "Alquiler")
        let model = try await readyModel(ledger)

        let template = try await model.repeatMonthly(entry.id)
        #expect(template.dayOfMonth == 5)
        #expect(model.ledger.pendingTemplates(in: model.today.month).isEmpty)
        #expect(try await model.generateRecurring() == 0)
        await #expect(throws: AppModel.ChangeError.ledger(.templateAlreadyExists(template.id))) {
            try await model.repeatMonthly(entry.id)
        }

        // Otro mes, sin que nada haya refrescado aún la fecha.
        try clock.set("2027-01-10T12:00:00Z")
        model.navigator.journal.query = "x"
        #expect(try await model.generateRecurring() == 1)
        #expect(model.ledger.entries.last?.day.iso == "2027-01-05")
        #expect(model.navigator.journal == JournalFilter(month: try month("2027-01")))
        #expect(try await model.generateRecurring() == 0)
        #expect(model.ledger.entries.count == 3)

        try await model.removeTemplate(template.id)
        #expect(model.ledger.templates.isEmpty)
        #expect(model.ledger.entries.count == 3)
    }

    /// Dos pulsaciones seguidas no duplican.
    @Test func simultaneousGenerationDoesNotDuplicate() async throws {
        var ledger = try sampleLedger()
        let entry = try ledger.spend(100, on: "2026-11-05", "Alquiler")
        let model = try await readyModel(ledger)
        _ = try await model.repeatMonthly(entry.id)
        async let first = model.generateRecurring()
        async let second = model.generateRecurring()
        #expect(try await first + second == 1)
        #expect(model.ledger.entries.count == 3)
    }
}
