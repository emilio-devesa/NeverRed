import Foundation
import NeverRedCore
import NeverRedStore

/// Último dato descargado de un valor.
public struct MarketQuote: Equatable, Sendable, Identifiable, Codable {
    public let symbol: MarketSymbol
    public let updatedAt: Date
    public let series: PriceSeries

    public var id: MarketSymbol { symbol }

    public init(symbol: MarketSymbol, updatedAt: Date, series: PriceSeries) {
        self.symbol = symbol
        self.updatedAt = updatedAt
        self.series = series
    }

    /// Con más de 24 horas, o con una fecha futura por un cambio de reloj.
    public func isStale(at now: Date) -> Bool {
        !(0..<86_400).contains(now.timeIntervalSince(updatedAt))
    }
}

/// Lo que se ve en Mercado.
public struct MarketContent: Equatable, Sendable {
    public static let maximumSymbols = 20
    public static let dailyLimit = AlphaVantage.dailyLimit

    /// En el orden elegido por el usuario.
    public var quotes: [MarketQuote] = []
    /// Consultas de hoy desde este dispositivo, según el día UTC.
    public internal(set) var usedToday = 0
    public internal(set) var hasKey = false
    /// El archivo estaba dañado: se apartó y la lista empieza vacía.
    public internal(set) var wasDamaged = false

    public init() {}
}

/// Valores que se siguen, sus precios y la clave, aparte de la contabilidad.
///
/// Es el único que toca la carpeta `Market`, que no entra en la exportación ni
/// en las copias. La clave no sale de aquí salvo hacia el proveedor.
public actor MarketStore {
    private struct File: Codable {
        static let currentVersion = 1

        var version = currentVersion
        var quotes: [MarketQuote] = []
        var usageDay = ""
        var usageCount = 0
    }

    private let directory: URL
    private let vault: any KeyVault
    private let transport: any MarketTransport
    private let now: @Sendable () -> Date
    private let timeZone: @Sendable () -> TimeZone
    private let minimumGap: TimeInterval
    private let uptime: @Sendable () -> TimeInterval
    private let sleep: @Sendable (TimeInterval) async throws -> Void

    private var file: File?
    private var wasDamaged = false
    /// Cuándo puede salir la próxima consulta.
    private var nextSlot: TimeInterval = 0
    /// Cambia al borrar: lo que llegue después se descarta.
    private var generation = 0

    /// - Parameters:
    ///   - directory: carpeta de datos de la app.
    ///   - minimumGap: separación entre consultas, la de la 2.9.1.
    public init(
        directory: URL, vault: any KeyVault, transport: (any MarketTransport)? = nil,
        minimumGap: TimeInterval = 12, now: @escaping @Sendable () -> Date = { Date() },
        timeZone: @escaping @Sendable () -> TimeZone = { .current },
        uptime: @escaping @Sendable () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        sleep: @escaping @Sendable (TimeInterval) async throws -> Void = {
            try await Task.sleep(for: .seconds($0))
        }
    ) {
        self.directory = directory.appending(path: "Market", directoryHint: .isDirectory)
        self.vault = vault
        self.transport = transport ?? NetworkTransport()
        self.minimumGap = minimumGap
        self.now = now
        self.timeZone = timeZone
        self.uptime = uptime
        self.sleep = sleep
    }

    // MARK: Lista

    public func content() throws(MarketError) -> MarketContent {
        let file = try loaded()
        var content = MarketContent()
        content.quotes = file.quotes
        content.usedToday = file.usageDay == usageDay ? file.usageCount : 0
        // Aunque no se pueda leer la clave, la lista se sigue viendo.
        content.hasKey = (try? key()) != nil
        content.wasDamaged = wasDamaged
        return content
    }

    /// Añade un valor al final, si el proveedor tiene sus precios.
    public func add(_ symbol: MarketSymbol) async throws(MarketError) {
        let quotes = try loaded().quotes
        guard !quotes.contains(where: { $0.symbol == symbol }) else { return }
        guard quotes.count < MarketContent.maximumSymbols else { throw .tooManySymbols }
        let quote = try await download(symbol)
        try update { file in
            if !file.quotes.contains(where: { $0.symbol == symbol }) { file.quotes.append(quote) }
        }
    }

    /// Descarga otra vez un valor de la lista. Si falla, conserva el anterior.
    public func refresh(_ symbol: MarketSymbol) async throws(MarketError) {
        let quote = try await download(symbol)
        try update { file in
            // Se pudo quitar mientras se esperaba la respuesta.
            guard let index = file.quotes.firstIndex(where: { $0.symbol == symbol }) else { return }
            file.quotes[index] = quote
        }
    }

    public func remove(_ symbol: MarketSymbol) throws(MarketError) {
        try update { $0.quotes.removeAll { $0.symbol == symbol } }
    }

    /// Ordena la lista. Lo que no se nombre queda al final, en su orden.
    public func reorder(_ symbols: [MarketSymbol]) throws(MarketError) {
        try update { file in
            let named = symbols.compactMap { symbol in
                file.quotes.first { $0.symbol == symbol }
            }
            file.quotes = named + file.quotes.filter { !symbols.contains($0.symbol) }
        }
    }

    // MARK: Clave

    public func saveKey(_ text: String) throws(MarketError) {
        let key = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard AlphaVantage.isKey(key) else { throw .malformedKey }
        do {
            try vault.save(key)
        } catch {
            throw .keyStorage
        }
    }

    public func removeKey() throws(MarketError) {
        do {
            try vault.remove()
        } catch {
            throw .keyStorage
        }
    }

    private func key() throws(MarketError) -> String? {
        do {
            return try vault.read()
        } catch {
            throw .keyStorage
        }
    }

    // MARK: Borrado

    /// Borra la clave, la lista y los precios.
    public func eraseAll() throws(MarketError) {
        generation += 1
        try removeKey()
        do {
            try FileManager.default.removeItem(at: directory)
        } catch CocoaError.fileNoSuchFile {
            // No había nada guardado.
        } catch {
            throw .storage
        }
        file = nil
        wasDamaged = false
    }

    // MARK: Descarga

    private func download(_ symbol: MarketSymbol) async throws(MarketError) -> MarketQuote {
        let generation = generation
        guard try key() != nil else { throw .missingKey }
        try await waitForSlot()
        guard generation == self.generation else { throw .cancelled }
        // Se lee después de esperar: el usuario pudo quitarla o cambiarla.
        guard let key = try key() else { throw .missingKey }
        guard let url = AlphaVantage.url(for: symbol, key: key) else { throw .unexpectedResponse }

        let result: Result<Data, MarketError>
        do {
            result = .success(try await transport.data(from: url))
        } catch {
            result = .failure(error)
        }
        guard generation == self.generation else { throw .cancelled }
        // Sin respuesta no se gasta cuota. Si el recuento no se puede guardar,
        // el precio tampoco, y ese fallo sí se comunica.
        if result != .failure(.offline) { try countRequest() }
        let today = CalendarDay.today(at: now(), in: timeZone())
        let series = try AlphaVantage.series(in: result.get(), today: today)
        return MarketQuote(symbol: symbol, updatedAt: now(), series: series)
    }

    /// Reserva turno antes de esperar, para que dos consultas no salgan juntas.
    private func waitForSlot() async throws(MarketError) {
        let current = uptime()
        let slot = max(current, nextSlot)
        nextSlot = slot + minimumGap
        guard slot > current else { return }
        do {
            try await sleep(slot - current)
        } catch {
            throw .cancelled
        }
    }

    /// La cuota se cuenta por día UTC, como en la 2.9.1.
    private var usageDay: String { CalendarDay.today(at: now(), in: .gmt).iso }

    private func countRequest() throws(MarketError) {
        let day = usageDay
        try update { file in
            file.usageCount = file.usageDay == day ? file.usageCount + 1 : 1
            file.usageDay = day
        }
    }

    // MARK: Archivo

    private var fileURL: URL { directory.appending(path: "market.json") }

    private func loaded() throws(MarketError) -> File {
        if let file { return file }
        let data: Data
        do {
            data = try Data(contentsOf: fileURL)
        } catch CocoaError.fileReadNoSuchFile {
            let empty = File()
            file = empty
            return empty
        } catch {
            // Por ejemplo, antes del primer desbloqueo: no está dañado.
            throw .storage
        }
        struct Header: Decodable { let version: Int }
        if let header = try? JSONDecoder().decode(Header.self, from: data),
            header.version > File.currentVersion
        {
            throw .storage
        }
        if let file = try? JSONDecoder().decode(File.self, from: data) {
            self.file = file
            return file
        }
        let damaged = directory.appending(path: "market-damaged.json")
        guard rename(fileURL.path, damaged.path) == 0 else { throw .storage }
        wasDamaged = true
        let empty = File()
        file = empty
        return empty
    }

    /// Cambia el archivo. Si no se puede guardar, todo queda como estaba.
    private func update(_ body: (inout File) -> Void) throws(MarketError) {
        var updated = try loaded()
        body(&updated)
        do {
            let encoder = JSONEncoder()
            encoder.outputFormatting = .sortedKeys
            let data = try encoder.encode(updated)
            try FileManager.default.createDirectory(
                at: directory, withIntermediateDirectories: true,
                attributes: [.posixPermissions: 0o700])
            #if os(iOS)
                let options: Data.WritingOptions = [
                    .atomic, .completeFileProtectionUntilFirstUserAuthentication,
                ]
            #else
                let options: Data.WritingOptions = .atomic
            #endif
            try data.write(to: fileURL, options: options)
        } catch {
            throw .storage
        }
        file = updated
    }
}
