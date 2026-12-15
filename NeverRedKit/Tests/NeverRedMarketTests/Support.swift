import Foundation
import NeverRedCore
import Synchronization
import Testing

@testable import NeverRedMarket

/// Resultados de `backend/market.py` de la 2.9.1.
struct MarketFixture: Decodable {
    struct Response: Decodable, CustomTestStringConvertible {
        let name: String
        let body: String
        let error: String?
        let days: [String]?
        let closes: [Double]?
        let minimum: Double?
        let maximum: Double?
        let change: Double?
        let trend: String?

        var testDescription: String { name }
    }
    struct Symbol: Decodable {
        let text: String
        let symbol: String?
    }
    struct Key: Decodable {
        let text: String
        let valid: Bool
    }

    let today: String
    let responses: [Response]
    let symbols: [Symbol]
    let keys: [Key]

    static let shared: MarketFixture = {
        do {
            let url = try #require(
                Bundle.module.url(
                    forResource: "market", withExtension: "json", subdirectory: "Fixtures"))
            return try JSONDecoder().decode(MarketFixture.self, from: Data(contentsOf: url))
        } catch {
            fatalError("No se pueden leer los casos de mercado: \(error)")
        }
    }()
}

/// Carpeta temporal propia de cada prueba. Se borra al terminar.
final class TemporaryDirectory: Sendable {
    let url = FileManager.default.temporaryDirectory
        .appending(path: "neverred-market-\(UUID().uuidString)", directoryHint: .isDirectory)

    init() throws {
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    }

    deinit {
        try? FileManager.default.setAttributes(
            [.posixPermissions: 0o700], ofItemAtPath: market.path)
        try? FileManager.default.removeItem(at: url)
    }

    var market: URL { url.appending(path: "Market", directoryHint: .isDirectory) }
    var file: URL { market.appending(path: "market.json") }
    var key: URL { market.appending(path: "alpha-vantage-key") }
}

/// Reloj, tiempo transcurrido y esperas, todo simulado.
final class TestTime: Sendable {
    private struct State {
        var now: Date
        var uptime: TimeInterval = 1000
        var waits: [TimeInterval] = []
    }
    private let state: Mutex<State>

    init(_ iso: String = "2026-12-15T12:00:00Z") throws {
        state = Mutex(State(now: try Date(iso, strategy: .iso8601)))
    }

    var now: Date { state.withLock { $0.now } }
    var uptime: TimeInterval { state.withLock { $0.uptime } }
    var waits: [TimeInterval] { state.withLock { $0.waits } }

    func advance(_ seconds: TimeInterval) {
        state.withLock {
            $0.now += seconds
            $0.uptime += seconds
        }
    }

    func setClock(_ iso: String) throws {
        let date = try Date(iso, strategy: .iso8601)
        state.withLock { $0.now = date }
    }

    func wait(_ seconds: TimeInterval) {
        state.withLock { $0.waits.append(seconds) }
        advance(seconds)
    }
}

/// Red simulada: responde lo que se le diga y apunta lo que se le pide.
final class FakeTransport: MarketTransport {
    private struct State {
        var responses: [String: Result<Data, MarketError>] = [:]
        var urls: [URL] = []
        var beforeAnswering: (@Sendable () async -> Void)?
    }
    private let state = Mutex(State())

    var urls: [URL] { state.withLock { $0.urls } }

    func answer(_ symbol: String, _ body: String) {
        state.withLock { $0.responses[symbol] = .success(Data(body.utf8)) }
    }

    func fail(_ symbol: String, _ error: MarketError) {
        state.withLock { $0.responses[symbol] = .failure(error) }
    }

    func beforeAnswering(_ body: (@Sendable () async -> Void)?) {
        state.withLock { $0.beforeAnswering = body }
    }

    func data(from url: URL) async throws(MarketError) -> Data {
        let symbol =
            URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?
            .first { $0.name == "symbol" }?.value ?? ""
        let (response, hook) = state.withLock {
            $0.urls.append(url)
            return ($0.responses[symbol], $0.beforeAnswering)
        }
        await hook?()
        return try (response ?? .failure(.offline)).get()
    }
}

/// Respuesta del proveedor con dos sesiones.
func prices(_ first: String, _ last: String) -> String {
    """
    {"Time Series (Daily)": {"2026-12-14": {"4. close": "\(first)"}, \
    "2026-12-15": {"4. close": "\(last)"}}}
    """
}

func symbol(_ text: String) throws -> MarketSymbol { try #require(MarketSymbol(text)) }
