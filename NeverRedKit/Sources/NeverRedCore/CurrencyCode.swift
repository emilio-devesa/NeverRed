/// Código de divisa de tres letras mayúsculas, como `EUR`.
public struct CurrencyCode: Hashable, Sendable {
    public let value: String

    public init?(_ value: String) {
        let letters = UInt8(ascii: "A")...UInt8(ascii: "Z")
        guard value.utf8.count == 3, value.utf8.allSatisfy(letters.contains) else { return nil }
        self.value = value
    }

    private init(known value: String) {
        self.value = value
    }

    /// Divisa por defecto, igual que en la 2.9.1.
    public static let euro = CurrencyCode(known: "EUR")
}
