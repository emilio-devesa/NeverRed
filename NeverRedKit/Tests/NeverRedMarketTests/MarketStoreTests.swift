import Foundation
import NeverRedStore
import Testing

@testable import NeverRedMarket

@Suite("Datos de mercado")
struct MarketStoreTests {
    private let directory: TemporaryDirectory
    private let time: TestTime
    private let transport = FakeTransport()
    private let store: MarketStore

    init() throws {
        directory = try TemporaryDirectory()
        time = try TestTime()
        store = Self.makeStore(directory, time, transport)
    }

    private static func makeStore(
        _ directory: TemporaryDirectory, _ time: TestTime, _ transport: FakeTransport
    ) -> MarketStore {
        MarketStore(
            directory: directory.url,
            vault: FileVault(directory: directory.url, key: .alphaVantage),
            transport: transport, now: { time.now }, timeZone: { .gmt },
            uptime: { time.uptime }, sleep: { time.wait($0) })
    }

    /// Otra instancia con los mismos archivos, como al volver a abrir la app.
    private func reopened() -> MarketStore { Self.makeStore(directory, time, transport) }

    private func prepare(_ symbols: String...) async throws {
        try await store.saveKey("CLAVEDEPRUEBA")
        for name in symbols {
            transport.answer(name, prices("10", "11"))
            try await store.add(symbol(name))
        }
    }

    private func symbols(_ store: MarketStore) async throws -> [String] {
        try await store.content().quotes.map(\.symbol.value)
    }

    // MARK: Lista

    @Test func quotesSurviveReopening() async throws {
        try await prepare("AAPL", "AIR.MC")
        let content = try await reopened().content()
        #expect(content.quotes.map(\.symbol.value) == ["AAPL", "AIR.MC"])
        #expect(content.quotes[0].series.last.close == 11)
        #expect(content.quotes[1].updatedAt == time.now)
        #expect(content.hasKey && !content.wasDamaged)
        #expect(content.usedToday == 2)
    }

    @Test func unknownSymbolsAreNotAdded() async throws {
        try await prepare()
        transport.answer("NADA", #"{"Error Message": "Invalid API call."}"#)
        await #expect(throws: MarketError.unknownSymbol) { try await store.add(symbol("NADA")) }
        #expect(try await symbols(store).isEmpty)
        // La consulta salió y el proveedor la cuenta.
        #expect(try await store.content().usedToday == 1)
    }

    @Test func addingTwiceAsksOnce() async throws {
        try await prepare("AAPL")
        try await store.add(symbol("aapl"))
        #expect(transport.urls.count == 1)
        #expect(try await symbols(store) == ["AAPL"])
    }

    @Test func listHasALimit() async throws {
        try await prepare()
        for number in 1...MarketContent.maximumSymbols {
            transport.answer("V\(number)", prices("1", "2"))
            try await store.add(symbol("V\(number)"))
        }
        await #expect(throws: MarketError.tooManySymbols) { try await store.add(symbol("MAS")) }
        #expect(transport.urls.count == MarketContent.maximumSymbols)
    }

    @Test func removingAndReordering() async throws {
        try await prepare("A", "B", "C")
        try await store.reorder([symbol("C"), symbol("A")])
        #expect(try await symbols(reopened()) == ["C", "A", "B"])
        try await store.remove(symbol("A"))
        #expect(try await symbols(reopened()) == ["C", "B"])
    }

    // MARK: Actualizar

    @Test func refreshReplacesOnlyThatQuote() async throws {
        try await prepare("A", "B")
        time.advance(100_000)
        transport.answer("A", prices("10", "20"))
        try await store.refresh(symbol("A"))
        let quotes = try await store.content().quotes
        #expect(quotes.map(\.series.last.close) == [20, 11])
        #expect(quotes.map { $0.isStale(at: time.now) } == [false, true])
    }

    @Test(arguments: [MarketError.offline, .unexpectedResponse])
    func failedRefreshKeepsTheOldPrice(_ error: MarketError) async throws {
        try await prepare("A")
        let before = try await store.content().quotes
        transport.fail("A", error)
        await #expect(throws: error) { try await store.refresh(symbol("A")) }
        #expect(try await store.content().quotes == before)
    }

    @Test func quotesExpireAfterADay() async throws {
        try await prepare("A")
        let quote = try #require(try await store.content().quotes.first)
        #expect(!quote.isStale(at: time.now))
        #expect(!quote.isStale(at: time.now + 86_399))
        #expect(quote.isStale(at: time.now + 86_400))
        // Reloj atrasado después de descargar.
        #expect(quote.isStale(at: time.now - 1))
    }

    @Test func removedWhileRefreshing() async throws {
        try await prepare("A")
        let (store, target) = (store, try symbol("A"))
        transport.beforeAnswering { try? await store.remove(target) }
        try await store.refresh(target)
        #expect(try await symbols(store).isEmpty)
    }

    // MARK: Ritmo y cuota

    @Test func requestsAreSpaced() async throws {
        try await prepare("A", "B")
        #expect(time.waits == [12])
        time.advance(5)
        try await store.refresh(symbol("A"))
        #expect(time.waits == [12, 7])
        time.advance(60)
        try await store.refresh(symbol("A"))
        #expect(time.waits == [12, 7])
    }

    /// Cambiar la hora del dispositivo no bloquea ni adelanta las consultas.
    @Test func spacingIgnoresTheClock() async throws {
        try await prepare("A")
        try time.setClock("2026-12-01T12:00:00Z")
        try await store.refresh(symbol("A"))
        #expect(time.waits == [12])
    }

    @Test func quotaCountsAnswersAndRestartsEachUTCDay() async throws {
        try await prepare("A")
        transport.fail("A", .offline)
        await #expect(throws: MarketError.offline) { try await store.refresh(symbol("A")) }
        #expect(try await store.content().usedToday == 1)
        try time.setClock("2026-12-16T00:00:01Z")
        #expect(try await store.content().usedToday == 0)
        transport.answer("A", prices("1", "2"))
        try await store.refresh(symbol("A"))
        #expect(try await reopened().content().usedToday == 1)
    }

    /// El día de la cuota es UTC aunque el dispositivo esté en otra zona.
    @Test func quotaIgnoresTheTimeZone() async throws {
        let time = time
        let tokyo = try #require(TimeZone(identifier: "Asia/Tokyo"))
        let store = MarketStore(
            directory: directory.url,
            vault: FileVault(directory: directory.url, key: .alphaVantage),
            transport: transport, now: { time.now }, timeZone: { tokyo }, sleep: { time.wait($0) })
        try await store.saveKey("CLAVEDEPRUEBA")
        transport.answer("A", prices("1", "2"))
        try await store.add(symbol("A"))
        // En Tokio ya es día 16; en UTC, todavía 15.
        try time.setClock("2026-12-15T16:00:00Z")
        #expect(try await store.content().usedToday == 1)
    }

    // MARK: Clave

    @Test func keyIsRequiredAndChecked() async throws {
        await #expect(throws: MarketError.missingKey) { try await store.add(symbol("A")) }
        await #expect(throws: MarketError.malformedKey) { try await store.saveKey("corta") }
        #expect(try await store.content().hasKey == false)
        #expect(transport.urls.isEmpty)
        try await store.saveKey("  CLAVEDEPRUEBA\n")
        transport.answer("A", prices("1", "2"))
        try await store.add(symbol("A"))
        #expect(transport.urls.first?.query()?.hasSuffix("apikey=CLAVEDEPRUEBA") == true)
    }

    @Test func removingTheKeyKeepsTheList() async throws {
        try await prepare("A")
        try await store.removeKey()
        let content = try await reopened().content()
        #expect(!content.hasKey)
        #expect(content.quotes.count == 1)
        #expect(!FileManager.default.fileExists(atPath: directory.key.path))
    }

    /// Quitarla mientras una consulta espera turno impide que salga con ella.
    @Test func removingTheKeyStopsWaitingRequests() async throws {
        try await prepare("A")
        let (time, vault) = (time, FileVault(directory: directory.url, key: .alphaVantage))
        let store = MarketStore(
            directory: directory.url, vault: vault, transport: transport, now: { time.now },
            timeZone: { .gmt }, uptime: { time.uptime },
            sleep: {
                time.wait($0)
                try vault.remove()
            })
        try await store.refresh(symbol("A"))
        let sent = transport.urls.count
        await #expect(throws: MarketError.missingKey) { try await store.refresh(symbol("A")) }
        #expect(transport.urls.count == sent)
    }

    /// Solo la lee el usuario, y no va a las copias de Time Machine.
    @Test func keyFileIsPrivate() async throws {
        try await prepare("A")
        func permissions(_ url: URL) throws -> Int? {
            try FileManager.default.attributesOfItem(atPath: url.path)[.posixPermissions] as? Int
        }
        #expect(try permissions(directory.key) == 0o600)
        #expect(try permissions(directory.market) == 0o700)
        let values = try directory.key.resourceValues(forKeys: [.isExcludedFromBackupKey])
        #expect(values.isExcludedFromBackup == true)
        // Cambiarla conserva los permisos y no deja restos.
        try await store.saveKey("OTRACLAVE1")
        #expect(try permissions(directory.key) == 0o600)
        #expect(try FileVault(directory: directory.url, key: .alphaVantage).read() == "OTRACLAVE1")
        #expect(
            try FileManager.default.contentsOfDirectory(atPath: directory.market.path).sorted()
                == ["alpha-vantage-key", "market.json"])
    }

    @Test func keyIsNotWithThePrices() async throws {
        try await prepare("A")
        #expect(
            !String(decoding: try Data(contentsOf: directory.file), as: UTF8.self)
                .contains("CLAVEDEPRUEBA"))
    }

    // MARK: Borrado

    @Test func eraseRemovesEverything() async throws {
        try await prepare("A")
        try await store.eraseAll()
        #expect(!FileManager.default.fileExists(atPath: directory.market.path))
        #expect(try await store.content() == MarketContent())
        try await store.eraseAll()
    }

    /// Una respuesta que llega tarde no puede devolver lo borrado.
    @Test func eraseDuringARequest() async throws {
        try await prepare("A")
        let store = store
        transport.beforeAnswering { try? await store.eraseAll() }
        await #expect(throws: MarketError.cancelled) { try await store.refresh(symbol("A")) }
        #expect(!FileManager.default.fileExists(atPath: directory.market.path))
    }

    // MARK: Archivos

    @Test func damagedFileIsKeptApart() async throws {
        try await prepare("A")
        try Data("{\"version\":1,".utf8).write(to: directory.file)
        let store = reopened()
        let content = try await store.content()
        #expect(content.wasDamaged && content.quotes.isEmpty)
        let apart = directory.market.appending(path: "market-damaged.json")
        #expect(try Data(contentsOf: apart) == Data("{\"version\":1,".utf8))
    }

    /// Ni un archivo de otra versión ni uno que no se puede leer están dañados.
    @Test func newerOrUnreadableFilesAreNotReplaced() async throws {
        try await prepare("A")
        let newer = Data(#"{"version":2}"#.utf8)
        try newer.write(to: directory.file)
        await #expect(throws: MarketError.storage) { try await reopened().content() }
        await #expect(throws: MarketError.storage) { try await reopened().reorder([]) }
        #expect(try Data(contentsOf: directory.file) == newer)

        try FileManager.default.setAttributes(
            [.posixPermissions: 0], ofItemAtPath: directory.file.path)
        await #expect(throws: MarketError.storage) { try await reopened().content() }
    }

    @Test func unsavedChangesAreNotShown() async throws {
        try await prepare("A", "B")
        try FileManager.default.setAttributes(
            [.posixPermissions: 0o500], ofItemAtPath: directory.market.path)
        await #expect(throws: MarketError.storage) { try await store.remove(symbol("A")) }
        #expect(try await symbols(store) == ["A", "B"])
    }
}
