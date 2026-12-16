import CryptoKit
import Foundation
import NeverRedStore
import Synchronization

@testable import NeverRedTelemetry

/// Carpeta propia de cada prueba, que se borra al terminar.
final class TemporaryDirectory: Sendable {
    let url: URL

    init() {
        url = FileManager.default.temporaryDirectory
            .appending(path: "neverred-telemetry-\(UUID().uuidString)", directoryHint: .isDirectory)
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    }

    deinit { try? FileManager.default.removeItem(at: url) }
}

final class TestClock: Sendable {
    private let date: Mutex<Date>

    init(_ text: String) { date = Mutex((try? Date(text, strategy: .iso8601)) ?? .distantPast) }

    var now: Date { date.withLock { $0 } }
    func advance(_ seconds: TimeInterval) { date.withLock { $0.addTimeInterval(seconds) } }
}

/// Petición que recibió el receptor simulado.
struct Sent: Sendable {
    let route: String
    let body: Data

    var json: [String: Any] {
        (try? JSONSerialization.jsonObject(with: body)) as? [String: Any] ?? [:]
    }

    /// «evento fecha hora conteo»
    var counts: [String] {
        (json["aggregates"] as? [[String: Any]] ?? []).map {
            "\($0["event"] ?? "") \($0["date"] ?? "") \($0["hour"] ?? "") \($0["count"] ?? "")"
        }
    }
}

/// Receptor simulado: responde lo que se le diga, y por defecto acepta todo.
final class StubReceiver: TelemetryTransport {
    private struct State {
        var sent: [Sent] = []
        var replies: [TelemetryResponse?] = []
        var whileWaiting: (@Sendable () async -> Void)?
    }

    private let state = Mutex(State())

    var sent: [Sent] { state.withLock { $0.sent } }
    var routes: [String] { sent.map(\.route) }

    func reply(_ status: Int, _ body: String) {
        state.withLock { $0.replies.append(.init(status: status, body: Data(body.utf8))) }
    }

    func goOffline() { state.withLock { $0.replies.append(nil) } }

    /// Se ejecuta una vez, antes de la próxima respuesta.
    func whileWaiting(_ body: (@Sendable () async -> Void)?) {
        state.withLock { $0.whileWaiting = body }
    }

    func post(_ body: Data, to url: URL) async -> TelemetryResponse? {
        let route = url.lastPathComponent
        let (reply, wait) = state.withLock { state in
            defer { state.whileWaiting = nil }
            state.sent.append(Sent(route: route, body: body))
            let accepted = route == "telemetry-enroll" ? #"{"enroll":"approved"}"# : #"{"ok":true}"#
            return (
                state.replies.isEmpty
                    ? TelemetryResponse(status: 200, body: Data(accepted.utf8))
                    : state.replies.removeFirst(), state.whileWaiting
            )
        }
        await wait?()
        return reply
    }
}

final class MemoryVault: KeyVault {
    struct Failure: Error {}

    private let state = Mutex<(value: String?, fails: Bool)>((nil, false))

    var value: String? { state.withLock { $0.value } }
    func fail(_ fails: Bool) { state.withLock { $0.fails = fails } }

    func read() throws -> String? { try access { $0 } }
    func save(_ key: String) throws { try access { $0 = key } }
    func remove() throws { try access { $0 = nil } }

    private func access<Value: Sendable>(_ body: (inout String?) -> Value) throws -> Value {
        try state.withLock { state in
            if state.fails { throw Failure() }
            return body(&state.value)
        }
    }
}
