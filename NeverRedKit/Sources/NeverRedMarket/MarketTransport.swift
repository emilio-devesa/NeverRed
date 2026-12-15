import Foundation

/// Acceso a la red. Es un protocolo para que las pruebas nunca se conecten.
public protocol MarketTransport: Sendable {
    func data(from url: URL) async throws(MarketError) -> Data
}

/// Conexión real, sin cookies ni caché: la dirección lleva la clave y no debe
/// quedar en el disco.
struct NetworkTransport: MarketTransport {
    /// Una respuesta normal ocupa unos 20 kB.
    static let maximumBytes = 2_000_000

    private let session: URLSession

    init(configuration: URLSessionConfiguration = .ephemeral) {
        configuration.urlCache = nil
        configuration.httpCookieStorage = nil
        configuration.urlCredentialStorage = nil
        configuration.httpShouldSetCookies = false
        configuration.requestCachePolicy = .reloadIgnoringLocalCacheData
        configuration.timeoutIntervalForRequest = 25
        configuration.timeoutIntervalForResource = 60
        configuration.httpAdditionalHeaders = ["User-Agent": "NeverRed"]
        session = URLSession(
            configuration: configuration, delegate: RedirectBlocker(), delegateQueue: nil)
    }

    func data(from url: URL) async throws(MarketError) -> Data {
        do {
            let (bytes, response) = try await session.bytes(from: url)
            guard (response as? HTTPURLResponse)?.statusCode == 200 else {
                throw MarketError.unexpectedResponse
            }
            var data = Data()
            for try await byte in bytes {
                guard data.count < Self.maximumBytes else { throw MarketError.unexpectedResponse }
                data.append(byte)
            }
            return data
        } catch let error as MarketError {
            throw error
        } catch {
            // El error del sistema incluye la dirección, con la clave.
            throw .offline
        }
    }
}

/// No sigue redirecciones: la clave solo se envía a Alpha Vantage.
private final class RedirectBlocker: NSObject, URLSessionTaskDelegate {
    func urlSession(
        _ session: URLSession, task: URLSessionTask,
        willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest
    ) async -> URLRequest? { nil }
}
