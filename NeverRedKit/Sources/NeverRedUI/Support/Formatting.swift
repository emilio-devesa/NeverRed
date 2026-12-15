import Foundation
import NeverRedCore

extension Money {
    /// Importe con la divisa. `Decimal` es exacto: aquí no hay coma flotante.
    func formatted(_ currency: CurrencyCode, locale: Locale = .autoupdatingCurrent) -> String {
        (Decimal(cents) / 100).formatted(.currency(code: currency.value).locale(locale))
    }

    /// Texto para un campo editable: sin divisa ni separador de miles, que al
    /// volver a leerlo sería ambiguo.
    func inputText(separator: String) -> String {
        let decimals = cents % 100
        return "\(cents / 100)\(separator)\(decimals < 10 ? "0" : "")\(decimals)"
    }
}

extension Locale {
    /// Separador decimal para los campos de importe, que solo admiten dos.
    var amountSeparator: String { decimalSeparator == "." ? "." : "," }
}

extension CurrencyCode {
    /// Divisas que se pueden elegir. Todas tienen dos decimales: el libro
    /// guarda céntimos y otras, como el yen, se mostrarían mal.
    static let selectable = ["EUR", "USD", "MXN", "GBP"].compactMap(CurrencyCode.init)

    func name(locale: Locale = .autoupdatingCurrent) -> String {
        locale.localizedString(forCurrencyCode: value) ?? value
    }
}

extension CalendarDay {
    /// Mediodía de ese día, para los controles y formatos que piden una fecha.
    /// A mediodía ningún cambio de hora puede mover el día.
    func date(in timeZone: TimeZone) -> Date {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let parts = DateComponents(year: month.year, month: month.month, day: day, hour: 12)
        return calendar.date(from: parts) ?? .distantPast
    }

    func formatted(locale: Locale = .autoupdatingCurrent) -> String {
        date(in: .gmt).formatted(
            Date.FormatStyle(
                date: .abbreviated, time: .omitted, locale: locale,
                calendar: Calendar(identifier: .gregorian), timeZone: .gmt))
    }
}

extension CalendarMonth {
    /// «diciembre de 2026», según el idioma.
    func formatted(locale: Locale = .autoupdatingCurrent) -> String {
        let style = Date.FormatStyle(
            locale: locale, calendar: Calendar(identifier: .gregorian), timeZone: .gmt)
        return firstDay.date(in: .gmt).formatted(style.month(.wide).year())
    }

    /// «dic», para los ejes de las gráficas.
    func shortName(locale: Locale = .autoupdatingCurrent) -> String {
        let style = Date.FormatStyle(
            locale: locale, calendar: Calendar(identifier: .gregorian), timeZone: .gmt)
        return firstDay.date(in: .gmt).formatted(style.month(.abbreviated))
    }
}

extension Double {
    /// Precio de mercado, sin divisa: el proveedor no dice cuál es.
    func priceText(locale: Locale = .autoupdatingCurrent) -> String {
        formatted(.number.precision(.fractionLength(2...4)).locale(locale))
    }

    /// Variación con su signo, a partir de un tanto por ciento.
    func changeText(locale: Locale = .autoupdatingCurrent) -> String {
        (self / 100).formatted(
            .percent.precision(.fractionLength(2)).sign(strategy: .always(includingZero: false))
                .locale(locale))
    }

    /// Marca de un eje de importes. Las muy grandes se abrevian para que quepan.
    func axisText(_ currency: CurrencyCode, locale: Locale = .autoupdatingCurrent) -> String {
        let style = FloatingPointFormatStyle<Double>.Currency(code: currency.value, locale: locale)
        return magnitude < 100_000
            ? formatted(style.precision(.fractionLength(0...2)))
            : formatted(style.notation(.compactName))
    }
}
