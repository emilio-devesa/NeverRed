import Foundation
import NeverRedCore
import Testing

@testable import NeverRedMarket

@Suite("Respuestas de Alpha Vantage")
struct AlphaVantageTests {
    private static let fixture = MarketFixture.shared

    private func read(_ body: String) throws -> PriceSeries {
        let today = try #require(CalendarDay(iso: Self.fixture.today))
        return try AlphaVantage.series(in: Data(body.utf8), today: today)
    }

    // MARK: Paridad con la 2.9.1

    @Test(arguments: fixture.responses)
    func parity(_ item: MarketFixture.Response) throws {
        let expected: MarketError? =
            switch item.error {
            case "unknown": .unknownSymbol
            case "burst": .tooFast
            case "daily": .dailyLimit
            case nil: nil
            default: .offline
            }
        if let expected {
            #expect(throws: expected) { try read(item.body) }
            return
        }
        let series = try read(item.body)
        #expect(series.points.map(\.day.iso) == item.days)
        #expect(series.points.map(\.close) == item.closes)
        #expect(series.minimum == item.minimum)
        #expect(series.maximum == item.maximum)
        #expect(series.change == item.change)
        #expect(series.trend.rawValue == item.trend)
    }

    @Test func symbolsAndKeys() {
        for item in Self.fixture.symbols {
            #expect(MarketSymbol(item.text)?.value == item.symbol, "\(item.text)")
        }
        for item in Self.fixture.keys {
            #expect(AlphaVantage.isKey(item.text) == item.valid, "\(item.text)")
        }
    }

    // MARK: Diferencias intencionadas

    /// La 2.9.1 dice que el valor no existe cuando se rechaza la clave.
    @Test func rejectedKeyIsNotAnUnknownSymbol() {
        #expect(throws: MarketError.rejectedKey) {
            try read(#"{"Error Message": "the parameter apikey is invalid or missing."}"#)
        }
    }

    /// La 2.9.1 lo presenta como cuota agotada y aconseja probar mañana.
    @Test func premiumEndpointIsNotTheDailyLimit() {
        #expect(throws: MarketError.unexpectedResponse) {
            try read(#"{"Information": "This is a premium endpoint."}"#)
        }
    }

    /// La 2.9.1 acepta precios negativos y de cero, que no son precios.
    @Test func impossiblePricesAreDiscarded() throws {
        for price in ["-5", "0", "inf", "nan", "1e999", ""] {
            #expect(throws: MarketError.unknownSymbol) { try read(prices("10", price)) }
        }
    }

    @Test func anImpossiblePriceDoesNotLoseTheOthers() throws {
        let body = """
            {"Time Series (Daily)": {"2026-12-11": {"4. close": "2"}, \
            "2026-12-14": {"4. close": "0"}, "2026-12-15": {"4. close": "3"}}}
            """
        #expect(try read(body).points.map(\.close) == [2, 3])
    }

    @Test(arguments: ["", "no es JSON", "[]", "null", #"{"Time Series (Daily)": 5}"#])
    func unreadableResponses(_ body: String) {
        #expect(throws: MarketError.unexpectedResponse) { try read(body) }
    }

    @Test func impossibleDaysAreDiscarded() throws {
        let body = """
            {"Time Series (Daily)": {"2026-02-30": {"4. close": "1"}, "ayer": {"4. close": "1"}, \
            "2026-12-14": {"4. close": "2"}, "2026-12-15": {"4. close": "3"}}}
            """
        #expect(try read(body).points.map(\.close) == [2, 3])
    }

    // MARK: Consulta

    @Test func requestUsesHTTPSAndEscapesTheSymbol() throws {
        let url = try #require(
            AlphaVantage.url(for: symbol("LON:TSCO"), key: "CLAVEDEPRUEBA"))
        let components = try #require(URLComponents(url: url, resolvingAgainstBaseURL: false))
        #expect(components.scheme == "https")
        #expect(components.host == "www.alphavantage.co")
        #expect(
            components.queryItems?.map { "\($0.name)=\($0.value ?? "")" } == [
                "function=TIME_SERIES_DAILY", "symbol=LON:TSCO", "outputsize=compact",
                "apikey=CLAVEDEPRUEBA",
            ])
    }

    @Test func seriesNeedsTwoOrderedPositivePrices() throws {
        func point(_ iso: String, _ close: Double) throws -> PriceSeries.Point {
            .init(day: try #require(CalendarDay(iso: iso)), close: close)
        }
        let first = try point("2026-12-14", 1)
        let last = try point("2026-12-15", 2)
        #expect(PriceSeries([first, last]) != nil)
        #expect(PriceSeries([first]) == nil)
        #expect(PriceSeries([last, first]) == nil)
        #expect(PriceSeries([first, first]) == nil)
        #expect(PriceSeries([first, try point("2026-12-15", 0)]) == nil)
    }
}
