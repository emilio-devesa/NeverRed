import Foundation

/// Identificador de una cuenta, un asiento o una plantilla.
///
/// `Owner` impide usar, por ejemplo, el de un asiento donde va el de una cuenta.
public struct Identifier<Owner>: Hashable, Comparable, Sendable {
    public let value: String

    /// Mismo alfabeto que la 2.9.1: de 1 a 64 letras, cifras o `_ . : -`.
    public init?(_ value: String) {
        let isValid = value.utf8.allSatisfy { byte in
            switch byte {
            case UInt8(ascii: "a")...UInt8(ascii: "z"), UInt8(ascii: "A")...UInt8(ascii: "Z"),
                UInt8(ascii: "0")...UInt8(ascii: "9"), UInt8(ascii: "_"), UInt8(ascii: "."),
                UInt8(ascii: ":"), UInt8(ascii: "-"):
                true
            default: false
            }
        }
        guard isValid, (1...64).contains(value.utf8.count) else { return nil }
        self.value = value
    }

    private init(uuid: UUID) {
        value = uuid.uuidString.lowercased()
    }

    /// Identificador nuevo e irrepetible.
    public static func random() -> Identifier {
        Identifier(uuid: UUID())
    }

    public static func < (lhs: Identifier, rhs: Identifier) -> Bool {
        lhs.value.utf8.lexicographicallyPrecedes(rhs.value.utf8)
    }
}
