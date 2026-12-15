import NeverRedCore
import Observation

/// Qué se está viendo. Se conserva al cambiar de sección.
@MainActor
@Observable
final class Navigator {
    enum Section: Hashable {
        case home
        case journal
        case accounts
        case reports
    }

    /// Pantallas interiores de las secciones.
    ///
    /// Todas las secciones comparten este tipo, aunque alguna no tenga
    /// pantallas: en el Mac, SwiftUI compara la ruta de la sección que se deja
    /// con la de la nueva y la app se cierra si son de tipos distintos.
    enum Route: Hashable {
        case account(Account.ID)
        case budgets
        case recurring
        case evolution
        case trialBalance
    }

    /// Hoja abierta para crear o cambiar algo.
    enum Editor: Identifiable {
        case quick(QuickEntryDraft.Kind)
        case new
        case duplicate(Entry)
        case edit(Entry)
        case newAccount
        case account(Account)
        case budget(Account)

        var id: String {
            switch self {
            case .quick(let kind): "quick-\(kind)"
            case .new: "new"
            case .duplicate(let entry): "duplicate-\(entry.id.value)"
            case .edit(let entry): "edit-\(entry.id.value)"
            case .newAccount: "new-account"
            case .account(let account): "account-\(account.id.value)"
            case .budget(let account): "budget-\(account.id.value)"
            }
        }
    }

    var section = Section.home
    var editor: Editor?
    var journal: JournalFilter
    var homePath: [Route] = []
    var journalPath: [Route] = []
    var accountsPath: [Route] = []
    var reportsPath: [Route] = []
    /// Mes de los informes; `nil` es todo el libro.
    var reportMonth: CalendarMonth?

    init(month: CalendarMonth) {
        journal = JournalFilter(month: month)
    }

    /// Después de guardar, el diario muestra el mes del asiento.
    func showInJournal(_ day: CalendarDay) {
        journal = JournalFilter(month: day.month)
    }

    /// Cierra la pantalla de una cuenta que ya no existe, en cualquier sección.
    func close(_ account: Account.ID) {
        accountsPath.removeAll { $0 == .account(account) }
        reportsPath.removeAll { $0 == .account(account) }
    }

    /// Abre Presupuestos desde cualquier sección.
    ///
    /// La ruta se fija después de cambiar de sección: en el Mac, SwiftUI vacía
    /// la de la sección en la que se entra.
    @discardableResult
    func showBudgets() -> Task<Void, Never> {
        section = .accounts
        return Task { accountsPath = [.budgets] }
    }
}
