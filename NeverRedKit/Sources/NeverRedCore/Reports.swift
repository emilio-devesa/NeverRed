/// Balance de comprobación: cuentas con movimientos y sus sumas.
public struct TrialBalance: Equatable, Sendable {
    public struct Row: Equatable, Sendable {
        public let account: Account
        public let totals: AccountTotals
        public let balance: Money
    }

    public let rows: [Row]
    public let debit: Money
    public let credit: Money
}

/// Evolución diaria de los saldos de activo o de pasivo.
public struct BalanceSeries: Equatable, Sendable {
    public enum Group: Sendable {
        /// Cuentas de activo; el total es el patrimonio neto.
        case assets
        /// Cuentas de pasivo; el total es la suma de los pasivos.
        case liabilities

        var accountType: AccountType {
            switch self {
            case .assets: .asset
            case .liabilities: .liability
            }
        }
    }

    public struct Line: Equatable, Sendable {
        public let account: Account
        /// Un saldo por cada día de `days`.
        public let balances: [Money]
    }

    public let days: [CalendarDay]
    public let lines: [Line]
    public let total: [Money]
}

extension Ledger {
    public func trialBalance() -> TrialBalance {
        let totals = accountTotals()
        let rows = accounts.compactMap { account -> TrialBalance.Row? in
            guard let sums = totals[account.id], sums != AccountTotals() else { return nil }
            return .init(account: account, totals: sums, balance: sums.balance(for: account.type))
        }
        return TrialBalance(
            rows: rows,
            debit: rows.reduce(.zero) { $0 + $1.totals.debit },
            credit: rows.reduce(.zero) { $0 + $1.totals.credit })
    }

    /// Saldos al final de cada uno de los últimos `dayCount` días, incluido
    /// `lastDay`. Las cuentas archivadas también aparecen.
    public func balanceSeries(
        of group: BalanceSeries.Group, dayCount: Int = 180, endingOn lastDay: CalendarDay
    ) -> BalanceSeries {
        let days = lastDay.trailing(dayCount)
        let groupAccounts = accounts.filter { $0.type == group.accountType }
        var totals: [Account.ID: AccountTotals] = [:]
        var balances: [Account.ID: [Money]] = [:]
        var total: [Money] = []
        var pending = entries[...]

        for day in days {
            while let entry = pending.first, entry.day <= day {
                for line in entry.lines { totals[line.account, default: .init()].add(line) }
                pending.removeFirst()
            }
            var sums = TypeTotals()
            for account in accounts {
                let balance = totals[account.id, default: .init()].balance(for: account.type)
                sums[account.type] += balance
                if account.type == group.accountType {
                    balances[account.id, default: []].append(balance)
                }
            }
            switch group {
            case .assets: total.append(sums.netWorth)
            case .liabilities: total.append(sums[.liability])
            }
        }
        return BalanceSeries(
            days: days,
            lines: groupAccounts.map { .init(account: $0, balances: balances[$0.id] ?? []) },
            total: total)
    }
}
