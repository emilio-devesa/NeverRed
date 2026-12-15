/// Gasto de una cuenta en un mes frente a su límite.
public struct BudgetStatus: Equatable, Sendable {
    public enum Level: Sendable {
        case unlimited
        case normal
        /// A partir del 80 % del límite, incluido.
        case warning
        /// Por encima del límite.
        case exceeded
    }

    public let account: Account
    /// Puede ser negativo si las devoluciones superan a los gastos.
    public let spent: Money
    public let limit: Money?

    public var level: Level {
        guard let limit else { return .unlimited }
        if spent > limit { return .exceeded }
        // 80 % = 4/5. Con enteros no hay redondeo, y `maximumVolume` evita el
        // desbordamiento.
        return spent.cents * 5 >= limit.cents * 4 ? .warning : .normal
    }

    /// Porcentaje usado, de 0 a 100. Se trunca para que no muestre 80 % antes
    /// de que salte el aviso.
    public var usedPercentage: Int? {
        guard let limit else { return nil }
        if spent >= limit { return 100 }
        return spent > .zero ? Int(spent.cents * 100 / limit.cents) : 0
    }
}

extension Ledger {
    /// Estado de las cuentas de gasto no archivadas en ese mes.
    public func budgetStatuses(in month: CalendarMonth) -> [BudgetStatus] {
        var spent: [Account.ID: AccountTotals] = [:]
        for line in entries(in: month).flatMap(\.lines) {
            spent[line.account, default: .init()].add(line)
        }
        return accounts.filter { $0.type == .expense && !$0.isArchived }.map { account in
            BudgetStatus(
                account: account,
                spent: spent[account.id, default: .init()].balance(for: .expense),
                limit: budgets[account.id])
        }
    }
}
