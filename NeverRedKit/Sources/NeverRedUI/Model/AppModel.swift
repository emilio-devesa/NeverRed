import Foundation
import NeverRedCore
import NeverRedMarket
import NeverRedStore
import NeverRedTelemetry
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
    /// Última exportación de la que se tiene constancia.
    private(set) var lastExport: Date?
    var notice: Notice?
    let navigator: Navigator
    let market: MarketModel
    let lock: AppLock
    let telemetry: TelemetryModel

    private let store: LedgerStore?
    private let now: @Sendable () -> Date
    private let currentTimeZone: @Sendable () -> TimeZone
    private var isStarting = false
    private var isStartingOver = false
    private var lastChange: Task<Void, Never>?

    /// - Parameters:
    ///   - store: `nil` si el sistema no da una carpeta de datos.
    ///   - market: cotizaciones, aparte de la contabilidad.
    ///   - lock: bloqueo de la app; `nil` es el de este dispositivo.
    ///   - telemetry: `nil` si la compilación no lleva receptor.
    init(
        store: LedgerStore?, market: MarketStore? = nil, lock: AppLock? = nil,
        telemetry: TelemetryStore? = nil,
        now: @escaping @Sendable () -> Date = { Date() },
        timeZone: @escaping @Sendable () -> TimeZone = { .current }
    ) {
        self.store = store
        self.now = now
        currentTimeZone = timeZone
        let today = CalendarDay.today(at: now(), in: timeZone())
        self.today = today
        navigator = Navigator(month: today.month)
        self.market = MarketModel(store: market, now: now)
        self.lock =
            lock ?? AppLock(setting: DefaultsLockSetting(), authenticator: SystemAuthenticator())
        self.telemetry = TelemetryModel(store: telemetry)
    }

    /// Modelo con los datos reales del dispositivo.
    public static func standard() -> AppModel {
        #if DEBUG
            // Las pruebas de interfaz usan una carpeta temporal, nunca la real.
            let environment = ProcessInfo.processInfo.environment
            if let name = environment["NEVERRED_TEST_STORE"] {
                let directory = FileManager.default.temporaryDirectory
                    .appending(path: "neverred-test-\(name)", directoryHint: .isDirectory)
                // Tampoco salen a la red ni usan el llavero.
                let market = MarketStore(
                    directory: directory,
                    vault: FileVault(directory: directory, key: .alphaVantage),
                    transport: DemoTransport(), minimumGap: 0.5)
                // Sin guion, se usa la identificación real.
                let lock = AppLock(
                    setting: DefaultsLockSetting(key: "lock.enabled.\(name)"),
                    authenticator: environment["NEVERRED_TEST_LOCK"].map(DemoAuthenticator.init)
                        ?? SystemAuthenticator(),
                    grace: .seconds(3))
                return AppModel(
                    store: LedgerStore(directory: directory), market: market, lock: lock,
                    telemetry: testTelemetry(
                        environment["NEVERRED_TEST_TELEMETRY"], directory: directory))
            }
        #endif
        guard let directory = try? LedgerStore.standardDirectory() else {
            return AppModel(store: nil)
        }
        #if os(iOS)
            let vault = KeychainVault(key: .alphaVantage)
            let identity = KeychainVault(key: .telemetry)
        #else
            let vault = FileVault(directory: directory, key: .alphaVantage)
            let identity = FileVault(directory: directory, key: .telemetry)
        #endif
        return AppModel(
            store: LedgerStore(directory: directory),
            market: MarketStore(directory: directory, vault: vault),
            telemetry: telemetryStore(directory: directory, vault: identity))
    }

    /// `nil` si la compilación no lleva receptor.
    private static func telemetryStore(
        directory: URL, vault: any KeyVault,
        transport: any TelemetryTransport = NetworkTelemetryTransport()
    ) -> TelemetryStore? {
        let host = Bundle.main.object(forInfoDictionaryKey: "NeverRedTelemetryHost") as? String
        return TelemetryDestination(host: host).map {
            TelemetryStore(
                directory: directory, vault: vault, destination: $0, transport: transport,
                version: version, platform: platform)
        }
    }

    private static var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
    }

    private static var platform: String {
        #if os(iOS)
            "iOS"
        #else
            "macOS"
        #endif
    }

    #if DEBUG
        /// En las pruebas no hay telemetría, salvo que se pida: «demo» simula un
        /// receptor y «real» usa el de la compilación, solo para probar a mano.
        private static func testTelemetry(_ mode: String?, directory: URL) -> TelemetryStore? {
            let vault = FileVault(directory: directory, key: .telemetry)
            switch mode {
            case "demo":
                return TelemetryDestination(host: "receptor.example").map {
                    TelemetryStore(
                        directory: directory, vault: vault, destination: $0,
                        transport: DemoTelemetryTransport(), version: version, platform: platform)
                }
            case "real": return telemetryStore(directory: directory, vault: vault)
            default: return nil
            }
        }
    #endif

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
                // El llavero del iPhone conserva la clave aunque se borre la app.
                try? await market.eraseAll()
                try? await telemetry.eraseAll()
                phase = .welcome
            case .loaded(let document):
                lastExport = await store.lastExport()
                await telemetry.open()
                show(document)
            case .recovered(let document, let snapshot):
                lastExport = await store.lastExport()
                await telemetry.open()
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
        try await enqueue { await self.apply(body) }
    }

    /// Espera a que terminen los cambios anteriores antes de empezar.
    private func enqueue<Value: Sendable>(
        _ operation: @escaping @MainActor () async -> Result<Value, ChangeError>
    ) async throws(ChangeError) -> Value {
        let previous = lastChange
        let task = Task { () -> Result<Value, ChangeError> in
            await previous?.value
            return await operation()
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

// MARK: - Copias, exportación y borrado

extension AppModel {
    /// Días sin exportar a partir de los que Inicio lo recuerda.
    static let exportReminderDays = 30

    /// Sustituye todo por el contenido de un archivo. El almacén hace antes una
    /// copia; si no puede, no cambia nada. El nombre del perfil se conserva.
    func replace(with imported: ImportedDocument) async throws(ChangeError) {
        try await enqueue {
            await self.replaceAll { store throws(StoreError) in
                var document = imported.document
                let name = self.document.profileName
                if name.hasText { document.profileName = name }
                try await store.replaceByImport(document)
                return document
            }
        }
    }

    /// Importa un archivo ya comprobado: al empezar o en lugar de lo que haya.
    func accept(_ imported: ImportedDocument) async throws(ChangeError) {
        if phase == .welcome {
            try await begin(with: imported.document)
        } else {
            try await replace(with: imported)
        }
        telemetry.record(.ledgerImported)
    }

    /// Vuelve a una copia. El estado actual queda guardado como otra.
    func restore(_ snapshot: Snapshot) async throws(ChangeError) {
        try await enqueue {
            await self.replaceAll { store throws(StoreError) in try await store.restore(snapshot) }
        }
    }

    private func replaceAll(
        _ operation: (LedgerStore) async throws(StoreError) -> LedgerDocument
    ) async -> Result<Void, ChangeError> {
        guard phase == .ready, let store else { return .failure(.store(.notOpen)) }
        do {
            document = try await operation(store)
        } catch {
            return .failure(.store(error))
        }
        // Las pantallas abiertas pueden ser de cuentas que ya no existen.
        navigator.closeAll()
        return .success(())
    }

    /// Borra datos, copias y cotizaciones con su clave, y vuelve a la bienvenida.
    func eraseAll() async throws(ChangeError) {
        try await enqueue { () -> Result<Void, ChangeError> in
            guard self.phase == .ready, let store = self.store else {
                return .failure(.store(.notOpen))
            }
            do {
                // Van antes: si una clave no se puede borrar, no se da por hecho.
                try await self.market.eraseAll()
                try await self.telemetry.eraseAll()
            } catch {
                return .failure(.store(.writeFailed(isDiskFull: false)))
            }
            do throws(StoreError) {
                try await store.eraseAll()
            } catch {
                return .failure(.store(error))
            }
            self.lock.reset()
            self.phase = .welcome
            self.document = LedgerDocument(ledger: Ledger())
            self.lastExport = nil
            self.notice = nil
            self.navigator.reset(month: self.today.month)
            return .success(())
        }
    }

    func snapshots() async throws(ChangeError) -> [Snapshot] {
        guard let store else { throw .store(.notOpen) }
        do {
            return try await store.snapshots()
        } catch {
            throw .store(error)
        }
    }

    func document(in snapshot: Snapshot) async throws(ChangeError) -> LedgerDocument {
        guard let store else { throw .store(.notOpen) }
        do {
            return try await store.document(in: snapshot)
        } catch {
            throw .store(error)
        }
    }

    func recordExport() async {
        lastExport = await store?.recordExport()
        telemetry.record(.ledgerExported)
    }

    /// Días desde la última exportación, o `nil` si no consta ninguna.
    var daysSinceExport: Int? {
        lastExport.map { max(0, Int(now().timeIntervalSince($0) / 86_400)) }
    }

    /// Como la 2.9.1, también avisa si nunca se ha exportado.
    var isExportDue: Bool {
        !ledger.entries.isEmpty && (daysSinceExport ?? .max) >= Self.exportReminderDays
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
        if id == nil { telemetry.record(.entryCreated) }
    }

    func removeEntry(_ id: Entry.ID) async throws(ChangeError) {
        try await change { document throws(LedgerError) in
            try document.ledger.removeEntry(id)
        }
        telemetry.record(.entryRemoved)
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
        if result == .removed { navigator.close(id) }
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
        if count > 0 {
            navigator.showInJournal(today)
            telemetry.record(.recurringGenerated)
        }
        return count
    }
}
