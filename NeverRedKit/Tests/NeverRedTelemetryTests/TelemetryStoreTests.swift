import Foundation
import NeverRedStore
import Testing

@testable import NeverRedTelemetry

@Suite("Telemetría")
struct TelemetryStoreTests {
    private let directory = TemporaryDirectory()
    private let clock = TestClock("2026-12-15T09:30:00Z")
    private let receiver = StubReceiver()
    private let vault = MemoryVault()

    private func makeStore() throws -> TelemetryStore {
        let clock = clock
        return TelemetryStore(
            directory: directory.url, vault: vault,
            destination: try #require(TelemetryDestination(host: "receptor.example")),
            transport: receiver, version: "3.0.0", platform: "iOS", now: { clock.now })
    }

    private func enabled() async throws -> TelemetryStore {
        let store = try makeStore()
        await store.setConsent(true)
        return store
    }

    private var folder: URL { directory.url.appending(path: "Telemetry") }

    // MARK: Permiso

    /// Sin permiso no hay ni identificador, ni conteos, ni conexión. La 2.9.1
    /// se daba de alta en el receptor aunque el usuario dijera que no.
    @Test(arguments: [nil, false])
    func nothingHappensWithoutConsent(_ answer: Bool?) async throws {
        let store = try makeStore()
        if let answer { await store.setConsent(answer) }
        await store.record(.appOpened)
        await store.send()
        let status = await store.status()
        #expect(status.consent == answer)
        #expect(!status.hasPending)
        #expect(receiver.sent.isEmpty)
        #expect(vault.value == nil)
    }

    @Test func turningItOffErasesEverything() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        await store.send()
        await store.record(.homeViewed)
        let first = try #require(vault.value)
        await store.setConsent(false)
        #expect(vault.value == nil)
        let saved = try String(
            contentsOf: folder.appending(path: "telemetry.json"), encoding: .utf8)
        #expect(!saved.contains("vista_inicio") && !saved.contains("app_opened"))
        // Al volver a activarla es otra instalación, sin lo de antes.
        await store.setConsent(true)
        await store.send()
        #expect(vault.value != nil && vault.value != first)
        #expect(receiver.routes.last == "telemetry-enroll")
        #expect(await store.status().lastSent == nil)
    }

    /// Aunque la clave no se pueda borrar, queda apagada.
    @Test func turnsOffEvenIfTheKeyRemains() async throws {
        let store = try await enabled()
        vault.fail(true)
        let status = await store.setConsent(false)
        #expect(status.consent == false && status.problem == .storage)
        await store.send()
        #expect(receiver.sent.isEmpty)
    }

    @Test func turningItOffStopsTheSendInProgress() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        receiver.whileWaiting { await store.setConsent(false) }
        await store.send()
        #expect(receiver.routes == ["telemetry-enroll"])
        let status = await store.status()
        #expect(status.consent == false && status.enrollment == .unknown)
        #expect(status.lastSent == nil && vault.value == nil)
    }

    /// Activarla dos veces no cambia de instalación ni pierde conteos.
    @Test func turningItOnAgainChangesNothing() async throws {
        let store = try await enabled()
        await store.send()
        await store.record(.appOpened)
        let identity = vault.value
        let status = await store.setConsent(true)
        #expect(vault.value == identity && identity != nil)
        #expect(status.enrollment == .approved && status.hasPending)
    }

    /// El envío que se queda a medias no tapa el problema al desactivarla.
    @Test func turningItOffDuringASendKeepsItsProblem() async throws {
        let store = try await enabled()
        let vault = vault
        receiver.whileWaiting {
            vault.fail(true)
            await store.setConsent(false)
        }
        await store.send()
        let status = await store.status()
        #expect(status.consent == false && status.problem == .storage)
    }

    @Test func erasingAsksAgain() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        try await store.eraseAll()
        #expect(await store.status() == TelemetryStatus())
        #expect(vault.value == nil)
        #expect(!FileManager.default.fileExists(atPath: folder.path))
        vault.fail(true)
        await #expect(throws: (any Error).self) { try await store.eraseAll() }
    }

    @Test func surviveRestarts() async throws {
        let store = try await enabled()
        await store.record(.entryCreated)
        let identity = vault.value
        await store.send()
        let again = try makeStore()
        let status = await again.status()
        #expect(status.consent == true && status.enrollment == .approved)
        #expect(status.lastSent == clock.now)
        #expect(identity == nil && vault.value != nil)
        let installs = Set(receiver.sent.compactMap { $0.json["install_id"] as? String })
        await again.record(.entryCreated)
        await again.send()
        #expect(receiver.routes == ["telemetry-enroll", "telemetry-ingest", "telemetry-ingest"])
        #expect(Set(receiver.sent.compactMap { $0.json["install_id"] as? String }) == installs)
    }

    /// Restaurado de una copia, sin la clave: es otra instalación.
    @Test func aMissingKeyMeansANewInstallation() async throws {
        let store = try await enabled()
        await store.send()
        try vault.remove()
        await store.record(.appOpened)
        await store.send()
        #expect(receiver.routes == ["telemetry-enroll", "telemetry-enroll", "telemetry-ingest"])
        #expect(Set(receiver.sent.compactMap { $0.json["install_id"] as? String }).count == 2)
    }

    @Test func theFolderIsPrivateAndOutOfBackups() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        let values = try folder.resourceValues(forKeys: [.isExcludedFromBackupKey])
        #expect(values.isExcludedFromBackup == true)
        let mode = try FileManager.default.attributesOfItem(atPath: folder.path)[.posixPermissions]
        #expect(mode as? Int == 0o700)
    }

    // MARK: Conteo

    /// Se envía la hora entera, porque el receptor sustituye y no suma.
    @Test func sendsTotalsPerHour() async throws {
        let store = try await enabled()
        await store.record(.homeViewed)
        await store.record(.homeViewed)
        await store.record(.appOpened)
        await store.send()
        #expect(
            receiver.sent.last?.counts == [
                "app_opened 2026-12-15 09 1", "vista_inicio 2026-12-15 09 2",
            ])
        await store.record(.homeViewed)
        await store.send()
        #expect(
            receiver.sent.last?.counts == [
                "app_opened 2026-12-15 09 1", "vista_inicio 2026-12-15 09 3",
            ])
        clock.advance(3_600)
        await store.record(.homeViewed)
        await store.send()
        #expect(receiver.sent.last?.counts == ["vista_inicio 2026-12-15 10 1"])
    }

    @Test func nothingPendingMeansNoBatch() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        await store.send()
        await store.send()
        #expect(receiver.routes == ["telemetry-enroll", "telemetry-ingest"])
        #expect(await !store.status().hasPending)
    }

    /// Lo que se usa durante un envío no se pierde, aunque la hora termine
    /// mientras se espera la respuesta.
    @Test func countsDuringASendAreKept() async throws {
        let store = try await enabled()
        await store.send()
        await store.record(.appOpened)
        let clock = clock
        receiver.whileWaiting {
            await store.record(.appOpened)
            clock.advance(3_600)
        }
        await store.send()
        #expect(
            receiver.sent.map(\.counts) == [
                [], ["app_opened 2026-12-15 09 1"], ["app_opened 2026-12-15 09 2"],
            ])
        #expect(await !store.status().hasPending)
    }

    @Test func oldCountsExpire() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        clock.advance(89 * 86_400)
        await store.record(.homeViewed)
        clock.advance(2 * 86_400)
        await store.record(.journalViewed)
        await store.send()
        #expect(
            receiver.sent.last?.counts == [
                "vista_inicio 2027-03-14 09 1", "vista_diario 2027-03-16 09 1",
            ])
    }

    @Test func largeBacklogsAreSplitByWholeHours() async throws {
        let store = try await enabled()
        for _ in 0..<50 {
            for event in TelemetryEvent.allCases { await store.record(event) }
            clock.advance(3_600)
        }
        await store.send()
        #expect(receiver.sent.map(\.counts.count) == [0, 492, 108])
        #expect(await !store.status().hasPending)
    }

    // MARK: Respuestas

    @Test func pendingKeepsCounts() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        receiver.reply(200, #"{"enroll":"pending"}"#)
        #expect(await store.send() == .seconds(900))
        var status = await store.status()
        #expect(status.enrollment == .pending && status.hasPending && status.problem == nil)
        await store.send()
        status = await store.status()
        #expect(status.enrollment == .approved && !status.hasPending)
        #expect(receiver.routes == ["telemetry-enroll", "telemetry-enroll", "telemetry-ingest"])
    }

    @Test func rejectedErasesAndStopsCounting() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        receiver.reply(200, #"{"enroll":"rejected"}"#)
        #expect(await store.send() == .seconds(3_600))
        await store.record(.appOpened)
        let status = await store.status()
        #expect(status.enrollment == .rejected && !status.hasPending && status.problem == nil)
    }

    /// Revocada después de haberla aprobado.
    @Test(arguments: [
        ("required", TelemetryStatus.Enrollment.unknown), ("pending", .pending),
        ("rejected", .rejected),
    ])
    func revoked(_ answer: String, _ expected: TelemetryStatus.Enrollment) async throws {
        let store = try await enabled()
        await store.send()
        await store.record(.appOpened)
        receiver.reply(403, "{\"enroll\":\"\(answer)\"}")
        await store.send()
        let status = await store.status()
        #expect(status.enrollment == expected && status.lastSent == nil)
        #expect(status.hasPending == (expected != .rejected))
    }

    /// Nunca se da por enviado sin que el receptor lo diga.
    @Test(arguments: [
        (200, "{}"), (200, "<html>"), (200, #"{"ok":false}"#), (403, #"{"error":"Firma"}"#),
        (401, "{}"), (429, "{}"), (502, "{}"), (302, ""),
    ])
    func failuresKeepCounts(_ status: Int, _ body: String) async throws {
        let store = try await enabled()
        await store.send()
        await store.record(.appOpened)
        receiver.reply(status, body)
        #expect(await store.send() == .seconds(120))
        var result = await store.status()
        #expect(result.problem == .refused && result.hasPending && result.lastSent == nil)
        await store.send()
        result = await store.status()
        #expect(result.problem == nil && !result.hasPending && result.lastSent == clock.now)
    }

    /// Un lote inválido se descarta. En la 2.9.1 bloqueaba los siguientes.
    @Test func invalidBatchesDoNotBlockTheRest() async throws {
        let store = try await enabled()
        await store.send()
        await store.record(.appOpened)
        receiver.reply(400, #"{"error":"Lote inválido."}"#)
        await store.send()
        let status = await store.status()
        #expect(status.problem == .refused && status.lastSent == nil)
        await store.record(.homeViewed)
        await store.send()
        #expect(receiver.sent.last?.counts == ["vista_inicio 2026-12-15 09 1"])
        #expect(await store.status().problem == nil)
    }

    @Test func unknownEnrollmentAnswersAreErrors() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        receiver.reply(200, #"{"enroll":"quizás"}"#)
        await store.send()
        receiver.reply(500, #"{"enroll":"approved"}"#)
        await store.send()
        let status = await store.status()
        #expect(status.enrollment == .unknown && status.problem == .refused && status.hasPending)
        #expect(receiver.routes == ["telemetry-enroll", "telemetry-enroll"])
    }

    @Test func retriesAreSpacedUpToAnHour() async throws {
        let store = try await enabled()
        var delays: [Duration] = []
        for _ in 0..<7 {
            receiver.goOffline()
            delays.append(await store.send())
        }
        #expect(await store.status().problem == .offline)
        #expect(delays == [120, 240, 480, 960, 1_920, 3_600, 3_600].map { .seconds($0) })
        #expect(await store.send() == .seconds(900))
        receiver.goOffline()
        await store.record(.appOpened)
        #expect(await store.send() == .seconds(120))
    }

    @Test func statsIncludeTheCurrentAttempt() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        receiver.goOffline()
        await store.send()
        await store.send()
        let stats = receiver.sent.last?.json["client_stats"] as? [String: Int]
        #expect(stats == ["total_sends": 1, "total_fails": 1])
    }

    @Test func twoSendsAtOnceAreOne() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        receiver.whileWaiting { await store.send() }
        await store.send()
        #expect(receiver.routes == ["telemetry-enroll", "telemetry-ingest"])
    }

    // MARK: Archivo

    @Test func damagedFilesTurnItOff() async throws {
        try await enabled().record(.appOpened)
        try Data("{".utf8).write(to: folder.appending(path: "telemetry.json"))
        let store = try makeStore()
        await store.send()
        #expect(await store.status().consent == nil)
        #expect(receiver.sent.isEmpty)
    }

    @Test func newerFilesAreNotTouched() async throws {
        let store = try await enabled()
        await store.record(.appOpened)
        let url = folder.appending(path: "telemetry.json")
        let newer = Data(#"{"version":2,"consent":true}"#.utf8)
        try newer.write(to: url)
        let again = try makeStore()
        await again.record(.appOpened)
        await again.send()
        let status = await again.status()
        #expect(status.consent == false && status.problem == .storage)
        #expect(try Data(contentsOf: url) == newer)
        #expect(receiver.sent.isEmpty)
    }

    @Test(arguments: [
        nil, "", "receptor", "http://receptor.example", "receptor.example/otra", "a b.example",
        "usuario@receptor.example", "receptor.example:80", "$(TELEMETRY_HOST)",
    ])
    func badDestinations(_ host: String?) {
        #expect(TelemetryDestination(host: host) == nil)
    }

    @Test func destinationsAlwaysUseHTTPS() throws {
        let destination = try #require(TelemetryDestination(host: "mi-receptor.example"))
        #expect(
            destination.url(.ingest).absoluteString
                == "https://mi-receptor.example/api/telemetry-ingest")
    }
}
