import NeverRedCore

/// Movimiento de una cuenta en una lista. Un asiento puede tener varias líneas
/// de la misma cuenta, así que su identificador no basta.
struct MovementItem: Identifiable, Equatable {
    struct ID: Hashable {
        let entry: Entry.ID
        let position: Int
    }

    let id: ID
    let movement: AccountLedger.Movement
}

extension AccountLedger {
    /// Movimientos del más reciente al más antiguo, filtrados por descripción.
    /// El saldo de cada uno es el real: el filtro no lo recalcula.
    func items(matching query: String) -> [MovementItem] {
        movements.enumerated().reversed()
            .filter { !query.hasText || $0.element.entry.description.matches(query) }
            .map { MovementItem(id: .init(entry: $1.entry.id, position: $0), movement: $1) }
    }
}

extension BudgetStatus {
    /// Lo gastado por encima del límite; cero si no se ha superado.
    var excess: Money {
        guard let limit, spent > limit else { return .zero }
        return Money(cents: spent.cents - limit.cents)
    }
}

extension Ledger {
    func pendingTemplates(in month: CalendarMonth) -> [RecurringTemplate] {
        templates.filter { $0.isPending(in: month) }
    }

    /// Presupuestos del mes que han llegado al aviso o lo han superado.
    func budgetAlerts(in month: CalendarMonth) -> [BudgetStatus] {
        budgetStatuses(in: month).filter { $0.level == .warning || $0.level == .exceeded }
    }
}
