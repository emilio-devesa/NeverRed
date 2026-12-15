import Foundation
import Synchronization
import Testing

@testable import NeverRedMarket

/// Conexión real contra un servidor simulado dentro del proceso: `StubServer`
/// intercepta todas las direcciones y nada sale a la red.
@Suite("Conexión", .serialized)
struct NetworkTransportTests {
    private let transport: NetworkTransport
    private let url = URL(string: "https://www.alphavantage.co/query?apikey=CLAVEDEPRUEBA")!

    init() {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubServer.self]
        transport = NetworkTransport(configuration: configuration)
        StubServer.requests.withLock { $0 = [] }
    }

    @Test func returnsTheBody() async throws {
        StubServer.reply.withLock { $0 = .body(200, Data("hola".utf8)) }
        #expect(try await transport.data(from: url) == Data("hola".utf8))
        let request = try #require(StubServer.requests.withLock { $0.first })
        #expect(request.value(forHTTPHeaderField: "User-Agent") == "NeverRed")
    }

    @Test(arguments: [404, 429, 500])
    func otherStatusesAreNotData(_ status: Int) async {
        StubServer.reply.withLock { $0 = .body(status, Data("{}".utf8)) }
        await #expect(throws: MarketError.unexpectedResponse) {
            try await transport.data(from: url)
        }
    }

    @Test func hugeResponsesAreCut() async {
        StubServer.reply.withLock {
            $0 = .body(200, Data(count: NetworkTransport.maximumBytes + 1))
        }
        await #expect(throws: MarketError.unexpectedResponse) {
            try await transport.data(from: url)
        }
    }

    @Test func noConnection() async {
        StubServer.reply.withLock { $0 = .failure }
        await #expect(throws: MarketError.offline) { try await transport.data(from: url) }
    }

    /// Seguir una redirección podría llevar la clave a otro servidor.
    @Test func redirectsAreNotFollowed() async {
        StubServer.reply.withLock { $0 = .redirect("https://otro.invalid/?apikey=CLAVEDEPRUEBA") }
        await #expect(throws: MarketError.self) { try await transport.data(from: url) }
        #expect(StubServer.requests.withLock { $0.map(\.url?.host) } == ["www.alphavantage.co"])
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
