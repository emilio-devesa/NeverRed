import NeverRedCore

/// Cifras de Informes, de todo el libro o de un mes.
struct PeriodReport: Equatable {
    /// Ingresos y gastos: solo los movimientos del periodo.
    let results: TypeTotals
    /// Saldos acumulados hasta el final del periodo, para que el patrimonio sea
    /// el que había entonces.
    let balance: TypeTotals
}

extension Ledger {
    /// - Parameter month: `nil` para todo el libro.
    func report(for month: CalendarMonth?) -> PeriodReport {
        guard let month else { return .init(results: typeTotals(), balance: typeTotals()) }
        return .init(
            results: typeTotals(in: month), balance: typeTotals(through: month.lastDay))
    }
}

/// Ingresos y gastos de un mes.
struct MonthlyFlow: Equatable, Identifiable {
    let month: CalendarMonth
    let income: Money
    let expenses: Money

    var id: String { month.iso }
}

extension Ledger {
    /// Los últimos meses en orden, incluido el indicado.
    func monthlyFlows(through month: CalendarMonth, count: Int = 6) -> [MonthlyFlow] {
        month.trailing(count).map {
            let totals = typeTotals(in: $0)
            return MonthlyFlow(month: $0, income: totals[.income], expenses: totals[.expense])
        }
    }

    /// Saldos al final de cada uno de los últimos meses, el más reciente primero.
    func monthEndBalances(
        of group: BalanceSeries.Group, through month: CalendarMonth, count: Int = 6
    ) -> [BalanceSeries] {
        month.trailing(count).reversed().map {
            balanceSeries(of: group, dayCount: 1, endingOn: $0.lastDay)
        }
    }
}

/// Líneas de la gráfica de evolución.
struct Evolution: Equatable {
    enum Kind: Hashable {
        case account(Account.ID)
        /// Suma de las cuentas que no caben con un color propio.
        case others
        case total
    }

    struct Line: Equatable, Identifiable {
        let id: Kind
        /// Un saldo por cada día.
        let balances: [Money]
    }

    /// Con más colores ya no se distinguen unas cuentas de otras.
    static let maximumAccounts = 5

    let days: [CalendarDay]
    /// Primero las cuentas, en el orden del plan, y al final el total.
    let lines: [Line]

    init(_ series: BalanceSeries) {
        days = series.days
        // Una cuenta a cero todo el periodo solo añadiría una línea plana.
        let used = series.lines.filter { $0.balances.contains { $0 != .zero } }
        var lines = used.prefix(Self.maximumAccounts).map {
            Line(id: .account($0.account.id), balances: $0.balances)
        }
        let rest = used.dropFirst(Self.maximumAccounts)
        if !rest.isEmpty {
            // Un libro válido nunca desborda al sumar sus saldos.
            let sums = days.indices.map { index in
                Money(cents: rest.reduce(0) { $0 + $1.balances[index].cents })
            }
            lines.append(Line(id: .others, balances: sums))
        }
        lines.append(Line(id: .total, balances: series.total))
        self.lines = lines
    }

    var isEmpty: Bool { lines.allSatisfy { $0.balances.allSatisfy { $0 == .zero } } }

    /// Posiciones del primer día de cada mes, para el eje.
    var monthStarts: [Int] { days.indices.filter { days[$0].day == 1 } }
}

extension Money {
    /// Solo para dibujar: la posición en una gráfica no necesita el céntimo.
    var plotted: Double { Double(cents) / 100 }
}
