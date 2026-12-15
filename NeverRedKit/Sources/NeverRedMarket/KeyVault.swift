import Foundation

/// Dónde se guarda la clave del usuario.
public protocol KeyVault: Sendable {
    func read() throws -> String?
    func save(_ key: String) throws
    func remove() throws
}

/// Clave en un archivo que solo puede leer el usuario del Mac, dentro del
/// contenedor de la app.
///
/// El llavero no sirve en el Mac: la app no tiene identidad de firma y, después
/// de cada actualización, leerlo se queda esperando un aviso del sistema.
public struct FileVault: KeyVault {
    private let url: URL

    public init(directory: URL) {
        url = directory.appending(path: "Market/alpha-vantage-key")
    }

    public func read() throws -> String? {
        do {
            return String(decoding: try Data(contentsOf: url), as: UTF8.self)
        } catch CocoaError.fileReadNoSuchFile {
            return nil
        }
    }

    public func save(_ key: String) throws {
        try FileManager.default.createDirectory(
            at: url.deletingLastPathComponent(), withIntermediateDirectories: true,
            attributes: [.posixPermissions: 0o700])
        var temporary = url.appendingPathExtension("tmp")
        try? FileManager.default.removeItem(at: temporary)
        // Se crea ya sin permisos para los demás, no se quitan después.
        let descriptor = open(temporary.path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0o600)
        guard descriptor >= 0 else { throw CocoaError(.fileWriteUnknown) }
        let file = FileHandle(fileDescriptor: descriptor, closeOnDealloc: true)
        try file.write(contentsOf: Data(key.utf8))
        try file.synchronize()
        // Fuera de las copias de Time Machine: se puede volver a escribir.
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try temporary.setResourceValues(values)
        guard rename(temporary.path, url.path) == 0 else { throw CocoaError(.fileWriteUnknown) }
    }

    public func remove() throws {
        do {
            try FileManager.default.removeItem(at: url)
        } catch CocoaError.fileNoSuchFile {
            return
        }
    }
}

#if os(iOS)
    import Security

    /// Clave en el llavero del iPhone, sin salir del dispositivo.
    public struct KeychainVault: KeyVault {
        struct Failure: Error {
            let status: OSStatus
        }

        private let service: String

        public init(service: String = "io.github.emilio-devesa.neverred.alpha-vantage") {
            self.service = service
        }

        public func read() throws -> String? {
            var query = query
            query[kSecReturnData] = true
            var result: CFTypeRef?
            let status = SecItemCopyMatching(query as CFDictionary, &result)
            if status == errSecItemNotFound { return nil }
            guard status == errSecSuccess, let data = result as? Data else {
                throw Failure(status: status)
            }
            return String(decoding: data, as: UTF8.self)
        }

        public func save(_ key: String) throws {
            let values: [CFString: Any] = [
                kSecValueData: Data(key.utf8),
                kSecAttrAccessible: kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
            ]
            var status = SecItemUpdate(query as CFDictionary, values as CFDictionary)
            if status == errSecItemNotFound {
                status = SecItemAdd(query.merging(values) { $1 } as CFDictionary, nil)
            }
            guard status == errSecSuccess else { throw Failure(status: status) }
        }

        public func remove() throws {
            let status = SecItemDelete(query as CFDictionary)
            guard status == errSecSuccess || status == errSecItemNotFound else {
                throw Failure(status: status)
            }
        }

        private var query: [CFString: Any] {
            [
                kSecClass: kSecClassGenericPassword, kSecAttrService: service,
                kSecAttrAccount: "default",
            ]
        }
    }
#endif
