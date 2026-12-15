/// Sumas al debe y al haber de una cuenta.
public struct AccountTotals: Hashable, Sendable {
    public internal(set) var debit = Money.zero
    public internal(set) var credit = Money.zero

    mutating func add(_ line: EntryLine) {
        debit += line.debit
        credit += line.credit
    }

    /// Saldo con signo: positivo cuando es el normal para ese tipo de cuenta.
    public func balance(for type: AccountType) -> Money {
        switch type.normalSide {
        case .debit: debit - credit
        case .credit: credit - debit
        }
    }
}

/// Suma de los saldos de todas las cuentas de cada tipo.
public struct TypeTotals: Hashable, Sendable {
    private var totals: [AccountType: Money] = [:]

    public internal(set) subscript(type: AccountType) -> Money {
        get { totals[type, default: .zero] }
        set { totals[type] = newValue }
    }

    public var result: Money { self[.income] - self[.expense] }
    public var netWorth: Money { self[.asset] - self[.liability] }

    /// Activo = Pasivo + Patrimonio + (Ingresos − Gastos).
    public var isBalanced: Bool { netWorth == self[.equity] + result }
}

extension Ledger {
    /// Sumas de todas las cuentas hasta ese día incluido, o de todo el libro.
    /// Las archivadas también cuentan.
    public func accountTotals(through day: CalendarDay? = nil) -> [Account.ID: AccountTotals] {
        accountTotals(of: entries.prefix { entry in day.map { entry.day <= $0 } ?? true })
    }

    /// Saldos acumulados hasta ese día incluido. Es la base del balance general.
    public func typeTotals(through day: CalendarDay? = nil) -> TypeTotals {
        typeTotals(from: accountTotals(through: day))
    }

    /// Solo los movimientos de ese mes. Es la base de la cuenta de resultados.
    public func typeTotals(in month: CalendarMonth) -> TypeTotals {
        typeTotals(from: accountTotals(of: entries(in: month)))
    }

    public func entries(in month: CalendarMonth) -> [Entry] {
        entries.filter { $0.day.month == month }
    }

    /// Mes del asiento más antiguo.
    public var firstMonth: CalendarMonth? { entries.first?.day.month }

    private func accountTotals(of entries: some Sequence<Entry>) -> [Account.ID: AccountTotals] {
        var totals = Dictionary(uniqueKeysWithValues: accounts.map { ($0.id, AccountTotals()) })
        for line in entries.lazy.flatMap(\.lines) {
            totals[line.account, default: AccountTotals()].add(line)
        }
        return totals
    }

    private func typeTotals(from totals: [Account.ID: AccountTotals]) -> TypeTotals {
        var result = TypeTotals()
        for account in accounts {
            result[account.type] += totals[account.id, default: .init()].balance(for: account.type)
        }
        return result
    }
}
