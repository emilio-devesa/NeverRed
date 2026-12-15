import Testing

@testable import NeverRedCore

@Suite("Libro contable")
struct LedgerTests {
    // MARK: Asientos

    @Test func editingKeepsIdentityAndReorders() throws {
        var ledger = try sampleLedger()
        let first = try ledger.addEntry(
            day: day("2026-12-01"), description: " Nómina ",
            content: transfer(100, to: "banco", from: "sueldo"))
        let second = try ledger.addEntry(
            day: day("2026-12-02"), description: "Compra",
            content: transfer(30, to: "comida", from: "banco"))
        #expect(first.description == "Nómina")
        #expect([first.number, second.number] == [1, 2])

        try ledger.updateEntry(
            first.id, day: day("2026-12-03"), description: "Nómina",
            content: transfer(200, to: "banco", from: "sueldo"))
        #expect(ledger.entries.map(\.id) == [second.id, first.id])
        #expect(ledger.entry(first.id)?.number == 1)
        #expect(ledger.entry(first.id)?.total == Money(cents: 200))
        #expect(ledger.typeTotals()[.asset] == Money(cents: 170))
    }

    @Test func deletedNumbersAreNotReused() throws {
        var ledger = try sampleLedger()
        let content = try transfer(1, to: "banco", from: "sueldo")
        let first = try ledger.addEntry(
            day: day("2026-12-01"), description: "a", content: content)
        try ledger.removeEntry(first.id)
        #expect(ledger.entries.isEmpty)
        let next = try ledger.addEntry(day: day("2026-12-01"), description: "b", content: content)
        #expect(next.number == 2)
    }

    @Test func nextNumberNeverCollides() throws {
        let entry = try Entry(
            id: .random(), number: 7, day: day("2026-12-01"), description: "a",
            content: transfer(1, to: "banco", from: "sueldo"))
        let accounts = try sampleLedger().accounts
        #expect(try Ledger(accounts: accounts, entries: [entry]).nextEntryNumber == 8)
        #expect(
            try Ledger(accounts: accounts, entries: [entry], nextEntryNumber: 20).nextEntryNumber
                == 20)
    }

    @Test func failedOperationsLeaveTheLedgerUntouched() throws {
        var ledger = try sampleLedger()
        let content = try transfer(100, to: "banco", from: "sueldo")
        let entry = try ledger.addEntry(
            day: day("2026-12-01"), description: "a", content: content)
        let before = ledger
        let day = try day("2026-12-01")
        let unknown = try transfer(1, to: "nadie", from: "banco")
        let missing = try #require(Entry.ID("falta"))

        #expect(throws: LedgerError.emptyDescription) {
            try ledger.addEntry(day: day, description: " \n", content: content)
        }
        #expect(throws: LedgerError.duplicateEntry(entry.id)) {
            try ledger.addEntry(id: entry.id, day: day, description: "b", content: content)
        }
        #expect(throws: LedgerError.unknownAccount(try accountID("nadie"))) {
            try ledger.updateEntry(entry.id, day: day, description: "b", content: unknown)
        }
        #expect(throws: LedgerError.unknownEntry(missing)) {
            try ledger.updateEntry(missing, day: day, description: "b", content: content)
        }
        #expect(throws: LedgerError.unknownEntry(missing)) { try ledger.removeEntry(missing) }
        #expect(ledger == before)
    }

    // MARK: Límites

    @Test func lineLimits() throws {
        let id = try accountID("banco")
        #expect(throws: LedgerError.amountTooLarge) {
            try EntryLine(
                account: id, side: .debit, amount: Money(cents: Money.maximumAmount.cents + 1))
        }
        #expect(throws: LedgerError.negativeAmount) {
            try EntryLine(account: id, side: .debit, amount: Money(cents: .min))
        }
    }

    /// El libro se llena hasta el tope: los informes no desbordan y un céntimo
    /// más se rechaza.
    @Test func volumeLimit() throws {
        let maximum = Money.maximumAmount.cents
        let id = try accountID("banco")
        let income = try accountID("sueldo")
        let pairs = Int(Ledger.maximumVolume.cents / maximum)
        var lines: [EntryLine] = []
        for _ in 0..<pairs {
            lines.append(try EntryLine(account: id, side: .debit, amount: .maximumAmount))
            lines.append(try EntryLine(account: income, side: .credit, amount: .maximumAmount))
        }
        let remainder = Ledger.maximumVolume.cents - Int64(pairs) * maximum
        var ledger = try sampleLedger()
        let day = try day("2026-12-01")
        let entry = try ledger.addEntry(
            day: day, description: "a", content: BalancedLines(lines))
        try ledger.addEntry(
            day: day, description: "b", content: transfer(remainder, to: "banco", from: "sueldo"))

        #expect(ledger.typeTotals()[.asset] == Ledger.maximumVolume)
        #expect(ledger.typeTotals().isBalanced)
        #expect(ledger.trialBalance().debit == Ledger.maximumVolume)
        let before = ledger
        let cent = try transfer(1, to: "banco", from: "sueldo")
        #expect(throws: LedgerError.volumeTooLarge) {
            try ledger.addEntry(day: day, description: "c", content: cent)
        }
        #expect(ledger == before)
        try ledger.updateEntry(entry.id, day: day, description: "a", content: cent)
        #expect(ledger.typeTotals()[.asset].cents == remainder + 1)
    }

    // MARK: Datos iniciales

    @Test func initializerRejectsInconsistentData() throws {
        let accounts = try sampleLedger().accounts
        let bank = try accountID("banco")
        let food = try accountID("comida")
        let other = try accountID("nadie")
        let entry = try Entry(
            id: .random(), number: 1, day: day("2026-12-01"), description: "",
            content: transfer(1, to: "nadie", from: "banco"))
        let template = try RecurringTemplate(
            id: .random(), description: "a", dayOfMonth: 1,
            content: transfer(1, to: "comida", from: "banco"))

        #expect(throws: LedgerError.duplicateAccount(bank)) {
            try Ledger(accounts: accounts + [accounts[0]])
        }
        #expect(throws: LedgerError.unknownAccount(other)) {
            try Ledger(accounts: accounts, entries: [entry])
        }
        #expect(throws: LedgerError.duplicateTemplate(template.id)) {
            try Ledger(accounts: accounts, templates: [template, template])
        }
        #expect(throws: LedgerError.unknownAccount(food)) {
            try Ledger(accounts: [accounts[0]], templates: [template])
        }
        #expect(throws: LedgerError.unknownAccount(other)) {
            try Ledger(accounts: accounts, budgets: [other: Money(cents: 1)])
        }
        #expect(throws: LedgerError.budgetForNonExpenseAccount(bank)) {
            try Ledger(accounts: accounts, budgets: [bank: Money(cents: 1)])
        }
        #expect(throws: LedgerError.budgetNotPositive(food)) {
            try Ledger(accounts: accounts, budgets: [food: .zero])
        }
        #expect(throws: LedgerError.emptyAccountName) {
            try Account(id: bank, code: "", name: "  ", type: .asset)
        }
        #expect(throws: LedgerError.invalidEntryNumber(0)) {
            try Entry(
                id: entry.id, number: 0, day: entry.day, description: "", content: entry.content)
        }
    }

    // MARK: Cuentas y presupuestos

    @Test func removingAccounts() throws {
        var ledger = try sampleLedger()
        let food = try accountID("comida")
        let bank = try accountID("banco")
        try ledger.setBudget(Money(cents: 500), for: food)
        try ledger.addEntry(
            day: day("2026-12-01"), description: "a",
            content: transfer(100, to: "banco", from: "sueldo"))

        #expect(try ledger.removeAccount(bank) == .archived)
        #expect(ledger.account(bank)?.isArchived == true)
        #expect(ledger.typeTotals()[.asset] == Money(cents: 100))

        #expect(try ledger.removeAccount(food) == .removed)
        #expect(ledger.account(food) == nil)
        #expect(ledger.budgets.isEmpty)
        #expect(throws: LedgerError.unknownAccount(food)) { try ledger.removeAccount(food) }
    }

    @Test func updatingAccounts() throws {
        var ledger = try sampleLedger()
        let food = try accountID("comida")
        try ledger.setBudget(Money(cents: 500), for: food)
        try ledger.updateAccount(Account(id: food, code: "601", name: "Súper", type: .expense))
        #expect(ledger.account(food)?.name == "Súper")
        #expect(ledger.budgets[food] == Money(cents: 500))
        try ledger.updateAccount(Account(id: food, code: "601", name: "Súper", type: .asset))
        #expect(ledger.budgets[food] == nil)
        try ledger.addAccount(
            Account(id: accountID("ocio"), code: "", name: "Ocio", type: .expense))
        #expect(ledger.accounts.count == 6)
        #expect(throws: LedgerError.duplicateAccount(food)) {
            try ledger.addAccount(Account(id: food, code: "", name: "x", type: .expense))
        }
    }

    @Test func settingBudgets() throws {
        var ledger = try sampleLedger()
        let food = try accountID("comida")
        try ledger.setBudget(Money(cents: 500), for: food)
        #expect(throws: LedgerError.budgetNotPositive(food)) {
            try ledger.setBudget(.zero, for: food)
        }
        #expect(ledger.budgets[food] == Money(cents: 500))
        try ledger.setBudget(nil, for: food)
        #expect(ledger.budgets.isEmpty)
    }

    @Test func trialBalanceListsOnlyUsedAccounts() throws {
        var ledger = try sampleLedger()
        try ledger.addEntry(
            day: day("2026-12-01"), description: "a",
            content: transfer(100, to: "banco", from: "sueldo"))
        let report = ledger.trialBalance()
        #expect(report.rows.map(\.account.id.value) == ["banco", "sueldo"])
        #expect(report.rows.map(\.balance.cents) == [100, 100])
        #expect(report.debit == Money(cents: 100))
        #expect(report.credit == Money(cents: 100))
    }

    // MARK: Recurrentes

    @Test func generatingTwiceDoesNotDuplicate() throws {
        var ledger = try sampleLedger()
        let entry = try ledger.addEntry(
            day: day("2026-01-31"), description: "Alquiler",
            content: transfer(700, to: "comida", from: "banco"))
        let template = try ledger.addTemplate(from: entry.id)
        #expect(template.dayOfMonth == 28)
        #expect(throws: LedgerError.templateAlreadyExists(template.id)) {
            try ledger.addTemplate(from: entry.id)
        }

        let created = try ledger.generateRecurring(in: month("2026-02"))
        #expect(created.map(\.day.iso) == ["2026-02-28"])
        #expect(created.map(\.number) == [2])
        #expect(created.first?.content == entry.content)
        #expect(try ledger.generateRecurring(in: month("2026-02")).isEmpty)
        #expect(ledger.entries.count == 2)
        #expect(try ledger.generateRecurring(in: month("2026-03")).count == 1)

        try ledger.removeTemplate(template.id)
        #expect(try ledger.generateRecurring(in: month("2026-04")).isEmpty)
        #expect(throws: LedgerError.unknownTemplate(template.id)) {
            try ledger.removeTemplate(template.id)
        }
    }

    @Test func generationIsAllOrNothing() throws {
        let content = try transfer(1, to: "comida", from: "banco")
        let templates = try ["a", "b"].map {
            try RecurringTemplate(id: .random(), description: $0, dayOfMonth: 1, content: content)
        }
        // Solo queda un número libre para dos asientos.
        var ledger = try Ledger(
            accounts: sampleLedger().accounts, templates: templates,
            nextEntryNumber: Entry.validNumbers.upperBound)
        let before = ledger
        let month = try month("2026-12")
        #expect(throws: LedgerError.self) { try ledger.generateRecurring(in: month) }
        #expect(ledger == before)
    }
}
