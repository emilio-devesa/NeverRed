import Foundation
import NeverRedCore
import Testing

@testable import NeverRedUI

@Suite("Formatos")
struct FormattingTests {
    private let spanish = Locale(identifier: "es_ES")
    private let american = Locale(identifier: "en_US")

    /// `es_ES` separa el símbolo con un espacio que no se parte.
    private func plain(_ text: String) -> String {
        text.replacingOccurrences(of: "\u{a0}", with: " ")
    }

    @Test func money() throws {
        let dollar = try #require(CurrencyCode("USD"))
        for (cents, expected) in [
            (Int64(0), "0,00 €"), (1, "0,01 €"), (-123_456, "-1234,56 €"),
            (1_234_567, "12.345,67 €"), (999_999_999_999_999, "9.999.999.999.999,99 €"),
        ] {
            #expect(plain(Money(cents: cents).formatted(.euro, locale: spanish)) == expected)
        }
        #expect(Money(cents: 123_456).formatted(dollar, locale: american) == "$1,234.56")
    }

    @Test func selectableCurrenciesHaveTwoDecimals() {
        #expect(CurrencyCode.selectable.map(\.value) == ["EUR", "USD", "MXN", "GBP"])
        for code in CurrencyCode.selectable {
            let text = Money(cents: 105).formatted(code, locale: american)
            #expect(text.hasSuffix("1.05"), "\(text)")
        }
    }

    /// Ida y vuelta en los extremos del mundo, también con cambio de hora.
    @Test(arguments: ["Pacific/Kiritimati", "Etc/GMT+12", "Europe/Madrid", "America/Sao_Paulo"])
    func pickerDatesKeepTheirDay(zone: String) throws {
        let timeZone = try #require(TimeZone(identifier: zone))
        for iso in ["2026-03-29", "2026-10-25", "2024-02-29", "2018-11-04", "2026-12-31"] {
            let day = try day(iso)
            #expect(CalendarDay(containing: day.date(in: timeZone), in: timeZone) == day)
        }
    }

    @Test func dates() throws {
        #expect(try day("2026-12-31").formatted(locale: spanish) == "31 dic 2026")
        #expect(try month("2026-12").formatted(locale: spanish) == "diciembre de 2026")
        #expect(try month("2026-12").formatted(locale: american) == "December 2026")
        #expect(try month("2026-12").shortName(locale: spanish) == "dic")
    }

    /// Las marcas del eje no se confunden entre sí ni ocupan media gráfica.
    @Test func axisAmounts() {
        for (value, expected) in [
            (0.0, "0 €"), (0.5, "0,5 €"), (-1250, "-1250 €"), (12_500, "12.500 €"),
            (2_000_000, "2 M €"),
        ] {
            #expect(plain(value.axisText(.euro, locale: spanish)) == expected)
        }
    }

    @Test func amountSeparators() {
        #expect(spanish.amountSeparator == ",")
        #expect(american.amountSeparator == ".")
        #expect(Locale(identifier: "ar_EG").amountSeparator == ",")
    }
}
