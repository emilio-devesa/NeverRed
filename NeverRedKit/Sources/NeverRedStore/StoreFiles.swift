import Foundation

/// Operaciones de disco que usa el almacén. Es un protocolo para que las
/// pruebas puedan hacer fallar cada una.
protocol StoreFiles: Sendable {
    func createDirectory(at url: URL) throws
    /// `nil` si el archivo no existe. Si existe y no se puede leer, es un error.
    func contents(of url: URL) throws -> Data?
    /// Archivos de una carpeta, o una lista vacía si la carpeta no existe.
    func files(in url: URL) throws -> [StoredFile]
    /// Escribe un archivo nuevo y no termina hasta que está en el disco.
    func write(_ data: Data, to url: URL) throws
    /// Sustituye el destino de una vez: queda el anterior o el nuevo.
    func move(_ source: URL, to destination: URL) throws
    /// Hace duraderos los cambios de nombre dentro de la carpeta.
    func synchronizeDirectory(at url: URL) throws
    /// Borra un archivo o una carpeta. No falla si no existe.
    func remove(_ url: URL) throws
}

struct StoredFile {
    let name: String
    let size: Int
}

struct DiskFiles: StoreFiles {
    func createDirectory(at url: URL) throws {
        var attributes: [FileAttributeKey: Any] = [.posixPermissions: 0o700]
        #if os(iOS)
            attributes[.protectionKey] = Self.protection
        #endif
        try FileManager.default.createDirectory(
            at: url, withIntermediateDirectories: true, attributes: attributes)
    }

    func contents(of url: URL) throws -> Data? {
        do {
            return try Data(contentsOf: url)
        } catch CocoaError.fileReadNoSuchFile {
            return nil
        }
    }

    func files(in url: URL) throws -> [StoredFile] {
        do {
            let items = try FileManager.default.contentsOfDirectory(
                at: url, includingPropertiesForKeys: [.fileSizeKey])
            return try items.map {
                let size = try $0.resourceValues(forKeys: [.fileSizeKey]).fileSize
                return StoredFile(name: $0.lastPathComponent, size: size ?? 0)
            }
        } catch CocoaError.fileReadNoSuchFile {
            return []
        }
    }

    func write(_ data: Data, to url: URL) throws {
        let descriptor = open(url.path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0o600)
        guard descriptor >= 0 else { throw Self.lastError() }
        defer { close(descriptor) }
        #if os(iOS)
            // Antes de escribir, para que nunca haya datos sin proteger.
            try FileManager.default.setAttributes(
                [.protectionKey: Self.protection], ofItemAtPath: url.path)
        #endif
        try data.withUnsafeBytes { buffer in
            var remaining = buffer[...]
            while !remaining.isEmpty {
                let count = Darwin.write(
                    descriptor, UnsafeRawBufferPointer(rebasing: remaining).baseAddress,
                    remaining.count)
                if count < 0 {
                    if errno == EINTR { continue }
                    throw Self.lastError()
                }
                remaining = remaining.dropFirst(count)
            }
        }
        // `fsync` puede dejar los datos en la caché del disco; F_FULLFSYNC no.
        // Algunos volúmenes no lo admiten.
        if fcntl(descriptor, F_FULLFSYNC) != 0, fsync(descriptor) != 0 {
            throw Self.lastError()
        }
    }

    func move(_ source: URL, to destination: URL) throws {
        guard rename(source.path, destination.path) == 0 else { throw Self.lastError() }
    }

    func synchronizeDirectory(at url: URL) throws {
        let descriptor = open(url.path, O_RDONLY | O_CLOEXEC)
        guard descriptor >= 0 else { throw Self.lastError() }
        defer { close(descriptor) }
        guard fsync(descriptor) == 0 else { throw Self.lastError() }
    }

    func remove(_ url: URL) throws {
        do {
            try FileManager.default.removeItem(at: url)
        } catch CocoaError.fileNoSuchFile {
            return
        }
    }

    #if os(iOS)
        /// Cifrado hasta el primer desbloqueo después de encender el iPhone.
        private static let protection = FileProtectionType.completeUntilFirstUserAuthentication
    #endif

    private static func lastError() -> POSIXError {
        POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
    }
}
