import Foundation

/// Símbolo de un valor, como «AAPL» o «AIR.MC», con las reglas de la 2.9.1.
public struct MarketSymbol: Hashable, Sendable {
    public let value: String

    /// Quita los espacios y pasa a mayúsculas antes de comprobarlo.
    public init?(_ text: String) {
        let value = text.filter { !$0.isWhitespace }.uppercased()
        guard (1...12).contains(value.utf8.count), value.utf8.allSatisfy(\.isSymbolCharacter)
        else { return nil }
        self.value = value
    }
}

extension MarketSymbol: Codable {
    public init(from decoder: any Decoder) throws {
        let text = try decoder.singleValueContainer().decode(String.self)
        guard let symbol = MarketSymbol(text), symbol.value == text else {
            throw DecodingError.dataCorrupted(
                .init(codingPath: decoder.codingPath, debugDescription: "Símbolo no válido"))
        }
        self = symbol
    }

    public func encode(to encoder: any Encoder) throws {
        var container = encoder.singleValueContainer()
        try container.encode(value)
    }
}

extension UInt8 {
    fileprivate var isSymbolCharacter: Bool {
        switch self {
        case UInt8(ascii: "A")...UInt8(ascii: "Z"), UInt8(ascii: "0")...UInt8(ascii: "9"),
            UInt8(ascii: "."), UInt8(ascii: "-"), UInt8(ascii: ":"):
            true
        default: false
        }
    }
}
