import Foundation
import NeverRedCore

/// Cierres de un valor, del más antiguo al más reciente.
///
/// Son precios informativos con los decimales que dé el mercado, no importes de
/// la contabilidad: por eso usan coma flotante.
public struct PriceSeries: Equatable, Sendable {
    public struct Point: Equatable, Sendable {
        public let day: CalendarDay
        public let close: Double

        public init(day: CalendarDay, close: Double) {
            self.day = day
            self.close = close
        }
    }

    public enum Trend: String, Sendable {
        case up
        case down
        case flat
    }

    public let points: [Point]

    /// `nil` con menos de dos días, precios que no son positivos o días que no
    /// van en orden.
    public init?(_ points: [Point]) {
        guard points.count >= 2, points.allSatisfy({ $0.close.isFinite && $0.close > 0 }),
            zip(points, points.dropFirst()).allSatisfy({ $0.day < $1.day })
        else { return nil }
        self.points = points
    }

    public var first: Point { points[0] }
    public var last: Point { points[points.count - 1] }
    public var minimum: Double { points.reduce(first.close) { min($0, $1.close) } }
    public var maximum: Double { points.reduce(first.close) { max($0, $1.close) } }

    /// Variación del periodo en tanto por ciento, con dos decimales.
    public var change: Double {
        let change = (last.close - first.close) / first.close * 100
        // Redondea el valor exacto, como Python en la 2.9.1.
        return Double(String(format: "%.2f", change)) ?? change
    }

    /// Por debajo de una décima, en un sentido o en otro, no hay tendencia.
    public var trend: Trend {
        change > 0.1 ? .up : change < -0.1 ? .down : .flat
    }
}

extension PriceSeries: Codable {
    private enum CodingKeys: String, CodingKey {
        case days
        case closes
    }

    public init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        let days = try values.decode([String].self, forKey: .days).compactMap(
            CalendarDay.init(iso:))
        let closes = try values.decode([Double].self, forKey: .closes)
        guard days.count == closes.count,
            let series = PriceSeries(zip(days, closes).map { Point(day: $0, close: $1) })
        else {
            throw DecodingError.dataCorruptedError(
                forKey: .days, in: values, debugDescription: "Serie no válida")
        }
        self = series
    }

    public func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(points.map(\.day.iso), forKey: .days)
        try values.encode(points.map(\.close), forKey: .closes)
    }
}
