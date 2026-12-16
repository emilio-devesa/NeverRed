import CryptoKit
import Foundation

/// Firma Ed25519 en el formato de OpenSSH (SSHSIG, versión 1), que el receptor
/// comprueba con `ssh-keygen -Y verify`.
enum SSHSignature {
    private static let magic = Data("SSHSIG".utf8)
    private static let algorithm = "ssh-ed25519"
    private static let hash = "sha512"

    /// Clave pública como se escribe en los archivos de OpenSSH.
    static func publicKey(of key: Curve25519.Signing.PrivateKey) -> String {
        "\(algorithm) \(blob(of: key).base64EncodedString())"
    }

    /// - Parameter namespace: para qué sirve la firma; no vale para otra cosa.
    static func sign(
        _ message: Data, with key: Curve25519.Signing.PrivateKey, namespace: String
    ) throws -> String {
        // Lo que se firma no es el mensaje, sino su resumen con este encabezado.
        let digest = Data(SHA512.hash(data: message))
        let signed = magic + field(namespace) + field("") + field(hash) + field(digest)
        let signature = field(algorithm) + field(try key.signature(for: signed))

        let version = Data([0, 0, 0, 1])
        let content =
            magic + version + field(blob(of: key)) + field(namespace) + field("") + field(hash)
            + field(signature)
        let lines = content.base64EncodedString(
            options: [.lineLength76Characters, .endLineWithLineFeed])
        return "-----BEGIN SSH SIGNATURE-----\n\(lines)\n-----END SSH SIGNATURE-----\n"
    }

    private static func blob(of key: Curve25519.Signing.PrivateKey) -> Data {
        field(algorithm) + field(key.publicKey.rawRepresentation)
    }

    /// Los campos van precedidos de su longitud, en 32 bits.
    private static func field(_ data: Data) -> Data {
        withUnsafeBytes(of: UInt32(data.count).bigEndian) { Data($0) } + data
    }

    private static func field(_ text: String) -> Data { field(Data(text.utf8)) }
}
