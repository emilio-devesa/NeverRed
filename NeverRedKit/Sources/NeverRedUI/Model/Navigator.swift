import NeverRedCore
import NeverRedMarket
import Observation

/// Qué se está viendo. Se conserva al cambiar de sección.
@MainActor
@Observable
final class Navigator {
    enum Section: CaseIterable, Hashable {
        case home
        case journal
        case accounts
        case reports
        case tools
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
        case loan
        case savings
        case market
        case quote(MarketSymbol)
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

    /// Lo que se puede hacer con los archivos desde la ventana principal.
    enum FileRequest {
        case exportAll
        case importAll
    }

    var section = Section.home
    var editor: Editor?
    var fileRequest: FileRequest?
    @ObservationIgnored private var isOpeningBudgets = false
    var journal: JournalFilter
    /// El cursor está en el buscador del diario.
    var isSearchingJournal = false
    var homePath: [Route] = []
    var journalPath: [Route] = []
    var accountsPath: [Route] = []
    var reportsPath: [Route] = []
    var toolsPath: [Route] = []
    /// Mes de los informes; `nil` es todo el libro.
    var reportMonth: CalendarMonth?
    // Lo escrito en los simuladores dura mientras la app está abierta.
    var loan = LoanDraft()
    var savings = SavingsDraft()

    /// Cuántas cuentas hay abiertas, para saber cuándo se abre otra.
    var openAccountLedgers: Int {
        [homePath, journalPath, accountsPath, reportsPath, toolsPath].joined().count {
            if case .account = $0 { true } else { false }
        }
    }

    init(month: CalendarMonth) {
        journal = JournalFilter(month: month)
    }

    /// Después de guardar, el diario muestra el mes del asiento.
    func showInJournal(_ day: CalendarDay) {
        journal = JournalFilter(month: day.month)
    }

    /// Lleva al buscador del diario desde cualquier sección.
    func searchJournal() {
        journalPath = []
        section = .journal
        isSearchingJournal = true
    }

    /// Cierra la pantalla de una cuenta que ya no existe, en cualquier sección.
    func close(_ account: Account.ID) {
        accountsPath.removeAll { $0 == .account(account) }
        reportsPath.removeAll { $0 == .account(account) }
    }

    /// Cierra la pantalla de un valor que ya no está en la lista.
    func close(_ symbol: MarketSymbol) {
        toolsPath.removeAll { $0 == .quote(symbol) }
    }

    /// Vuelve a la pantalla principal de cada sección, porque los datos son otros.
    func closeAll() {
        homePath = []
        journalPath = []
        accountsPath = []
        reportsPath = []
        toolsPath = []
    }

    /// Deja todo como al abrir la app por primera vez.
    func reset(month: CalendarMonth) {
        closeAll()
        section = .home
        editor = nil
        fileRequest = nil
        isSearchingJournal = false
        journal = JournalFilter(month: month)
        reportMonth = nil
        loan = LoanDraft()
        savings = SavingsDraft()
    }

    /// Abre Presupuestos desde cualquier sección.
    ///
    /// La ruta espera a que Cuentas aparezca: en el Mac, SwiftUI vacía la de la
    /// sección en la que se entra y borraría la que se fijara antes.
    func showBudgets() {
        guard section != .accounts else {
            accountsPath = [.budgets]
            return
        }
        isOpeningBudgets = true
        section = .accounts
    }

    /// La pantalla de Cuentas ya está en su sitio.
    func accountsAppeared() {
        guard isOpeningBudgets else { return }
        isOpeningBudgets = false
        accountsPath = [.budgets]
    }
}
