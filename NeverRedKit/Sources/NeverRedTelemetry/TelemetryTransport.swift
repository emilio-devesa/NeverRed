import Foundation

public struct TelemetryResponse: Equatable, Sendable {
    public let status: Int
    public let body: Data

    public init(status: Int, body: Data) {
        self.status = status
        self.body = body
    }
}

/// Acceso a la red. Es un protocolo para que las pruebas nunca se conecten.
public protocol TelemetryTransport: Sendable {
    /// `nil` si no hubo respuesta.
    func post(_ body: Data, to url: URL) async -> TelemetryResponse?
}

/// Conexión real, sin cookies, caché ni redirecciones.
public struct NetworkTelemetryTransport: TelemetryTransport {
    /// Las respuestas normales no llegan a 100 bytes.
    static let maximumBytes = 10_000

    private let session: URLSession

    public init() { self.init(configuration: .ephemeral) }

    init(configuration: URLSessionConfiguration) {
        configuration.urlCache = nil
        configuration.httpCookieStorage = nil
        configuration.urlCredentialStorage = nil
        configuration.httpShouldSetCookies = false
        configuration.timeoutIntervalForRequest = 15
        configuration.timeoutIntervalForResource = 30
        // Sin el modelo ni la versión del sistema, que van en el de serie.
        configuration.httpAdditionalHeaders = ["User-Agent": "NeverRed"]
        session = URLSession(
            configuration: configuration, delegate: RedirectBlocker(), delegateQueue: nil)
    }

    public func post(_ body: Data, to url: URL) async -> TelemetryResponse? {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = body
        do {
            let (bytes, response) = try await session.bytes(for: request)
            guard let response = response as? HTTPURLResponse else { return nil }
            var data = Data()
            for try await byte in bytes {
                guard data.count < Self.maximumBytes else { break }
                data.append(byte)
            }
            return TelemetryResponse(status: response.statusCode, body: data)
        } catch {
            return nil
        }
    }
}

private final class RedirectBlocker: NSObject, URLSessionTaskDelegate {
    func urlSession(
        _ session: URLSession, task: URLSessionTask,
        willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest
    ) async -> URLRequest? { nil }
}
