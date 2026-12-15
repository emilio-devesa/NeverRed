/// Libro contable completo.
///
/// Solo existe en estado válido: el inicializador y cada operación comprueban
/// los datos antes de aplicarlos. Si una operación falla, el libro no cambia.
public struct Ledger: Equatable, Sendable {
    /// Suma máxima de todos los asientos.
    ///
    /// Deja margen en `Int64` para sumar y restar los totales sin desbordar.
    public static let maximumVolume = Money(cents: 1_000_000_000_000_000_000)

    public private(set) var accounts: [Account]
    /// En orden contable: por día y, dentro del mismo día, por número.
    public private(set) var entries: [Entry]
    /// Límite mensual de cada cuenta de gasto que lo tiene.
    public private(set) var budgets: [Account.ID: Money]
    public private(set) var templates: [RecurringTemplate]
    /// Número del próximo asiento. No se reutilizan los de asientos borrados.
    public private(set) var nextEntryNumber: Int

    /// Libro vacío, sin cuentas.
    public init() {
        accounts = []
        entries = []
        budgets = [:]
        templates = []
        nextEntryNumber = 1
    }

    /// - Parameter nextEntryNumber: se corrige si ya lo usa algún asiento.
    public init(
        accounts: [Account] = [], entries: [Entry] = [], budgets: [Account.ID: Money] = [:],
        templates: [RecurringTemplate] = [], nextEntryNumber: Int = 1
    ) throws(LedgerError) {
        var accountIDs: Set<Account.ID> = []
        for account in accounts where !accountIDs.insert(account.id).inserted {
            throw .duplicateAccount(account.id)
        }

        var entryIDs: Set<Entry.ID> = []
        var volume = Money.zero
        for entry in entries {
            guard entryIDs.insert(entry.id).inserted else { throw .duplicateEntry(entry.id) }
            try Self.check(entry.content, uses: accountIDs)
            volume = try Self.volume(volume, adding: entry.total)
        }

        var templateIDs: Set<RecurringTemplate.ID> = []
        for template in templates {
            guard templateIDs.insert(template.id).inserted else {
                throw .duplicateTemplate(template.id)
            }
            try Self.check(template.content, uses: accountIDs)
        }

        for (id, limit) in budgets.sorted(by: { $0.key < $1.key }) {
            guard let account = accounts.first(where: { $0.id == id }) else {
                throw .unknownAccount(id)
            }
            try Self.check(limit, isBudgetFor: account)
        }

        self.accounts = accounts
        self.entries = entries.sorted(by: Entry.precedes)
        self.budgets = budgets
        self.templates = templates
        self.nextEntryNumber = max(nextEntryNumber, (entries.map(\.number).max() ?? 0) + 1)
    }

    public func account(_ id: Account.ID) -> Account? {
        accounts.first { $0.id == id }
    }

    public func entry(_ id: Entry.ID) -> Entry? {
        entries.first { $0.id == id }
    }

    /// Indica si algún asiento o plantilla usa la cuenta.
    public func isInUse(_ id: Account.ID) -> Bool {
        entries.contains { $0.content.uses(id) } || templates.contains { $0.content.uses(id) }
    }
}

// MARK: - Asientos

extension Ledger {
    @discardableResult
    public mutating func addEntry(
        id: Entry.ID = .random(), day: CalendarDay, description: String, content: BalancedLines
    ) throws(LedgerError) -> Entry {
        guard entry(id) == nil else { throw .duplicateEntry(id) }
        guard !description.isBlank else { throw .emptyDescription }
        let entry = try Entry(
            id: id, number: nextEntryNumber, day: day, description: description.trimmed,
            content: content)
        try Self.check(content, uses: accountIDs)
        _ = try Self.volume(volume, adding: entry.total)

        insert(entry)
        nextEntryNumber += 1
        return entry
    }

    /// Cambia un asiento y conserva su identificador y su número.
    public mutating func updateEntry(
        _ id: Entry.ID, day: CalendarDay, description: String, content: BalancedLines
    ) throws(LedgerError) {
        guard let index = entries.firstIndex(where: { $0.id == id }) else {
            throw .unknownEntry(id)
        }
        guard !description.isBlank else { throw .emptyDescription }
        let entry = try Entry(
            id: id, number: entries[index].number, day: day, description: description.trimmed,
            content: content)
        try Self.check(content, uses: accountIDs)
        _ = try Self.volume(volume - entries[index].total, adding: entry.total)

        entries.remove(at: index)
        insert(entry)
    }

    public mutating func removeEntry(_ id: Entry.ID) throws(LedgerError) {
        guard let index = entries.firstIndex(where: { $0.id == id }) else {
            throw .unknownEntry(id)
        }
        entries.remove(at: index)
    }

    private mutating func insert(_ entry: Entry) {
        let index = entries.firstIndex { Entry.precedes(entry, $0) } ?? entries.endIndex
        entries.insert(entry, at: index)
    }
}

// MARK: - Cuentas y presupuestos

extension Ledger {
    /// Qué ocurrió al pedir que se borrara una cuenta.
    public enum AccountRemoval: Sendable {
        case removed
        /// Tiene asientos o plantillas: se conserva, oculta en los selectores.
        case archived
    }

    public mutating func addAccount(_ account: Account) throws(LedgerError) {
        guard self.account(account.id) == nil else { throw .duplicateAccount(account.id) }
        accounts.append(account)
    }

    /// Sustituye la cuenta con el mismo identificador. También sirve para
    /// archivarla o recuperarla.
    ///
    /// Si deja de ser de gasto pierde su presupuesto, que ya no tendría efecto.
    public mutating func updateAccount(_ account: Account) throws(LedgerError) {
        guard let index = accounts.firstIndex(where: { $0.id == account.id }) else {
            throw .unknownAccount(account.id)
        }
        accounts[index] = account
        if account.type != .expense { budgets[account.id] = nil }
    }

    /// Borra la cuenta si nada la usa; si no, la archiva.
    @discardableResult
    public mutating func removeAccount(_ id: Account.ID) throws(LedgerError) -> AccountRemoval {
        guard let index = accounts.firstIndex(where: { $0.id == id }) else {
            throw .unknownAccount(id)
        }
        if isInUse(id) {
            let account = accounts[index]
            accounts[index] = try Account(
                id: id, code: account.code, name: account.name, type: account.type,
                isArchived: true)
            return .archived
        }
        accounts.remove(at: index)
        budgets[id] = nil
        return .removed
    }

    /// Fija el límite mensual de una cuenta de gasto; `nil` lo quita.
    public mutating func setBudget(
        _ limit: Money?, for id: Account.ID
    ) throws(LedgerError) {
        guard let account = account(id) else { throw .unknownAccount(id) }
        if let limit { try Self.check(limit, isBudgetFor: account) }
        budgets[id] = limit
    }
}

// MARK: - Plantillas recurrentes

extension Ledger {
    /// Crea una plantilla mensual a partir de un asiento.
    ///
    /// El mes del asiento cuenta como generado, porque el propio asiento ya es
    /// el de ese mes. La 2.9.1 lo dejaba pendiente y lo duplicaba.
    ///
    /// Como en la 2.9.1, no admite dos plantillas con la misma descripción.
    @discardableResult
    public mutating func addTemplate(
        id: RecurringTemplate.ID = .random(), from entryID: Entry.ID
    ) throws(LedgerError) -> RecurringTemplate {
        guard let entry = entry(entryID) else { throw .unknownEntry(entryID) }
        if let existing = templates.first(where: { $0.description == entry.description }) {
            throw .templateAlreadyExists(existing.id)
        }
        guard !templates.contains(where: { $0.id == id }) else { throw .duplicateTemplate(id) }
        let template = try RecurringTemplate(
            id: id, description: entry.description,
            dayOfMonth: min(entry.day.day, RecurringTemplate.validDays.upperBound),
            content: entry.content, lastGenerated: entry.day.month)
        templates.append(template)
        return template
    }

    public mutating func removeTemplate(_ id: RecurringTemplate.ID) throws(LedgerError) {
        guard let index = templates.firstIndex(where: { $0.id == id }) else {
            throw .unknownTemplate(id)
        }
        templates.remove(at: index)
    }

    /// Genera los asientos pendientes de ese mes y devuelve los creados.
    ///
    /// Repetirlo no duplica nada. Si un asiento no se puede crear, no se crea
    /// ninguno.
    @discardableResult
    public mutating func generateRecurring(
        in month: CalendarMonth
    ) throws(LedgerError) -> [Entry] {
        var updated = self
        var created: [Entry] = []
        for (index, template) in templates.enumerated() where template.isPending(in: month) {
            created.append(
                try updated.addEntry(
                    day: CalendarDay(month: month, clampingDay: template.dayOfMonth),
                    description: template.description, content: template.content))
            updated.templates[index] = try RecurringTemplate(
                id: template.id, description: template.description,
                dayOfMonth: template.dayOfMonth, content: template.content,
                lastGenerated: month)
        }
        self = updated
        return created
    }
}

// MARK: - Comprobaciones

extension Ledger {
    private var accountIDs: Set<Account.ID> { Set(accounts.map(\.id)) }

    private var volume: Money { entries.reduce(.zero) { $0 + $1.total } }

    private static func check(
        _ content: BalancedLines, uses known: Set<Account.ID>
    ) throws(LedgerError) {
        for line in content.lines where !known.contains(line.account) {
            throw .unknownAccount(line.account)
        }
    }

    private static func check(
        _ limit: Money, isBudgetFor account: Account
    ) throws(LedgerError) {
        guard account.type == .expense else { throw .budgetForNonExpenseAccount(account.id) }
        guard limit > .zero else { throw .budgetNotPositive(account.id) }
        guard limit <= .maximumAmount else { throw .amountTooLarge }
    }

    private static func volume(
        _ volume: Money, adding total: Money
    ) throws(LedgerError) -> Money {
        guard let sum = volume.adding(total), sum <= maximumVolume else { throw .volumeTooLarge }
        return sum
    }
}

extension BalancedLines {
    fileprivate func uses(_ id: Account.ID) -> Bool {
        lines.contains { $0.account == id }
    }
}
