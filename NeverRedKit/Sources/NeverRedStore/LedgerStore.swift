import Foundation
import NeverRedCore

/// Qué se encontró al abrir los datos.
public enum StoreOpening: Equatable, Sendable {
    /// No hay datos ni copias.
    case firstLaunch
    case loaded(LedgerDocument)
    /// Los datos faltaban o estaban dañados y se usó una copia. Lo hecho
    /// después de `snapshot` se ha perdido; el archivo dañado se conserva.
    case recovered(LedgerDocument, from: Snapshot)
    /// Los datos están dañados y ninguna copia sirve. La app debe preguntar
    /// antes de llamar a `startOver(with:)`.
    case unrecoverable
}

/// Guarda el documento del usuario en el dispositivo.
///
/// Es el único que toca esos archivos. El contenido de la carpeta es:
///
///     data.lock                 bloqueo entre procesos
///     Ledger/data.json          documento actual
///     Ledger/snapshots/         copias de estados anteriores
///     Ledger/damaged/           documentos dañados que se conservan
///     Ledger/last-export        cuándo se exportó por última vez
public actor LedgerStore {
    private enum State {
        case closed
        case ready
        /// Hay datos dañados sin copia válida, pendientes de una decisión.
        case unrecoverable
    }

    private let directory: URL
    private let files: any StoreFiles
    private let now: @Sendable () -> Date
    private let timeZone: @Sendable () -> TimeZone

    private var state = State.closed
    private var lock: InstanceLock?
    /// Último documento válido que se leyó o se guardó, tal como se escribió.
    private var saved: (document: LedgerDocument, data: Data)?
    /// Falso cuando un guardado falló a medias: el disco puede tener el
    /// documento anterior o el nuevo, así que hay que volver a escribir.
    private var isSavedOnDisk = false

    init(
        directory: URL, files: any StoreFiles, now: @escaping @Sendable () -> Date,
        timeZone: @escaping @Sendable () -> TimeZone
    ) {
        self.directory = directory
        self.files = files
        self.now = now
        self.timeZone = timeZone
    }

    /// - Parameter directory: carpeta propia del almacén, normalmente
    ///   `standardDirectory()`.
    public init(directory: URL) {
        self.init(
            directory: directory, files: DiskFiles(), now: { Date() }, timeZone: { .current })
    }

    /// Carpeta de datos dentro del contenedor de la app.
    ///
    /// No se llama «NeverRed» a propósito: en el Mac ese nombre es el de la
    /// carpeta de la 2.9.1, que esta app nunca debe tocar.
    public static func standardDirectory() throws -> URL {
        try FileManager.default.url(
            for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil,
            create: false
        ).appending(path: "io.github.emilio-devesa.neverred", directoryHint: .isDirectory)
    }
}

// MARK: - Apertura

extension LedgerStore {
    /// Abre los datos y, si están dañados, intenta recuperarlos.
    public func open() throws(StoreError) -> StoreOpening {
        state = .closed
        try acquireLock()
        removeLeftovers()

        let data: Data?
        let snapshots: [Snapshot]
        do {
            data = try files.contents(of: documentURL)
            snapshots = try storedSnapshots()
        } catch {
            throw .unreadable
        }

        if let data {
            do {
                let document = try DocumentCoder.decode(data)
                markSaved(document, data)
                return .loaded(document)
            } catch {
                // Si está dañado, sigue abajo con la recuperación.
                if case .newerVersion(let version) = error { throw .newerVersion(version) }
            }
        } else if snapshots.isEmpty {
            saved = nil
            state = .ready
            return .firstLaunch
        }

        for snapshot in snapshots.sorted(by: { $0.id > $1.id }) {
            guard let document = try? document(in: snapshot) else { continue }
            try replaceDamagedDocument(data, with: document)
            return .recovered(document, from: snapshot)
        }
        state = .unrecoverable
        return .unrecoverable
    }

    /// Empieza con `document` después de que el usuario lo confirme, cuando los
    /// datos no se pueden recuperar. El archivo dañado se conserva.
    public func startOver(with document: LedgerDocument) throws(StoreError) {
        guard state == .unrecoverable else { throw .notOpen }
        let damaged: Data?
        do {
            damaged = try files.contents(of: documentURL)
        } catch {
            throw .unreadable
        }
        try replaceDamagedDocument(damaged, with: document)
    }

    private func acquireLock() throws(StoreError) {
        guard lock == nil else { return }
        do {
            try files.createDirectory(at: directory)
        } catch {
            throw .writeFailed(isDiskFull: error.isDiskFull)
        }
        do {
            lock = try InstanceLock(at: directory.appending(path: "data.lock"))
        } catch {
            throw error == .busy ? .alreadyOpen : .unreadable
        }
    }

    /// Termina un borrado interrumpido y quita los temporales de un cierre a
    /// medias. Si no se puede, no afecta a los datos: se repetirá otro día.
    private func removeLeftovers() {
        try? files.remove(erasedURL)
        for folder in [dataURL, snapshotsURL, damagedURL] {
            for file in (try? files.files(in: folder)) ?? [] where file.name.hasSuffix(".tmp") {
                try? files.remove(folder.appending(path: file.name))
            }
        }
    }

    /// Guarda aparte el documento dañado y después lo sustituye.
    private func replaceDamagedDocument(
        _ damaged: Data?, with document: LedgerDocument
    ) throws(StoreError) {
        if let damaged {
            let name = "damaged-\(Int(now().timeIntervalSince1970))-\(UUID().uuidString).json"
            do {
                try writeAtomically(damaged, to: damagedURL.appending(path: name), in: damagedURL)
            } catch {
                throw .writeFailed(isDiskFull: error.isDiskFull)
            }
        }
        try write(document)
        state = .ready
    }
}

// MARK: - Guardado

extension LedgerStore {
    /// Resultado de un guardado que sí terminó.
    public struct SaveResult: Equatable, Sendable {
        /// Tocaba una copia automática y no se pudo hacer.
        public let isSnapshotMissing: Bool
    }

    /// Guarda el documento. Si falla, en el disco sigue habiendo datos válidos
    /// y hay que volver a intentarlo: los cambios no están guardados.
    @discardableResult
    public func save(_ document: LedgerDocument) throws(StoreError) -> SaveResult {
        guard state == .ready else { throw .notOpen }
        if isSavedOnDisk, saved?.document == document {
            return SaveResult(isSnapshotMissing: false)
        }

        var isSnapshotMissing = false
        do {
            let latest = try storedSnapshots().max { $0.id < $1.id }
            if SnapshotPolicy.isDue(after: latest, now: now()) {
                try takeSnapshot(.automatic)
            }
        } catch {
            isSnapshotMissing = true
        }
        try write(document)
        removeExpiredSnapshots()
        return SaveResult(isSnapshotMissing: isSnapshotMissing)
    }

    /// Sustituye todos los datos por los de una importación, con copia previa.
    public func replaceByImport(_ document: LedgerDocument) throws(StoreError) {
        try replace(with: document, reason: .beforeImport)
    }

    private func replace(
        with document: LedgerDocument, reason: Snapshot.Reason
    ) throws(StoreError) {
        guard state == .ready else { throw .notOpen }
        do {
            try takeSnapshot(reason)
        } catch {
            throw .snapshotFailed(isDiskFull: error.isDiskFull)
        }
        // Si falla, la copia se queda: el fallo puede llegar después de haber
        // sustituido el archivo.
        try write(document)
        removeExpiredSnapshots()
    }

    private func write(_ document: LedgerDocument) throws(StoreError) {
        do {
            let data = try DocumentCoder.encode(document)
            isSavedOnDisk = false
            try files.createDirectory(at: dataURL)
            try writeAtomically(data, to: documentURL, in: dataURL)
            markSaved(document, data)
        } catch {
            throw .writeFailed(isDiskFull: error.isDiskFull)
        }
    }

    private func markSaved(_ document: LedgerDocument, _ data: Data) {
        saved = (document, data)
        isSavedOnDisk = true
        state = .ready
    }

    private func writeAtomically(_ data: Data, to url: URL, in folder: URL) throws {
        try files.createDirectory(at: folder)
        let temporary = url.appendingPathExtension("tmp")
        do {
            try files.write(data, to: temporary)
            try files.move(temporary, to: url)
        } catch {
            try? files.remove(temporary)
            throw error
        }
        try files.synchronizeDirectory(at: folder)
    }
}

// MARK: - Copias

extension LedgerStore {
    /// Copias disponibles, de la más reciente a la más antigua.
    public func snapshots() throws(StoreError) -> [Snapshot] {
        do {
            return try storedSnapshots().sorted { $0.id > $1.id }
        } catch {
            throw .unreadable
        }
    }

    /// Contenido de una copia, para restaurarla o exportarla.
    public func document(in snapshot: Snapshot) throws(StoreError) -> LedgerDocument {
        let data: Data?
        do {
            data = try files.contents(of: snapshotsURL.appending(path: snapshot.fileName))
        } catch {
            throw .unreadable
        }
        guard let data else { throw .unknownSnapshot }
        guard let document = try? DocumentCoder.decode(data), !document.isEmpty else {
            throw .invalidSnapshot
        }
        return document
    }

    /// Vuelve a una copia. Antes guarda otra del estado actual.
    public func restore(_ snapshot: Snapshot) throws(StoreError) -> LedgerDocument {
        guard state == .ready else { throw .notOpen }
        let document = try document(in: snapshot)
        try replace(with: document, reason: .beforeRestore)
        return document
    }

    private func storedSnapshots() throws -> [Snapshot] {
        try files.files(in: snapshotsURL).compactMap(Snapshot.init)
    }

    /// Copia el último estado guardado, si contiene algo.
    private func takeSnapshot(_ reason: Snapshot.Reason) throws {
        guard let saved, !saved.document.isEmpty else { return }
        let latest = try storedSnapshots().map(\.id).max() ?? 0
        let snapshot = Snapshot(
            id: latest + 1, createdAt: now(), reason: reason, size: saved.data.count)
        try writeAtomically(
            saved.data, to: snapshotsURL.appending(path: snapshot.fileName), in: snapshotsURL)
    }

    /// Si una copia no se puede borrar, se intentará en el próximo guardado.
    private func removeExpiredSnapshots() {
        guard let snapshots = try? storedSnapshots() else { return }
        for snapshot in SnapshotPolicy.expired(snapshots, in: timeZone()) {
            try? files.remove(snapshotsURL.appending(path: snapshot.fileName))
        }
    }
}

// MARK: - Última exportación

extension LedgerStore {
    /// Cuándo se exportó por última vez, o `nil` si nunca o si no se sabe.
    ///
    /// Va aparte del documento: exportar no es un cambio en la contabilidad.
    public func lastExport() -> Date? {
        guard let data = try? files.contents(of: lastExportURL),
            let seconds = Int(String(decoding: data, as: UTF8.self)), seconds > 0
        else { return nil }
        return Date(timeIntervalSince1970: TimeInterval(seconds))
    }

    /// Apunta una exportación terminada. Si falla, solo afecta al recordatorio.
    public func recordExport() -> Date? {
        guard state == .ready else { return lastExport() }
        let seconds = Int(now().timeIntervalSince1970)
        try? writeAtomically(Data(String(seconds).utf8), to: lastExportURL, in: dataURL)
        return lastExport()
    }
}

// MARK: - Borrado

extension LedgerStore {
    /// Borra los datos, las copias y los archivos dañados.
    ///
    /// Primero aparta la carpeta entera de una vez: si se interrumpe, no queda
    /// nada que se pueda recuperar por error, y al abrir se termina de borrar.
    public func eraseAll() throws(StoreError) {
        guard state != .closed else { throw .notOpen }
        do {
            try files.remove(erasedURL)
            try files.createDirectory(at: dataURL)
            try files.move(dataURL, to: erasedURL)
            saved = nil
            isSavedOnDisk = false
            state = .ready
            try files.synchronizeDirectory(at: directory)
            try files.remove(erasedURL)
        } catch {
            throw .writeFailed(isDiskFull: error.isDiskFull)
        }
    }
}

// MARK: - Rutas

extension LedgerStore {
    private var dataURL: URL { directory.appending(path: "Ledger", directoryHint: .isDirectory) }
    private var documentURL: URL { dataURL.appending(path: "data.json") }
    private var lastExportURL: URL { dataURL.appending(path: "last-export") }
    private var snapshotsURL: URL {
        dataURL.appending(path: "snapshots", directoryHint: .isDirectory)
    }
    private var damagedURL: URL { dataURL.appending(path: "damaged", directoryHint: .isDirectory) }
    private var erasedURL: URL { directory.appending(path: "Erased", directoryHint: .isDirectory) }
}
