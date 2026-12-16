import CryptoKit
import Foundation

/// Identificador inventado de esta instalación y la clave con la que firma.
///
/// Van juntos: el receptor aprueba la pareja, y un identificador restaurado
/// de una copia sin su clave no serviría.
struct TelemetryIdentity: Sendable {
    let installID: String
    let key: Curve25519.Signing.PrivateKey

    init() {
        installID = (0..<16).map { _ in UInt8.random(in: .min ... .max) }
            .map { String(format: "%02x", $0) }.joined()
        key = Curve25519.Signing.PrivateKey()
    }

    /// Lee lo que devolvió `stored`.
    init?(stored: String) {
        let parts = stored.split(separator: " ")
        guard parts.count == 2, parts[0].count == 32, parts[0].allSatisfy(\.isHexDigit),
            let seed = Data(base64Encoded: String(parts[1])),
            let key = try? Curve25519.Signing.PrivateKey(rawRepresentation: seed)
        else { return nil }
        installID = String(parts[0])
        self.key = key
    }

    var stored: String { "\(installID) \(key.rawRepresentation.base64EncodedString())" }
}
