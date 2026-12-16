import Foundation
import NeverRedCore
import NeverRedMarket
import NeverRedStore
import Synchronization
import Testing

@testable import NeverRedUI

@MainActor
@Suite("Mercado en pantalla")
struct MarketModelTests {
    private let directory = TemporaryDirectory()
    private let clock: TestClock
    private let transport = StubTransport()

    init() throws { clock = try TestClock() }

    private func store(vault: (any KeyVault)? = nil) -> MarketStore {
        let clock = clock
        return MarketStore(
            directory: directory.url,
            vault: vault ?? FileVault(directory: directory.url, key: .alphaVantage),
            transport: transport, minimumGap: 0, now: { clock.now }, timeZone: { .gmt })
    }

    private func market() -> MarketModel {
        let clock = clock
        return MarketModel(store: store(), now: { clock.now })
    }

    /// Modelo con clave y los valores indicados, recién descargados.
    private func ready(_ symbols: String...) async -> MarketModel {
        let market = market()
        await market.open()
        #expect(await market.saveKey("CLAVEDEPRUEBA"))
        for symbol in symbols { #expect(await market.add(symbol)) }
        transport.forget()
        return market
    }

    private func finished(_ market: MarketModel) async throws {
        for _ in 0..<500 where market.isRefreshing { try await Task.sleep(for: .milliseconds(5)) }
        #expect(!market.isRefreshing)
    }

    private func names(_ market: MarketModel) -> [String]? {
        market.content?.quotes.map(\.symbol.value)
    }

    // MARK: Renovación al entrar

    @Test func freshPricesAreNotAskedAgain() async throws {
        _ = await ready("A", "B")
        try clock.set("2026-12-16T11:59:00Z")
        let market = market()
        await market.open()
        try await finished(market)
        #expect(names(market) == ["A", "B"])
        #expect(transport.asked.isEmpty)
    }

    /// La 2.9.1 solo renueva el primero de los que han caducado.
    @Test func everyOldPriceIsRenewed() async throws {
        _ = await ready("A", "B", "C")
        try clock.set("2026-12-17T12:00:00Z")
        let market = market()
        await market.open()
        #expect(market.isRefreshing)
        // Entrar otra vez no repite las consultas.
        await market.open()
        try await finished(market)
        #expect(transport.asked == ["A", "B", "C"])
        #expect(market.content?.quotes.contains { market.isStale($0) } == false)
    }

    @Test(arguments: [MarketError.offline, .dailyLimit, .rejectedKey, .tooFast])
    func generalProblemsStopTheQueue(_ error: MarketError) async throws {
        let market = await ready("A", "B")
        try clock.set("2026-12-17T12:00:00Z")
        transport.fail("A", error)
        await market.open()
        try await finished(market)
        #expect(transport.asked == ["A"])
        #expect(market.problem == error)
        // Los precios anteriores siguen a la vista, marcados como antiguos.
        #expect(market.content?.quotes.allSatisfy { market.isStale($0) } == true)
    }

    @Test func oneBadSymbolDoesNotStopTheOthers() async throws {
        let market = await ready("A", "B")
        try clock.set("2026-12-17T12:00:00Z")
        transport.fail("A", .unknownSymbol)
        await market.open()
        try await finished(market)
        #expect(transport.asked == ["A", "B"])
        #expect(market.problem == nil)
        let a = try #require(MarketSymbol("A"))
        #expect(market.failures == [a: .unknownSymbol])
        // No se insiste solo, pero sí cuando se pide.
        await market.open()
        try await finished(market)
        #expect(transport.asked == ["A", "B"])
        transport.fail("A", nil)
        await market.refresh(a)
        #expect(market.failures.isEmpty)
    }

    /// Entrar y salir con la cuota agotada no debe gastar más consultas.
    @Test func exhaustedQuotaWaitsForTheNextDay() async throws {
        let market = await ready("A")
        try clock.set("2026-12-17T12:00:00Z")
        transport.fail("A", .dailyLimit)
        await market.open()
        try await finished(market)
        await market.open()
        try await finished(market)
        #expect(transport.asked == ["A"])
        try clock.set("2026-12-18T00:00:01Z")
        transport.fail("A", nil)
        await market.open()
        try await finished(market)
        #expect(transport.asked == ["A", "A"])
        #expect(market.problem == nil)
    }

    @Test func offlineIsRetriedOnTheNextVisit() async throws {
        let market = await ready("A")
        try clock.set("2026-12-17T12:00:00Z")
        transport.fail("A", .offline)
        await market.open()
        try await finished(market)
        transport.fail("A", nil)
        await market.open()
        try await finished(market)
        #expect(transport.asked == ["A", "A"])
        #expect(market.problem == nil)
    }

    // MARK: Añadir y ordenar

    @Test func addingReportsTheProblem() async throws {
        let market = await ready()
        #expect(await market.add("á") == false)
        #expect(market.addProblem == .malformedSymbol)
        transport.fail("X", .unknownSymbol)
        #expect(await market.add("x") == false)
        #expect(market.addProblem == .unknownSymbol)
        #expect(await market.add("y"))
        #expect(market.addProblem == nil)
        #expect(names(market) == ["Y"])
    }

    @Test func movingIsSaved() async throws {
        let market = await ready("A", "B", "C")
        let c = try #require(MarketSymbol("C"))
        #expect(!market.canMove(c, by: 1))
        await market.move(c, by: -1)
        #expect(names(market) == ["A", "C", "B"])
        #expect(try await store().content().quotes.map(\.symbol.value) == ["A", "C", "B"])
        market.move(from: [0], to: 3)
        #expect(names(market) == ["C", "B", "A"])
        for _ in 0..<200 {
            let saved = try await store().content().quotes.map(\.symbol.value)
            if saved == ["C", "B", "A"] { return }
            try await Task.sleep(for: .milliseconds(5))
        }
        Issue.record("El orden no se ha guardado")
    }

    // MARK: Clave

    @Test func keyProblems() async throws {
        let market = market()
        await market.open()
        #expect(await market.saveKey("corta") == false)
        #expect(market.keyProblem == .malformedKey)
        #expect(await market.saveKey("CLAVEDEPRUEBA"))
        #expect(market.keyProblem == nil)
        #expect(market.content?.hasKey == true)
        await market.removeKey()
        #expect(market.content?.hasKey == false)
    }

    @Test func newKeyRetriesOldPrices() async throws {
        let market = await ready("A")
        try clock.set("2026-12-17T12:00:00Z")
        transport.fail("A", .rejectedKey)
        await market.open()
        try await finished(market)
        await market.open()
        try await finished(market)
        #expect(transport.asked == ["A"])
        transport.fail("A", nil)
        #expect(await market.saveKey("OTRACLAVE1"))
        try await finished(market)
        #expect(transport.asked == ["A", "A"])
        #expect(market.problem == nil)
    }

    // MARK: Borrar todo

    private func appModel(_ market: MarketStore) -> AppModel {
        let clock = clock
        return AppModel(
            store: LedgerStore(directory: directory.url), market: market, lock: makeLock(),
            now: { clock.now },
            timeZone: { .gmt })
    }

    @Test func eraseAllIncludesTheMarket() async throws {
        let model = appModel(store())
        await model.start()
        try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
        await model.market.open()
        #expect(await model.market.saveKey("CLAVEDEPRUEBA"))
        #expect(await model.market.add("A"))
        let folder = directory.url.appending(path: "Market").path
        #expect(FileManager.default.fileExists(atPath: folder))
        try await model.eraseAll()
        #expect(model.phase == .welcome)
        #expect(model.market.content == nil)
        #expect(!FileManager.default.fileExists(atPath: folder))
    }

    /// Si la clave sigue guardada, no se puede decir que se ha borrado todo.
    @Test func failedKeyRemovalStopsTheErase() async throws {
        let vault = StubVault()
        let model = appModel(store(vault: vault))
        await model.start()
        try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
        vault.isStuck.withLock { $0 = true }
        await #expect(throws: AppModel.ChangeError.self) { try await model.eraseAll() }
        #expect(model.phase == .ready)
        #expect(!model.ledger.entries.isEmpty)
    }

    /// El llavero del iPhone conserva la clave después de borrar la app.
    @Test func firstLaunchForgetsAnOldKey() async throws {
        let vault = StubVault()
        try vault.save("CLAVEDEPRUEBA")
        let model = appModel(store(vault: vault))
        await model.start()
        #expect(model.phase == .welcome)
        #expect(try vault.read() == nil)
    }

    @Test func laterLaunchesKeepTheKey() async throws {
        let vault = StubVault()
        do {
            let model = appModel(store(vault: vault))
            await model.start()
            try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
            try vault.save("CLAVEDEPRUEBA")
        }
        let model = appModel(store(vault: vault))
        await model.start()
        #expect(model.phase == .ready)
        #expect(try vault.read() == "CLAVEDEPRUEBA")
    }

    // MARK: Textos

    @Test func pricesHaveNoCurrency() {
        let locale = Locale(identifier: "es_ES")
        #expect(180.1234.priceText(locale: locale) == "180,1234")
        #expect(8.5.priceText(locale: locale) == "8,50")
        #expect(0.05.priceText(locale: locale) == "0,05")
        #expect(8.53.changeText(locale: locale).hasPrefix("+8,53"))
        #expect((-18.23).changeText(locale: locale).hasPrefix("-18,23"))
        #expect(0.0.changeText(locale: locale).hasPrefix("0,00"))
    }
}

private final class StubTransport: MarketTransport {
    private let state = Mutex((failures: [String: MarketError](), asked: [String]()))

    var asked: [String] { state.withLock { $0.asked } }
    func forget() { state.withLock { $0.asked = [] } }
    func fail(_ symbol: String, _ error: MarketError?) {
        state.withLock { $0.failures[symbol] = error }
    }

    func data(from url: URL) async throws(MarketError) -> Data {
        let symbol =
            URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?
            .first { $0.name == "symbol" }?.value ?? ""
        let failure = state.withLock {
            $0.asked.append(symbol)
            return $0.failures[symbol]
        }
        if let failure { throw failure }
        return Data(
            """
            {"Time Series (Daily)": {"2026-12-14": {"4. close": "10"}, \
            "2026-12-15": {"4. close": "11"}}}
            """.utf8)
    }
}

private final class StubVault: KeyVault {
    private let key = Mutex<String?>(nil)
    let isStuck = Mutex(false)

    func read() throws -> String? { key.withLock { $0 } }
    func save(_ key: String) throws { self.key.withLock { $0 = key } }
    func remove() throws {
        if isStuck.withLock({ $0 }) { throw CocoaError(.fileWriteUnknown) }
        key.withLock { $0 = nil }
    }
}
