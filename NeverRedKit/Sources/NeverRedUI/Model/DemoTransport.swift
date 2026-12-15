#if DEBUG
    import Foundation
    import NeverRedCore
    import NeverRedMarket

    /// Proveedor simulado para las pruebas de interfaz, que nunca se conectan.
    /// No está en la versión publicada.
    struct DemoTransport: MarketTransport {
        func data(from url: URL) async throws(MarketError) -> Data {
            let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
            func value(_ name: String) -> String { items.first { $0.name == name }?.value ?? "" }
            if value("apikey").hasPrefix("MALA") {
                return Data(#"{"Error Message": "the parameter apikey is invalid"}"#.utf8)
            }
            let symbol = value("symbol")
            switch symbol {
            case "NADA": return Data(#"{"Error Message": "Invalid API call."}"#.utf8)
            case "SINRED": throw .offline
            default: return Data(body(for: symbol).utf8)
            }
        }

        /// Cien días de precios inventados, distintos para cada símbolo.
        private func body(for symbol: String) -> String {
            let seed = Double(symbol.utf8.reduce(0) { $0 + Int($1) })
            let slope = symbol.hasPrefix("B") ? -0.3 : 0.2
            let days = (0..<100).map { index -> String in
                let date = Date(timeIntervalSinceNow: Double(index - 99) * 86_400)
                let price = 100 + Double(index) * slope + 4 * sin(Double(index) / 6 + seed)
                let close = String(format: "%.4f", price)
                return
                    "\"\(CalendarDay.today(at: date, in: .gmt).iso)\": {\"4. close\": \"\(close)\"}"
            }
            return "{\"Time Series (Daily)\": {\(days.joined(separator: ","))}}"
        }
    }
#endif
