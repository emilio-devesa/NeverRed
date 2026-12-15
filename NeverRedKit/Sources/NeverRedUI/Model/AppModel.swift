import Foundation
import NeverRedCore
import NeverRedStore
import Observation

/// Estado de la app. Las vistas leen de aquí y nunca tocan el disco.
///
/// Un cambio solo se ve cuando ya está guardado: si el guardado falla, el
/// documento sigue como estaba y quien lo pidió recibe el error.
@MainActor
@Observable
public final class AppModel {
    enum Phase: Equatable {
        case loading
        case welcome
        case ready
        case blocked(Obstacle)
    }

    /// Motivo por el que la app no puede mostrar los datos.
    enum Obstacle: Equatable {
        case alreadyOpen
        case newerVersion
        case unreadable
        case diskFull
        case unrecoverable
    }

    /// Aviso que no impide seguir usando la app.
    enum Notice: Equatable {
        case recovered(Date)
        case snapshotMissing
    }

    enum ChangeError: Error, Equatable {
        case draft(DraftIssue)
        case ledger(LedgerError)
        case store(StoreError)
    }

    private(set) var phase = Phase.loading
    private(set) var document = LedgerDocument(ledger: Ledger())
    private(set) var today: CalendarDay
    var notice: Notice?
    let navigator: Navigator

    private let store: LedgerStore?
    private let now: @Sendable () -> Date
    private let currentTimeZone: @Sendable () -> TimeZone
    private var isStarting = false
    private var isStartingOver = false
    private var lastChange: Task<Void, Never>?

    /// - Parameter store: `nil` si el sistema no da una carpeta de datos.
    init(
        store: LedgerStore?, now: @escaping @Sendable () -> Date = { Date() },
        timeZone: @escaping @Sendable () -> TimeZone = { .current }
    ) {
        self.store = store
        self.now = now
        currentTimeZone = timeZone
        let today = CalendarDay.today(at: now(), in: timeZone())
        self.today = today
        navigator = Navigator(month: today.month)
    }

    /// Modelo con los datos reales del dispositivo.
    public static func standard() -> AppModel {
        #if DEBUG
            // Las pruebas de interfaz usan una carpeta temporal, nunca la real.
            if let name = ProcessInfo.processInfo.environment["NEVERRED_TEST_STORE"] {
                let directory = FileManager.default.temporaryDirectory
                    .appending(path: "neverred-test-\(name)", directoryHint: .isDirectory)
                return AppModel(store: LedgerStore(directory: directory))
            }
        #endif
        return AppModel(store: (try? LedgerStore.standardDirectory()).map(LedgerStore.init))
    }

    var ledger: Ledger { document.ledger }
    var timeZone: TimeZone { currentTimeZone() }

    // MARK: Arranque

    /// Abre los datos. Se puede repetir si antes no se pudieron leer.
    public func start() async {
        switch phase {
        case .loading, .blocked: break
        case .welcome, .ready: return
        }
        guard !isStarting else { return }
        guard let store else {
            phase = .blocked(.unreadable)
            return
        }
        isStarting = true
        defer { isStarting = false }
        do {
            switch try await store.open() {
            case .firstLaunch:
                phase = .welcome
            case .loaded(let document):
                show(document)
            case .recovered(let document, let snapshot):
                show(document)
                notice = .recovered(snapshot.createdAt)
            case .unrecoverable:
                phase = .blocked(.unrecoverable)
            }
        } catch {
            phase = .blocked(Obstacle(error))
        }
    }

    /// El usuario acepta empezar de cero: sus datos dañados no tienen copia.
    func confirmStartOver() {
        guard phase == .blocked(.unrecoverable) else { return }
        isStartingOver = true
        phase = .welcome
    }

    /// Guarda el primer documento, al terminar la bienvenida.
    func begin(with document: LedgerDocument) async throws(ChangeError) {
        guard phase == .welcome, let store else { throw .store(.notOpen) }
        do {
            if isStartingOver {
                try await store.startOver(with: document)
            } else {
                try await store.save(document)
            }
        } catch {
            throw .store(error)
        }
        isStartingOver = false
        show(document)
    }

    /// Actualiza el día al volver a la app o al pasar la medianoche.
    public func refreshToday() {
        let day = CalendarDay.today(at: now(), in: timeZone)
        guard day != today else { return }
        // Quien estaba viendo el mes en curso sigue viéndolo.
        if navigator.journal.month == today.month { navigator.journal.month = day.month }
        today = day
    }

    private func show(_ document: LedgerDocument) {
        self.document = document
        phase = .ready
    }

    // MARK: Cambios

    /// Aplica un cambio y lo guarda. Los cambios van de uno en uno, en orden.
    @discardableResult
    func change<Value: Sendable>(
        _ body: @escaping (inout LedgerDocument) throws(LedgerError) -> Value
    ) async throws(ChangeError) -> Value {
        let previous = lastChange
        let task = Task { () -> Result<Value, ChangeError> in
            await previous?.value
            return await apply(body)
        }
        lastChange = Task { _ = await task.value }
        return try await task.value.get()
    }

    private func apply<Value>(
        _ body: (inout LedgerDocument) throws(LedgerError) -> Value
    ) async -> Result<Value, ChangeError> {
        guard phase == .ready, let store else { return .failure(.store(.notOpen)) }
        var updated = document
        let value: Value
        do {
            value = try body(&updated)
        } catch {
            return .failure(.ledger(error))
        }
        do {
            let result = try await store.save(updated)
            document = updated
            if result.isSnapshotMissing { notice = .snapshotMissing }
            return .success(value)
        } catch {
            return .failure(.store(error))
        }
    }
}

extension AppModel.Obstacle {
    init(_ error: StoreError) {
        switch error {
        case .alreadyOpen: self = .alreadyOpen
        case .newerVersion: self = .newerVersion
        case .writeFailed(isDiskFull: true), .snapshotFailed(isDiskFull: true): self = .diskFull
        default: self = .unreadable
        }
    }
}

// MARK: - Cambios de cada pantalla

extension AppModel {
    /// Guarda un borrador como asiento nuevo o en lugar del indicado.
    func save(_ draft: some SavableDraft, replacing id: Entry.ID?) async throws(ChangeError) {
        let content: BalancedLines
        do {
            content = try draft.content()
        } catch {
            throw .draft(error)
        }
        try await saveEntry(id, day: draft.day, description: draft.description, content: content)
    }

    /// Crea un asiento, o cambia el indicado, y muestra su mes en el diario.
    func saveEntry(
        _ id: Entry.ID?, day: CalendarDay, description: String, content: BalancedLines
    ) async throws(ChangeError) {
        try await change { document throws(LedgerError) in
            if let id {
                try document.ledger.updateEntry(
                    id, day: day, description: description, content: content)
            } else {
                try document.ledger.addEntry(day: day, description: description, content: content)
            }
        }
        navigator.showInJournal(day)
    }

    func removeEntry(_ id: Entry.ID) async throws(ChangeError) {
        try await change { document throws(LedgerError) in
            try document.ledger.removeEntry(id)
        }
    }

    func updateProfile(name: String, currency: CurrencyCode) async throws(ChangeError) {
        try await change { document in
            document.profileName = name.trimmed
            document.currency = currency
        }
    }

    // MARK: Cuentas

    /// Crea una cuenta o cambia la indicada, que sigue archivada si lo estaba.
    func saveAccount(_ draft: AccountDraft, replacing id: Account.ID?) async throws(ChangeError) {
        try await change { document throws(LedgerError) in
            if let id {
                guard let current = document.ledger.account(id) else { throw .unknownAccount(id) }
                try document.ledger.updateAccount(
                    draft.account(id: id, isArchived: current.isArchived))
            } else {
                try document.ledger.addAccount(draft.account(id: .random(), isArchived: false))
            }
        }
    }

    /// Borra la cuenta o, si algo la usa, la archiva.
    @discardableResult
    func removeAccount(_ id: Account.ID) async throws(ChangeError) -> Ledger.AccountRemoval {
        let result = try await change { document throws(LedgerError) in
            try document.ledger.removeAccount(id)
        }
        if result == .removed { navigator.accountsPath.removeAll { $0 == .account(id) } }
        return result
    }

    func restoreAccount(_ id: Account.ID) async throws(ChangeError) {
        try await change { document throws(LedgerError) in
            guard let current = document.ledger.account(id) else { throw .unknownAccount(id) }
            try document.ledger.updateAccount(
                AccountDraft(current).account(id: id, isArchived: false))
        }
    }

    /// Devuelve cuántas cuentas del plan base faltaban.
    func addMissingBaseAccounts() async throws(ChangeError) -> Int {
        try await change { document throws(LedgerError) in
            try document.ledger.addMissingBaseAccounts().count
        }
    }

    /// Guarda el límite mensual. Vacío o cero lo quita.
    func saveBudget(_ draft: BudgetDraft, for id: Account.ID) async throws(ChangeError) {
        let limit: Money?
        do {
            limit = try draft.limit()
        } catch {
            throw .draft(error)
        }
        try await change { document throws(LedgerError) in
            try document.ledger.setBudget(limit, for: id)
        }
    }

    // MARK: Recurrentes

    func repeatMonthly(_ id: Entry.ID) async throws(ChangeError) -> RecurringTemplate {
        try await change { document throws(LedgerError) in
            try document.ledger.addTemplate(from: id)
        }
    }

    func removeTemplate(_ id: RecurringTemplate.ID) async throws(ChangeError) {
        try await change { document throws(LedgerError) in
            try document.ledger.removeTemplate(id)
        }
    }

    /// Genera los asientos pendientes del mes en curso y dice cuántos son.
    func generateRecurring() async throws(ChangeError) -> Int {
        refreshToday()
        let month = today.month
        let count = try await change { document throws(LedgerError) in
            try document.ledger.generateRecurring(in: month).count
        }
        if count > 0 { navigator.showInJournal(today) }
        return count
    }
}
