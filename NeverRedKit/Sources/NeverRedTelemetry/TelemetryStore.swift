import Foundation
import NeverRedStore

/// Lo que se ve en Ajustes.
public struct TelemetryStatus: Equatable, Sendable {
    /// Qué ha decidido el receptor sobre esta instalación.
    public enum Enrollment: String, Codable, Sendable {
        case unknown, pending, approved, rejected
    }

    public enum Problem: Equatable, Sendable {
        /// No hubo respuesta.
        case offline
        /// El receptor respondió con un error.
        case refused
        /// No se pudo leer o guardar en el dispositivo.
        case storage
    }

    /// `nil` si aún no se ha preguntado.
    public internal(set) var consent: Bool?
    public internal(set) var enrollment = Enrollment.unknown
    public internal(set) var hasPending = false
    public internal(set) var lastSent: Date?
    public internal(set) var problem: Problem?

    public init() {}
}

/// Permiso, conteos y envío, aparte de la contabilidad.
///
/// Es el único que toca la carpeta `Telemetry`, que no entra en la exportación,
/// las copias ni la copia de seguridad del dispositivo. Sin permiso no guarda
/// nada, no crea el identificador y no se conecta.
public actor TelemetryStore {
    private struct File: Codable {
        static let currentVersion = 1

        var version = currentVersion
        var consent: Bool?
        var enrollment = TelemetryStatus.Enrollment.unknown
        var hours: [HourlyCounts] = []
        var lastSent: Date?
        var totalSends = 0
        var totalFails = 0
    }

    private struct StorageError: Error {}

    /// Lo que no se ha podido enviar se borra a los 90 días, como en la 2.9.1.
    static let retention: TimeInterval = 90 * 86_400
    /// Cada cuánto se envía si todo va bien.
    public static let regularDelay = Duration.seconds(900)
    static let maximumDelay = Duration.seconds(3_600)
    /// El receptor admite 60 peticiones cada diez minutos.
    static let maximumBatches = 10

    private let directory: URL
    private let vault: any KeyVault
    private let destination: TelemetryDestination
    private let transport: any TelemetryTransport
    private let version: String
    private let platform: String
    private let now: @Sendable () -> Date

    private var file: File?
    private var problem: TelemetryStatus.Problem?
    private var failures = 0
    private var isSending = false
    /// Cambia al desactivarla: lo que llegue después se descarta.
    private var generation = 0

    /// - Parameters:
    ///   - directory: carpeta de datos de la app.
    ///   - version: versión pública de la app.
    ///   - platform: solo el sistema, nada del dispositivo.
    public init(
        directory: URL, vault: any KeyVault, destination: TelemetryDestination,
        transport: any TelemetryTransport, version: String, platform: String,
        now: @escaping @Sendable () -> Date = { Date() }
    ) {
        self.directory = directory.appending(path: "Telemetry", directoryHint: .isDirectory)
        self.vault = vault
        self.destination = destination
        self.transport = transport
        self.version = version
        self.platform = platform
        self.now = now
    }

    // MARK: Permiso

    public func status() -> TelemetryStatus {
        var status = TelemetryStatus()
        guard let file = try? loaded() else {
            // Sin poder leerlo, ni se pregunta ni se da por aceptado.
            status.consent = false
            status.problem = .storage
            return status
        }
        status.consent = file.consent
        status.enrollment = file.enrollment
        status.hasPending = file.hours.contains { !$0.isSent }
        status.lastSent = file.lastSent
        status.problem = problem
        return status
    }

    /// Activa o desactiva el envío. Al desactivarlo se borran los conteos, el
    /// identificador y la clave: si se vuelve a activar, es otra instalación.
    @discardableResult
    public func setConsent(_ isOn: Bool) -> TelemetryStatus {
        generation += 1
        failures = 0
        problem = nil
        do {
            if isOn, try loaded().consent == true { return status() }
            var file = File()
            file.consent = isOn
            // Va antes que la clave: aunque no se pueda borrar, queda apagada.
            try save(file)
            try vault.remove()
        } catch {
            problem = .storage
        }
        return status()
    }

    /// Lo borra todo, también la respuesta: se volverá a preguntar.
    public func eraseAll() throws {
        generation += 1
        failures = 0
        problem = nil
        try vault.remove()
        do {
            try FileManager.default.removeItem(at: directory)
        } catch CocoaError.fileNoSuchFile {
            // No había nada guardado.
        }
        file = nil
    }

    // MARK: Conteo

    public func record(_ event: TelemetryEvent) {
        guard var file = try? loaded(), file.consent == true, file.enrollment != .rejected
        else { return }
        let current = hour(of: now())
        let oldest = hour(of: now().addingTimeInterval(-Self.retention))
        file.hours.removeAll { $0.hour < oldest || ($0.isSent && $0.hour != current) }
        let index =
            file.hours.firstIndex { $0.hour == current }
            ?? {
                file.hours.append(HourlyCounts(hour: current))
                return file.hours.count - 1
            }()
        file.hours[index].add(event)
        do {
            try save(file)
        } catch {
            problem = .storage
        }
    }

    private func hour(of date: Date) -> TelemetryHour {
        let text = date.formatted(.iso8601)
        return TelemetryHour(
            date: String(text.prefix(10)), hour: String(text.dropFirst(11).prefix(2)))
    }

    // MARK: Envío

    /// Pide el alta si hace falta y envía lo pendiente.
    ///
    /// - Returns: cuánto esperar antes del próximo intento.
    @discardableResult
    public func send() async -> Duration {
        guard !isSending, (try? loaded())?.consent == true else { return Self.regularDelay }
        isSending = true
        defer { isSending = false }
        let generation = generation
        let outcome: TelemetryStatus.Problem?
        do {
            outcome = try await attempt(generation)
        } catch {
            outcome = .storage
        }
        guard generation == self.generation else { return Self.regularDelay }
        problem = outcome
        guard outcome != nil else {
            failures = 0
            let isRejected = (try? loaded())?.enrollment == .rejected
            return isRejected ? Self.maximumDelay : Self.regularDelay
        }
        failures += 1
        try? update { $0.totalFails += 1 }
        // 2, 4, 8… minutos, hasta una hora.
        return min(Self.maximumDelay, .seconds(60 << min(failures, 10)))
    }

    private func attempt(_ generation: Int) async throws -> TelemetryStatus.Problem? {
        let identity = try identity()
        if try loaded().enrollment != .approved {
            let request = EnrollRequest(
                installID: identity.installID, pubkey: SSHSignature.publicKey(of: identity.key))
            let response = await transport.post(
                try JSONEncoder.telemetry.encode(request), to: destination.url(.enroll))
            guard generation == self.generation else { return nil }
            guard let response else { return .offline }
            guard response.status == 200, try enroll(TelemetryReply(response.body).enroll) else {
                return .refused
            }
        }
        for _ in 0..<Self.maximumBatches {
            guard try loaded().enrollment == .approved, let batch = try nextBatch() else {
                return nil
            }
            // El intento se cuenta antes de enviar: el lote ya lo incluye.
            try update { $0.totalSends += 1 }
            let file = try loaded()
            let body = try IngestRequest(
                installID: identity.installID, version: version, platform: platform,
                stats: .init(totalSends: file.totalSends, totalFails: file.totalFails),
                hours: batch
            ).signed(by: identity)
            let response = await transport.post(body, to: destination.url(.ingest))
            guard generation == self.generation else { return nil }
            guard let response else { return .offline }
            let reply = TelemetryReply(response.body)
            switch response.status {
            case 200 where reply.ok == true:
                try settle(batch, isSent: true)
            case 400:
                // El receptor no lo va a aceptar nunca: repetirlo atascaría el resto.
                try settle(batch, isSent: false)
                return .refused
            case 403:
                return try enroll(reply.enroll) ? nil : .refused
            default:
                return .refused
            }
        }
        return nil
    }

    private func identity() throws -> TelemetryIdentity {
        if let stored = try vault.read(), let identity = TelemetryIdentity(stored: stored) {
            return identity
        }
        let identity = TelemetryIdentity()
        try vault.save(identity.stored)
        // La nueva clave no está aprobada, aunque lo estuviera la anterior.
        try update { $0.enrollment = .unknown }
        return identity
    }

    /// Anota la decisión del receptor. `false` si la respuesta no se entiende.
    private func enroll(_ answer: String?) throws -> Bool {
        let enrollment: TelemetryStatus.Enrollment
        switch answer {
        case "pending": enrollment = .pending
        case "approved": enrollment = .approved
        case "rejected": enrollment = .rejected
        case "required": enrollment = .unknown
        default: return false
        }
        try update { file in
            file.enrollment = enrollment
            if enrollment == .rejected { file.hours = [] }
        }
        return true
    }

    /// Las horas pendientes más antiguas que caben en un lote, siempre enteras:
    /// el receptor sustituye los conteos de cada hora, no los suma.
    private func nextBatch() throws -> [HourlyCounts]? {
        var batch: [HourlyCounts] = []
        var size = 0
        for hour in try loaded().hours.filter({ !$0.isSent }).sorted(by: { $0.hour < $1.hour }) {
            size += hour.counts.count
            guard size <= IngestRequest.maximumAggregates else { break }
            batch.append(hour)
        }
        return batch.isEmpty ? nil : batch
    }

    /// Da por resueltas las horas de un lote. Si mientras tanto hubo más usos en
    /// una de ellas, se vuelve a enviar entera.
    private func settle(_ batch: [HourlyCounts], isSent: Bool) throws {
        let current = hour(of: now())
        try update { file in
            if isSent { file.lastSent = now() }
            for sent in batch {
                guard let index = file.hours.firstIndex(of: sent) else { continue }
                if isSent, sent.hour == current {
                    // Se conserva para que el siguiente conteo sea el total.
                    file.hours[index].isSent = true
                } else {
                    file.hours.remove(at: index)
                }
            }
        }
    }

    // MARK: Archivo

    private var fileURL: URL { directory.appending(path: "telemetry.json") }

    private func loaded() throws -> File {
        if let file { return file }
        let data: Data
        do {
            data = try Data(contentsOf: fileURL)
        } catch CocoaError.fileReadNoSuchFile {
            let empty = File()
            file = empty
            return empty
        }
        struct Header: Decodable { let version: Int }
        if let header = try? JSONDecoder().decode(Header.self, from: data),
            header.version > File.currentVersion
        {
            throw StorageError()
        }
        // Si está dañado, no consta el permiso: se empieza de cero y se pregunta.
        let file = (try? JSONDecoder().decode(File.self, from: data)) ?? File()
        self.file = file
        return file
    }

    private func update(_ body: (inout File) -> Void) throws {
        var updated = try loaded()
        body(&updated)
        try save(updated)
    }

    /// Guarda el archivo. Si no se puede, todo queda como estaba.
    private func save(_ updated: File) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = .sortedKeys
        let data = try encoder.encode(updated)
        try FileManager.default.createDirectory(
            at: directory, withIntermediateDirectories: true,
            attributes: [.posixPermissions: 0o700])
        // Otro dispositivo restaurado de la copia no debe hacerse pasar por este.
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        var directory = directory
        try directory.setResourceValues(values)
        #if os(iOS)
            let options: Data.WritingOptions = [
                .atomic, .completeFileProtectionUntilFirstUserAuthentication,
            ]
        #else
            let options: Data.WritingOptions = .atomic
        #endif
        try data.write(to: fileURL, options: options)
        file = updated
    }
}
