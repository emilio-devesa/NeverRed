import Foundation
import NeverRedCore
import NeverRedStore
import NeverRedTelemetry
import Synchronization
import Testing

@testable import NeverRedUI

@MainActor
@Suite("Telemetría en la app")
struct TelemetryModelTests {
    private let directory = TemporaryDirectory()
    private let clock: TestClock
    private let receiver = StubReceiver()

    init() throws { clock = try TestClock() }

    private func makeModel(vault: (any KeyVault)? = nil) throws -> AppModel {
        let clock = clock
        let telemetry = TelemetryStore(
            directory: directory.url,
            vault: vault ?? FileVault(directory: directory.url, key: .telemetry),
            destination: try #require(TelemetryDestination(host: "receptor.example")),
            transport: receiver, version: "3.0.0", platform: "iOS", now: { clock.now })
        return AppModel(
            store: LedgerStore(directory: directory.url), lock: makeLock(), telemetry: telemetry,
            now: { clock.now }, timeZone: { .gmt })
    }

    /// Modelo con datos, abierto por segunda vez.
    private func reopened(vault: (any KeyVault)? = nil) async throws -> AppModel {
        try await firstLaunch()
        let model = try makeModel(vault: vault)
        await model.start()
        return model
    }

    /// Al terminar suelta los datos, que solo puede tener abiertos un modelo.
    private func firstLaunch() async throws {
        let model = try makeModel()
        await model.start()
        #expect(!model.telemetry.isAsking)
        try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
        #expect(!model.telemetry.isAsking)
    }

    private var counts: [String: Int] {
        receiver.counts
    }

    private func wait(until condition: () -> Bool) async {
        for _ in 0..<500 where !condition() { try? await Task.sleep(for: .milliseconds(2)) }
    }

    // MARK: Pregunta

    @Test func asksOnceTheSecondTime() async throws {
        do {
            let model = try await reopened()
            #expect(model.phase == .ready && model.telemetry.isAsking)
            model.telemetry.answer(false)
            #expect(!model.telemetry.isAsking)
            await wait { model.telemetry.status.consent == false }
        }
        let again = try makeModel()
        await again.start()
        #expect(!again.telemetry.isAsking && !again.telemetry.isOn)
        await again.telemetry.send()
        #expect(receiver.routes.isEmpty)
    }

    /// En el Mac, Ajustes se puede abrir con la pregunta delante.
    @Test func settingsAlsoAnswer() async throws {
        let model = try await reopened()
        #expect(model.telemetry.isAsking)
        await model.telemetry.setOn(false)
        #expect(!model.telemetry.isAsking)
    }

    @Test func acceptingTurnsItOn() async throws {
        let model = try await reopened()
        model.telemetry.answer(true)
        await wait { model.telemetry.isOn }
        #expect(model.telemetry.isOn && !model.telemetry.isAsking)
    }

    /// Sin receptor en la compilación no hay nada que preguntar ni activar.
    @Test func withoutADestinationThereIsNothing() async throws {
        let clock = clock
        do {
            let model = NeverRedUITests.makeModel(directory, clock: clock)
            await model.start()
            try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
        }
        let again = NeverRedUITests.makeModel(directory, clock: clock)
        await again.start()
        #expect(!again.telemetry.isAvailable && !again.telemetry.isAsking)
        await again.telemetry.setOn(true)
        #expect(!again.telemetry.isOn)
        let folder = directory.url.appending(path: "Telemetry").path
        #expect(!FileManager.default.fileExists(atPath: folder))
    }

    // MARK: Conteo

    @Test func countsWhatIsDone() async throws {
        let model = try await reopened()
        await model.telemetry.setOn(true)
        let ledger = model.ledger
        let (food, bank) = try (ledger.id("601"), ledger.id("572"))
        let content = try BalancedLines([
            EntryLine(account: food, side: .debit, amount: Money(cents: 7_654_321)),
            EntryLine(account: bank, side: .credit, amount: Money(cents: 7_654_321)),
        ])
        try await model.saveEntry(
            nil, day: day("2026-12-10"), description: "Secreto", content: content)
        let id = try #require(model.ledger.entries.first { $0.description == "Secreto" }?.id)
        // Cambiarlo no es crear otro.
        try await model.saveEntry(
            id, day: day("2026-12-11"), description: "Secreto", content: content)
        _ = try await model.repeatMonthly(id)
        #expect(try await model.generateRecurring() == 0)
        try clock.set("2027-01-20T12:00:00Z")
        #expect(try await model.generateRecurring() == 1)
        try await model.removeEntry(id)
        await model.recordExport()
        await model.telemetry.send()
        #expect(
            counts == [
                "asiento_creado": 1, "recurrentes_generados": 1, "asiento_eliminado": 1,
                "export_json": 1,
            ])
        // Un importe largo: uno corto puede salir en el identificador al azar.
        #expect(!receiver.bodies.contains("Secreto") && !receiver.bodies.contains("7654321"))
    }

    @Test func importingCounts() async throws {
        let model = try await reopened()
        await model.telemetry.setOn(true)
        let file = try ExportCoder.encode(model.document)
        try await model.accept(ExportCoder.decode(file))
        await model.telemetry.send()
        #expect(counts == ["import_json": 1])
    }

    /// El envío espera a que se anote todo lo anterior.
    @Test func sendsWhatWasJustDone() async throws {
        let model = try await reopened()
        await model.telemetry.setOn(true)
        for _ in 0..<40 { model.telemetry.record(.homeViewed) }
        await model.telemetry.send()
        #expect(counts == ["vista_inicio": 40])
    }

    /// Cada clave tiene su sitio: borrar una no toca la otra.
    @Test func keysAreKeptApart() throws {
        let market = FileVault(directory: directory.url, key: .alphaVantage)
        let telemetry = FileVault(directory: directory.url, key: .telemetry)
        try market.save("mercado")
        try telemetry.save("telemetría")
        #expect(try market.read() == "mercado")
        try telemetry.remove()
        #expect(try market.read() == "mercado")
    }

    @Test func failuresAreNotCounted() async throws {
        let model = try await reopened()
        await model.telemetry.setOn(true)
        await #expect(throws: (any Error).self) { try await model.removeEntry(.random()) }
        await model.telemetry.send()
        #expect(counts.isEmpty)
    }

    @Test func openingTheAppCounts() async throws {
        try await reopened().telemetry.setOn(true)
        let again = try makeModel()
        await again.start()
        await again.telemetry.send()
        #expect(counts == ["app_opened": 1])
    }

    @Test func everySectionHasItsEvent() {
        let sections: [Navigator.Section] = [.home, .journal, .accounts, .reports, .tools]
        #expect(
            sections.map { TelemetryEvent($0).rawValue } == [
                "vista_inicio", "vista_diario", "vista_cuentas", "vista_informes",
                "vista_herramientas",
            ])
    }

    @Test func openAccountLedgers() {
        let navigator = Navigator(month: CalendarDay.today(at: clock.now, in: .gmt).month)
        #expect(navigator.openAccountLedgers == 0)
        navigator.accountsPath = [.budgets, .account(.random())]
        navigator.reportsPath = [.trialBalance, .account(.random())]
        #expect(navigator.openAccountLedgers == 2)
    }

    // MARK: Envío y borrado

    @Test func sendsWhileOn() async throws {
        let model = try await reopened()
        await model.telemetry.run()
        #expect(receiver.routes.isEmpty)
        await model.telemetry.setOn(true)
        let task = Task { await model.telemetry.run() }
        await wait { model.telemetry.status.enrollment == .approved }
        #expect(receiver.routes == ["telemetry-enroll"])
        task.cancel()
        await task.value
        #expect(!model.telemetry.isSending)
    }

    @Test func eraseAllForgetsTheAnswer() async throws {
        let model = try await reopened()
        await model.telemetry.setOn(true)
        await model.telemetry.send()
        try await model.eraseAll()
        #expect(model.phase == .welcome && model.telemetry.status == TelemetryStatus())
        let folder = directory.url.appending(path: "Telemetry").path
        #expect(!FileManager.default.fileExists(atPath: folder))
    }

    /// Si la clave no se puede borrar, no se dice que se ha borrado todo.
    @Test func eraseAllStopsIfTheKeyRemains() async throws {
        let model = try await reopened(vault: BrokenVault())
        await #expect(throws: (any Error).self) { try await model.eraseAll() }
        #expect(model.phase == .ready && !model.ledger.entries.isEmpty)
    }

    /// El llavero del iPhone conserva la clave aunque se borre la app.
    @Test func aFirstLaunchErasesTheOldIdentity() async throws {
        let vault = FileVault(directory: directory.url, key: .telemetry)
        try vault.save("anterior")
        let model = try makeModel()
        await model.start()
        #expect(try model.phase == .welcome && vault.read() == nil)
    }
}

/// Receptor simulado que aprueba y acepta todo.
private final class StubReceiver: TelemetryTransport {
    private let sent = Mutex<[(route: String, body: Data)]>([])

    var routes: [String] { sent.withLock { $0.map(\.route) } }
    var bodies: String {
        sent.withLock { $0.map { String(decoding: $0.body, as: UTF8.self) }.joined() }
    }

    /// Total de cada evento, con lo último recibido de cada hora.
    var counts: [String: Int] {
        struct Batch: Decodable {
            struct Row: Decodable {
                let event, date, hour: String
                let count: Int
            }
            let aggregates: [Row]
        }
        var last: [String: [String: Int]] = [:]
        for item in sent.withLock({ $0 }) {
            guard let batch = try? JSONDecoder().decode(Batch.self, from: item.body) else {
                continue
            }
            for row in batch.aggregates {
                last[row.event, default: [:]]["\(row.date) \(row.hour)"] = row.count
            }
        }
        return last.mapValues { $0.values.reduce(0, +) }
    }

    func post(_ body: Data, to url: URL) async -> TelemetryResponse? {
        sent.withLock { $0.append((url.lastPathComponent, body)) }
        let answer =
            url.lastPathComponent == "telemetry-enroll"
            ? #"{"enroll":"approved"}"# : #"{"ok":true}"#
        return TelemetryResponse(status: 200, body: Data(answer.utf8))
    }
}

private struct BrokenVault: KeyVault {
    struct Failure: Error {}

    func read() throws -> String? { throw Failure() }
    func save(_ key: String) throws { throw Failure() }
    func remove() throws { throw Failure() }
}
