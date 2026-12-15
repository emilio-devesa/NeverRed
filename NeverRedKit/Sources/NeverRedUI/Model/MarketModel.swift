import Foundation
import NeverRedCore
import NeverRedMarket
import Observation

/// Estado de Mercado. Nunca tiene la clave: solo sabe si hay una.
@MainActor
@Observable
final class MarketModel {
    /// `nil` hasta que se lee por primera vez.
    private(set) var content: MarketContent?
    /// Problema que afecta a toda la lista.
    private(set) var problem: MarketError?
    private(set) var keyProblem: MarketError?
    private(set) var addProblem: MarketError?
    /// Valores que no se pudieron actualizar.
    private(set) var failures: [MarketSymbol: MarketError] = [:]
    private(set) var updating: Set<MarketSymbol> = []
    private(set) var isAdding = false
    /// Se están renovando los precios antiguos, de uno en uno.
    private(set) var isRefreshing = false

    private let store: MarketStore?
    private let now: @Sendable () -> Date
    @ObservationIgnored private var queue: Task<Void, Never>?

    init(store: MarketStore?, now: @escaping @Sendable () -> Date) {
        self.store = store
        self.now = now
    }

    func quote(_ symbol: MarketSymbol) -> MarketQuote? {
        content?.quotes.first { $0.symbol == symbol }
    }

    func isStale(_ quote: MarketQuote) -> Bool { quote.isStale(at: now()) }

    // MARK: Lectura y renovación

    /// Al entrar en Mercado: lee lo guardado y renueva lo que tenga más de un
    /// día, si hay clave.
    func open() async {
        await reload()
        refreshStale()
    }

    private func reload() async {
        do throws(MarketError) {
            guard let store else { throw .storage }
            content = try await store.content()
        } catch {
            problem = error
        }
    }

    private func refreshStale() {
        guard queue == nil, let content, content.hasKey, canRefreshAlone else { return }
        // Los que ya fallaron se dejan para cuando lo pida el usuario.
        let pending = content.quotes.filter { isStale($0) && failures[$0.symbol] == nil }
            .map(\.symbol)
        guard !pending.isEmpty else { return }
        isRefreshing = true
        queue = Task {
            for symbol in pending where quote(symbol) != nil {
                guard !Task.isCancelled else { break }
                await refresh(symbol)
                if problem != nil { break }
            }
            isRefreshing = false
            queue = nil
        }
    }

    /// Con la clave rechazada o la cuota agotada, insistir solo gasta consultas.
    private var canRefreshAlone: Bool {
        switch problem {
        case .rejectedKey: false
        // Al cambiar el día UTC el recuento vuelve a cero.
        case .dailyLimit: content?.usedToday == 0
        default: true
        }
    }

    private func stopRefreshing() async {
        queue?.cancel()
        await queue?.value
    }

    func refresh(_ symbol: MarketSymbol) async {
        guard let store, updating.insert(symbol).inserted else { return }
        problem = nil
        failures[symbol] = nil
        do throws(MarketError) {
            try await store.refresh(symbol)
        } catch {
            if error.stopsEverything {
                report(error)
            } else {
                failures[symbol] = error
            }
        }
        await reload()
        updating.remove(symbol)
    }

    /// Lo interrumpido a propósito no es un problema.
    private func report(_ error: MarketError) {
        if error != .cancelled { problem = error }
    }

    // MARK: Lista

    /// Devuelve si el valor está en la lista al terminar.
    func add(_ text: String) async -> Bool {
        guard let store, !isAdding else { return false }
        isAdding = true
        defer { isAdding = false }
        addProblem = nil
        do throws(MarketError) {
            guard let symbol = MarketSymbol(text) else { throw .malformedSymbol }
            try await store.add(symbol)
        } catch {
            if error != .cancelled { addProblem = error }
            await reload()
            return false
        }
        await reload()
        return true
    }

    func remove(_ symbol: MarketSymbol) async {
        await change { store throws(MarketError) in try await store.remove(symbol) }
        failures[symbol] = nil
    }

    func canMove(_ symbol: MarketSymbol, by step: Int) -> Bool {
        guard let quotes = content?.quotes,
            let index = quotes.firstIndex(where: { $0.symbol == symbol })
        else { return false }
        return quotes.indices.contains(index + step)
    }

    /// Sube o baja un puesto.
    func move(_ symbol: MarketSymbol, by step: Int) async {
        guard canMove(symbol, by: step),
            let index = content?.quotes.firstIndex(where: { $0.symbol == symbol })
        else { return }
        content?.quotes.swapAt(index, index + step)
        await saveOrder()
    }

    /// Al arrastrar. La lista cambia al momento; si no se guarda, vuelve atrás.
    func move(from offsets: IndexSet, to destination: Int) {
        content?.quotes.move(fromOffsets: offsets, toOffset: destination)
        Task { await saveOrder() }
    }

    private func saveOrder() async {
        let symbols = content?.quotes.map(\.symbol) ?? []
        await change { store throws(MarketError) in try await store.reorder(symbols) }
    }

    private func change(
        _ body: (MarketStore) async throws(MarketError) -> Void
    ) async {
        guard let store else { return }
        do throws(MarketError) {
            try await body(store)
        } catch {
            report(error)
        }
        await reload()
    }

    // MARK: Clave

    /// Devuelve si se ha guardado.
    func saveKey(_ text: String) async -> Bool {
        guard let store else { return false }
        keyProblem = nil
        do throws(MarketError) {
            try await store.saveKey(text)
        } catch {
            keyProblem = error
            return false
        }
        problem = nil
        addProblem = nil
        failures = [:]
        await open()
        return true
    }

    func removeKey() async {
        await stopRefreshing()
        problem = nil
        addProblem = nil
        await change { store throws(MarketError) in try await store.removeKey() }
    }

    // MARK: Borrado

    func eraseAll() async throws(MarketError) {
        await stopRefreshing()
        try await store?.eraseAll()
        content = nil
        problem = nil
        keyProblem = nil
        addProblem = nil
        failures = [:]
    }
}

extension PriceSeries {
    /// Posiciones de la primera sesión de cada mes, para el eje.
    var monthStarts: [Int] {
        points.indices.dropFirst().filter { points[$0].day.month != points[$0 - 1].day.month }
    }
}
