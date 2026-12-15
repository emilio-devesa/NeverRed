import Foundation

/// Mes de calendario (`AAAA-MM`), sin horas ni zona horaria.
public struct CalendarMonth: Hashable, Comparable, Sendable {
    public let year: Int
    public let month: Int

    /// `nil` si el mes no existe o el año no está entre 1 y 9999.
    public init?(year: Int, month: Int) {
        guard (1...9999).contains(year), (1...12).contains(month) else { return nil }
        self.year = year
        self.month = month
    }

    private init(knownYear year: Int, month: Int) {
        self.year = year
        self.month = month
    }

    static let last = CalendarMonth(knownYear: 9999, month: 12)

    /// Lee exactamente `AAAA-MM`.
    public init?(iso text: String) {
        let utf8 = Array(text.utf8)
        guard utf8.count == 7, utf8[4] == UInt8(ascii: "-"),
            let year = Int(digits: utf8[0..<4]), let month = Int(digits: utf8[5..<7])
        else { return nil }
        self.init(year: year, month: month)
    }

    /// Mes en curso en esa zona horaria.
    public init?(containing instant: Date, in timeZone: TimeZone) {
        guard let day = CalendarDay(containing: instant, in: timeZone) else { return nil }
        self = day.month
    }

    public var iso: String { "\(year.padded(to: 4))-\(month.padded(to: 2))" }

    public var dayCount: Int {
        switch month {
        case 2: isLeapYear ? 29 : 28
        case 4, 6, 9, 11: 30
        default: 31
        }
    }

    public var firstDay: CalendarDay { CalendarDay(month: self, clampingDay: 1) }
    public var lastDay: CalendarDay { CalendarDay(month: self, clampingDay: dayCount) }

    /// Mes desplazado; un número negativo va hacia atrás. `nil` si se sale.
    public func adding(months: Int) -> CalendarMonth? {
        let (index, overflow) = (year * 12 + month - 1).addingReportingOverflow(months)
        guard !overflow, index >= 12 else { return nil }
        return CalendarMonth(year: index / 12, month: index % 12 + 1)
    }

    /// Los últimos `count` meses en orden, incluido este.
    public func trailing(_ count: Int) -> [CalendarMonth] {
        (0..<max(0, count)).reversed().compactMap { adding(months: -$0) }
    }

    public static func < (lhs: CalendarMonth, rhs: CalendarMonth) -> Bool {
        (lhs.year, lhs.month) < (rhs.year, rhs.month)
    }

    private var isLeapYear: Bool {
        year.isMultiple(of: 4) && (!year.isMultiple(of: 100) || year.isMultiple(of: 400))
    }
}

extension Int {
    /// Número formado solo por cifras ASCII.
    init?(digits: ArraySlice<UInt8>) {
        guard !digits.isEmpty, digits.allSatisfy(\.isDigit) else { return nil }
        self = digits.reduce(0) { $0 * 10 + Int($1 - UInt8(ascii: "0")) }
    }

    func padded(to width: Int) -> String {
        let text = String(self)
        return String(repeating: "0", count: Swift.max(0, width - text.count)) + text
    }
}
