import Foundation

/// Receptor fijado al compilar la app.
public struct TelemetryDestination: Equatable, Sendable {
    enum Route: String {
        case enroll = "api/telemetry-enroll"
        case ingest = "api/telemetry-ingest"
    }

    private let base: URL

    /// - Parameter host: solo el nombre del equipo; siempre se usa HTTPS. Vacío
    ///   o mal escrito es como no tener receptor.
    public init?(host: String?) {
        guard let host, host.wholeMatch(of: /[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+/) != nil,
            let base = URL(string: "https://\(host)")
        else { return nil }
        self.base = base
    }

    /// Para probar contra una copia local del receptor.
    init(base: URL) { self.base = base }

    func url(_ route: Route) -> URL { base.appending(path: route.rawValue) }
}

/// Solicitud de alta de la instalación.
struct EnrollRequest: Encodable {
    let installID: String
    let pubkey: String
}

/// Lote de conteos. Sin la firma, es exactamente lo que se firma.
struct IngestRequest: Encodable {
    struct Stats: Encodable {
        let totalSends: Int
        let totalFails: Int
    }

    struct Aggregate: Encodable {
        let event: TelemetryEvent
        let date: String
        let hour: String
        let count: Int
    }

    static let namespace = "neverred-telemetry-v1"
    /// Máximo de conteos por lote que admite el receptor.
    static let maximumAggregates = 500

    let installID: String
    let version: String
    let platform: String
    let clientStats: Stats
    let aggregates: [Aggregate]
    private(set) var signature: String?

    init(
        installID: String, version: String, platform: String, stats: Stats, hours: [HourlyCounts]
    ) {
        self.installID = installID
        // El receptor recorta la versión antes de comprobar la firma.
        self.version = String(version.prefix(16))
        self.platform = platform
        clientStats = stats
        aggregates = hours.flatMap { hour in
            hour.counts.sorted { $0.key.rawValue < $1.key.rawValue }.map { event, count in
                Aggregate(event: event, date: hour.hour.date, hour: hour.hour.hour, count: count)
            }
        }
    }

    /// Cuerpo firmado, listo para enviar.
    func signed(by identity: TelemetryIdentity) throws -> Data {
        var request = self
        request.signature = try SSHSignature.sign(
            encoded(), with: identity.key, namespace: Self.namespace)
        return try request.encoded()
    }

    /// El receptor rehace estos mismos bytes: claves ordenadas y sin espacios.
    func encoded() throws -> Data {
        try JSONEncoder.telemetry.encode(self)
    }
}

extension JSONEncoder {
    /// El contrato usa nombres como `install_id`.
    static var telemetry: JSONEncoder {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        return encoder
    }
}

/// Respuesta del receptor. No es de fiar: solo se usa lo que se reconoce.
struct TelemetryReply: Decodable {
    let enroll: String?
    let ok: Bool?

    init(_ data: Data) {
        self = (try? JSONDecoder().decode(Self.self, from: data)) ?? TelemetryReply()
    }

    private init() {
        enroll = nil
        ok = nil
    }
}
