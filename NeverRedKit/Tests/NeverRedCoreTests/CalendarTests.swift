import Foundation
import Testing

@testable import NeverRedCore

@Suite("Fechas")
struct CalendarTests {
    private func instant(_ iso: String) throws -> Date {
        try Date(iso, strategy: .iso8601)
    }

    private func zone(_ name: String) throws -> TimeZone {
        try #require(TimeZone(identifier: name))
    }

    /// El mismo instante es un día distinto en cada extremo del mundo.
    @Test(arguments: [
        ("Pacific/Kiritimati", "2026-12-16"), ("Europe/Madrid", "2026-12-15"),
        ("Etc/GMT+12", "2026-12-14"),
    ])
    func todayFollowsTheTimeZone(name: String, expected: String) throws {
        let now = try instant("2026-12-15T11:30:00Z")
        let today = CalendarDay(containing: now, in: try zone(name))
        #expect(today?.iso == expected)
    }

    @Test func dayAndMonthAreLocalJustAfterMidnight() throws {
        let now = try instant("2026-12-31T23:30:00Z")
        let madrid = try zone("Europe/Madrid")
        #expect(CalendarDay(containing: now, in: madrid)?.iso == "2027-01-01")
        #expect(CalendarMonth(containing: now, in: madrid)?.iso == "2027-01")
        #expect(CalendarMonth(containing: now, in: .gmt)?.iso == "2026-12")
    }

    @Test func leapYears() throws {
        #expect(try month("2024-02").dayCount == 29)
        #expect(try month("2023-02").dayCount == 28)
        #expect(try month("2000-02").dayCount == 29)
        #expect(try month("2100-02").dayCount == 28)
    }

    @Test func consecutiveDays() throws {
        #expect(try day("2024-02-28").next?.iso == "2024-02-29")
        #expect(try day("2024-02-29").next?.iso == "2024-03-01")
        #expect(try day("2024-01-01").previous?.iso == "2023-12-31")
        #expect(try day("9999-12-31").next == nil)
        #expect(try day("0001-01-01").previous == nil)
        #expect(
            try day("2024-03-01").trailing(3).map(\.iso) == [
                "2024-02-28", "2024-02-29", "2024-03-01",
            ])
        #expect(try day("2024-03-01").trailing(0).isEmpty)
    }

    /// Contraste con el calendario del sistema durante ocho siglos.
    @Test func monthLengthsMatchFoundation() throws {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = .gmt
        for year in 1600...2400 {
            for number in 1...12 {
                let month = try #require(CalendarMonth(year: year, month: number))
                let date = try #require(
                    calendar.date(from: DateComponents(year: year, month: number)))
                #expect(month.dayCount == calendar.range(of: .day, in: .month, for: date)?.count)
            }
        }
    }

    @Test func monthLimits() throws {
        #expect(try month("9999-12").adding(months: 1) == nil)
        #expect(try month("0001-01").adding(months: -1) == nil)
        #expect(try month("2026-12").adding(months: .max) == nil)
        #expect(try month("2026-12").adding(months: .min) == nil)
        #expect(CalendarMonth(iso: "2026-13") == nil)
        #expect(CalendarMonth(iso: "2026-1") == nil)
    }
}
