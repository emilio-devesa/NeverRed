import Foundation

/// Día de calendario (`AAAA-MM-DD`). Es una fecha contable, no un instante:
/// no cambia al viajar ni al cambiar la hora del dispositivo.
public struct CalendarDay: Hashable, Comparable, Sendable {
    public let month: CalendarMonth
    public let day: Int

    /// `nil` si la fecha no existe, como el 30 de febrero.
    public init?(year: Int, month: Int, day: Int) {
        guard let month = CalendarMonth(year: year, month: month),
            (1...month.dayCount).contains(day)
        else { return nil }
        self.month = month
        self.day = day
    }

    /// Lee exactamente `AAAA-MM-DD`.
    public init?(iso text: String) {
        let utf8 = Array(text.utf8)
        guard utf8.count == 10, utf8[4] == UInt8(ascii: "-"), utf8[7] == UInt8(ascii: "-"),
            let year = Int(digits: utf8[0..<4]), let month = Int(digits: utf8[5..<7]),
            let day = Int(digits: utf8[8..<10])
        else { return nil }
        self.init(year: year, month: month, day: day)
    }

    /// Día que marca el calendario en esa zona horaria.
    ///
    /// Usa siempre el calendario gregoriano, aunque el dispositivo tenga otro.
    public init?(containing instant: Date, in timeZone: TimeZone) {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let parts = calendar.dateComponents([.era, .year, .month, .day], from: instant)
        guard parts.era == 1, let year = parts.year, let month = parts.month, let day = parts.day
        else { return nil }
        self.init(year: year, month: month, day: day)
    }

    /// Último día que se puede representar: 31 de diciembre de 9999.
    static let last = CalendarMonth.last.lastDay

    /// Como `init(containing:in:)`, pero siempre da un día. Solo difiere con un
    /// reloj en un año imposible.
    public static func today(at instant: Date, in timeZone: TimeZone) -> CalendarDay {
        CalendarDay(containing: instant, in: timeZone) ?? last
    }

    /// Ese día del mes, o el último si el mes es más corto.
    init(month: CalendarMonth, clampingDay day: Int) {
        self.month = month
        self.day = min(max(day, 1), month.dayCount)
    }

    public var iso: String { "\(month.iso)-\(day.padded(to: 2))" }

    /// Día siguiente, o `nil` después del 31 de diciembre de 9999.
    public var next: CalendarDay? {
        if day < month.dayCount { return CalendarDay(month: month, clampingDay: day + 1) }
        return month.adding(months: 1)?.firstDay
    }

    /// Día anterior, o `nil` antes del 1 de enero del año 1.
    public var previous: CalendarDay? {
        if day > 1 { return CalendarDay(month: month, clampingDay: day - 1) }
        return month.adding(months: -1)?.lastDay
    }

    /// Los últimos `count` días en orden, incluido este.
    public func trailing(_ count: Int) -> [CalendarDay] {
        guard count > 0 else { return [] }
        let days = sequence(first: self, next: \.previous).prefix(count)
        return days.reversed()
    }

    public static func < (lhs: CalendarDay, rhs: CalendarDay) -> Bool {
        (lhs.month, lhs.day) < (rhs.month, rhs.day)
    }
}
