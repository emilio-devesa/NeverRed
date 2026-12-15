/// Importe exacto en céntimos enteros. Nunca usa coma flotante.
public struct Money: Hashable, Comparable, Sendable {
    public let cents: Int64

    public init(cents: Int64) {
        self.cents = cents
    }

    public static let zero = Money(cents: 0)

    /// Mayor importe de una línea: 9.999.999.999.999,99.
    ///
    /// Son 15 cifras, las que un decimal de JSON conserva sin perder céntimos
    /// al exportar a la 2.9.1.
    public static let maximumAmount = Money(cents: 999_999_999_999_999)

    public static func < (lhs: Money, rhs: Money) -> Bool {
        lhs.cents < rhs.cents
    }
}

// Solo para el módulo: `Ledger.maximumVolume` garantiza que las sumas de un
// libro válido no desbordan. Fuera de ese caso hay que usar `adding(_:)`.
extension Money {
    static func + (lhs: Money, rhs: Money) -> Money {
        Money(cents: lhs.cents + rhs.cents)
    }

    static func - (lhs: Money, rhs: Money) -> Money {
        Money(cents: lhs.cents - rhs.cents)
    }

    static func += (lhs: inout Money, rhs: Money) {
        lhs = lhs + rhs
    }

}

extension Money {
    /// Suma comprobada: `nil` si no cabe.
    public func adding(_ other: Money) -> Money? {
        let (sum, overflow) = cents.addingReportingOverflow(other.cents)
        return overflow ? nil : Money(cents: sum)
    }
}

// MARK: - Importes escritos por el usuario

/// Motivo por el que no se acepta un importe escrito.
public enum MoneyInputError: Error, Equatable, Sendable {
    case empty
    case malformed
    case negative
    /// «1.234» puede ser mil doscientos treinta y cuatro o tener tres decimales.
    case ambiguousSeparator
    case tooManyDecimals
    case tooLarge
}

extension Money {
    /// Lee un importe escrito a mano, sin redondear ni adivinar.
    ///
    /// Acepta «12», «12,50», «12.50» y, con miles, «1.234,56» o «1,234.56».
    public init(userInput text: String) throws(MoneyInputError) {
        var characters = Array(text.utf8)
        while characters.first?.isSpace == true { characters.removeFirst() }
        while characters.last?.isSpace == true { characters.removeLast() }
        guard let first = characters.first else { throw .empty }
        if first == UInt8(ascii: "-") { throw .negative }

        let separators = characters.indices.filter { characters[$0].isSeparator }
        guard characters.allSatisfy({ $0.isDigit || $0.isSeparator }), first.isDigit else {
            throw .malformed
        }

        var whole = characters[...]
        var decimals: ArraySlice<UInt8> = []
        if let last = separators.last {
            whole = characters[..<last]
            decimals = characters[(last + 1)...]
            let groups = whole.split(
                omittingEmptySubsequences: false, whereSeparator: \.isSeparator)
            if groups.count > 1 {
                // Con miles, el separador decimal tiene que ser el otro.
                let thousands = separators.dropLast().map { characters[$0] }
                guard thousands.allSatisfy({ $0 == thousands[0] && $0 != characters[last] }),
                    (1...3).contains(groups[0].count), groups[0].first != UInt8(ascii: "0"),
                    groups.dropFirst().allSatisfy({ $0.count == 3 })
                else { throw .malformed }
            } else if decimals.count == 3, whole.count <= 3, first != UInt8(ascii: "0") {
                throw .ambiguousSeparator
            }
        }
        guard decimals.count <= 2 else { throw .tooManyDecimals }

        var cents: Int64 = 0
        let padding = [UInt8](repeating: UInt8(ascii: "0"), count: 2 - decimals.count)
        for digit in whole.filter(\.isDigit) + decimals + padding {
            cents = cents * 10 + Int64(digit - UInt8(ascii: "0"))
            guard cents <= Money.maximumAmount.cents else { throw .tooLarge }
        }
        self.init(cents: cents)
    }
}

extension UInt8 {
    var isDigit: Bool { (UInt8(ascii: "0")...UInt8(ascii: "9")).contains(self) }
    fileprivate var isSeparator: Bool { self == UInt8(ascii: ",") || self == UInt8(ascii: ".") }
    fileprivate var isSpace: Bool { self == UInt8(ascii: " ") || self == UInt8(ascii: "\t") }
}
