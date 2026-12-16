import Foundation
import NeverRedTelemetry
import Observation

/// Estado de la telemetría. Sin receptor en la compilación no hay nada que
/// activar: ni se pregunta, ni se cuenta, ni aparece en Ajustes.
@MainActor
@Observable
final class TelemetryModel {
    private(set) var status = TelemetryStatus()
    private(set) var isSending = false
    /// La pregunta, que se hace una sola vez.
    private(set) var isAsking = false

    private let store: TelemetryStore?
    /// Los usos se anotan en orden.
    @ObservationIgnored private var lastRecord: Task<Void, Never>?

    init(store: TelemetryStore?) { self.store = store }

    var isAvailable: Bool { store != nil }
    var isOn: Bool { status.consent == true }

    /// Al abrir la app con datos ya creados, antes de mostrarlos: la primera
    /// pantalla también se cuenta.
    func open() async {
        guard let store else { return }
        status = await store.status()
        isAsking = status.consent == nil
        record(.appOpened)
    }

    /// Envía al empezar y cada cierto tiempo, mientras la app esté abierta.
    func run() async {
        while !Task.isCancelled, isOn {
            let delay = await send()
            try? await Task.sleep(for: delay)
        }
    }

    @discardableResult
    func send() async -> Duration {
        guard let store else { return TelemetryStore.regularDelay }
        await lastRecord?.value
        isSending = true
        let delay = await store.send()
        status = await store.status()
        isSending = false
        return delay
    }

    /// Respuesta a la pregunta, que se cierra ya.
    func answer(_ isOn: Bool) {
        isAsking = false
        Task { await setOn(isOn) }
    }

    func setOn(_ isOn: Bool) async {
        // En el Mac se puede responder desde Ajustes con la pregunta abierta.
        isAsking = false
        guard let store else { return }
        status = await store.setConsent(isOn)
    }

    func record(_ event: TelemetryEvent) {
        guard isOn, let store else { return }
        let previous = lastRecord
        lastRecord = Task {
            await previous?.value
            await store.record(event)
        }
    }

    func eraseAll() async throws {
        isAsking = false
        guard let store else { return }
        try await store.eraseAll()
        status = await store.status()
    }
}

extension TelemetryEvent {
    init(_ section: Navigator.Section) {
        switch section {
        case .home: self = .homeViewed
        case .journal: self = .journalViewed
        case .accounts: self = .accountsViewed
        case .reports: self = .reportsViewed
        case .tools: self = .toolsViewed
        }
    }
}
