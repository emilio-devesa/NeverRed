import Foundation
import Synchronization
import Testing

@testable import NeverRedTelemetry

/// Conexión real contra un servidor simulado dentro del proceso: `StubServer`
/// intercepta todas las direcciones y nada sale a la red.
@Suite("Conexión de la telemetría", .serialized)
struct NetworkTransportTests {
    private let transport: NetworkTelemetryTransport
    private let url = URL(string: "https://receptor.invalid/api/telemetry-ingest")!

    init() {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubServer.self]
        transport = NetworkTelemetryTransport(configuration: configuration)
        StubServer.requests.withLock { $0 = [] }
    }

    /// Las cabeceras no dicen nada más del dispositivo.
    @Test func postsJSON() async throws {
        StubServer.reply.withLock { $0 = .body(403, Data("hola".utf8)) }
        let response = try #require(await transport.post(Data("{}".utf8), to: url))
        #expect(response.status == 403 && response.body == Data("hola".utf8))
        let request = try #require(StubServer.requests.withLock { $0.first })
        #expect(request.httpMethod == "POST" && request.url == url)
        #expect(request.value(forHTTPHeaderField: "Content-Type") == "application/json")
        #expect(request.value(forHTTPHeaderField: "User-Agent") == "NeverRed")
        #expect(request.value(forHTTPHeaderField: "Cookie") == nil)
    }

    @Test func hugeResponsesAreCut() async throws {
        let maximum = NetworkTelemetryTransport.maximumBytes
        StubServer.reply.withLock { $0 = .body(200, Data(count: maximum * 3)) }
        let response = try #require(await transport.post(Data(), to: url))
        #expect(response.body.count == maximum)
    }

    @Test func noConnection() async {
        StubServer.reply.withLock { $0 = .failure }
        #expect(await transport.post(Data(), to: url) == nil)
    }

    /// Una redirección no puede llevar los datos a otro servidor.
    @Test func redirectsAreNotFollowed() async {
        StubServer.reply.withLock { $0 = .redirect("https://otro.invalid/") }
        let response = await transport.post(Data("{}".utf8), to: url)
        #expect(response?.status != 200)
        #expect(StubServer.requests.withLock { $0.map(\.url?.host) } == ["receptor.invalid"])
    }
}

private final class StubServer: URLProtocol {
    enum Reply {
        case body(Int, Data)
        case redirect(String)
        case failure
    }

    static let reply = Mutex(Reply.failure)
    static let requests = Mutex<[URLRequest]>([])

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        Self.requests.withLock { [request] in $0.append(request) }
        guard let url = request.url, let client else { return }
        func response(_ status: Int, _ headers: [String: String] = [:]) -> HTTPURLResponse {
            HTTPURLResponse(
                url: url, statusCode: status, httpVersion: nil, headerFields: headers)!
        }
        switch Self.reply.withLock({ $0 }) {
        case .body(let status, let data):
            client.urlProtocol(
                self, didReceive: response(status), cacheStoragePolicy: .notAllowed)
            client.urlProtocol(self, didLoad: data)
            client.urlProtocolDidFinishLoading(self)
        case .redirect(let target):
            let redirect = response(302, ["Location": target])
            client.urlProtocol(
                self, wasRedirectedTo: URLRequest(url: URL(string: target)!),
                redirectResponse: redirect)
            client.urlProtocol(self, didReceive: redirect, cacheStoragePolicy: .notAllowed)
            client.urlProtocolDidFinishLoading(self)
        case .failure:
            client.urlProtocol(self, didFailWithError: URLError(.notConnectedToInternet))
        }
    }
}
