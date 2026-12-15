import Foundation
import NeverRedCore

/// Consultas a Alpha Vantage y lectura de sus respuestas.
enum AlphaVantage {
    /// Consultas diarias de la clave gratuita.
    static let dailyLimit = 25
    /// Días naturales que se conservan. La cuota gratuita da unas 100 sesiones.
    static let dayCount = 180

    static func isKey(_ text: String) -> Bool {
        (8...32).contains(text.utf8.count)
            && text.utf8.allSatisfy {
                switch $0 {
                case UInt8(ascii: "A")...UInt8(ascii: "Z"), UInt8(ascii: "a")...UInt8(ascii: "z"),
                    UInt8(ascii: "0")...UInt8(ascii: "9"):
                    true
                default: false
                }
            }
    }

    /// La dirección lleva la clave: no se debe registrar ni enseñar.
    static func url(for symbol: MarketSymbol, key: String) -> URL? {
        var components = URLComponents()
        components.scheme = "https"
        components.host = "www.alphavantage.co"
        components.path = "/query"
        components.queryItems = [
            URLQueryItem(name: "function", value: "TIME_SERIES_DAILY"),
            URLQueryItem(name: "symbol", value: symbol.value),
            URLQueryItem(name: "outputsize", value: "compact"),
            URLQueryItem(name: "apikey", value: key),
        ]
        return components.url
    }

    /// Lee la respuesta. Los textos del proveedor solo sirven para clasificar el
    /// problema: pueden llevar la clave y no se enseñan.
    static func series(in data: Data, today: CalendarDay) throws(MarketError) -> PriceSeries {
        guard let response = try? JSONDecoder().decode(Response.self, from: data) else {
            throw .unexpectedResponse
        }
        if let error = response.error {
            throw error.lowercased().contains("apikey") ? .rejectedKey : .unknownSymbol
        }
        if let notice = (response.information ?? response.note)?.lowercased() {
            // El aviso por ir deprisa también menciona el límite diario.
            if ["minute", "second", "sparingly"].contains(where: notice.contains) {
                throw .tooFast
            }
            if ["premium endpoint", "premium feature"].contains(where: notice.contains) {
                throw .unexpectedResponse
            }
            throw .dailyLimit
        }

        let points = (response.series ?? [:]).compactMap { date, bar -> PriceSeries.Point? in
            guard let day = CalendarDay(iso: date), let close = bar.value?.close,
                let price = Double(close), price.isFinite, price > 0
            else { return nil }
            return PriceSeries.Point(day: day, close: price)
        }.sorted { $0.day < $1.day }
        let recent = points.filter { $0.day >= today.earlier(by: dayCount) }
        guard let series = PriceSeries(recent.count < 2 ? points.suffix(100) : recent) else {
            throw .unknownSymbol
        }
        return series
    }

    private struct Response: Decodable {
        struct Bar: Decodable {
            let close: String

            private enum CodingKeys: String, CodingKey {
                case close = "4. close"
            }
        }

        let error: String?
        let information: String?
        let note: String?
        let series: [String: Lenient<Bar>]?

        private enum CodingKeys: String, CodingKey {
            case error = "Error Message"
            case information = "Information"
            case note = "Note"
            case series = "Time Series (Daily)"
        }
    }

    /// Un día mal formado se descarta sin perder los demás.
    private struct Lenient<Value: Decodable>: Decodable {
        let value: Value?

        init(from decoder: any Decoder) throws {
            value = try? Value(from: decoder)
        }
    }
}

extension CalendarDay {
    fileprivate func earlier(by days: Int) -> CalendarDay {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = .gmt
        let noon = DateComponents(year: month.year, month: month.month, day: day, hour: 12)
        guard let date = calendar.date(from: noon) else { return self }
        return CalendarDay(
            containing: date.addingTimeInterval(-Double(days) * 86_400), in: .gmt) ?? self
    }
}
