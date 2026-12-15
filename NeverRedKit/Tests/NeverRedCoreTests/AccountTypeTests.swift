import Foundation
import NeverRedCore
import Testing

@Suite("Tipos de cuenta")
struct AccountTypeTests {
    /// Mismos valores que `VALID_TYPES` en `legacy:backend/auth.py`.
    @Test("Conserva los valores del formato 2.9.1")
    func legacyValues() {
        #expect(
            AccountType.allCases.map(\.rawValue)
                == ["Activo", "Pasivo", "Patrimonio", "Ingreso", "Gasto"]
        )
    }

    @Test("Rechaza tipos desconocidos", arguments: ["activo", "Asset", "", "Otro"])
    func unknownValues(value: String) throws {
        let json = try JSONEncoder().encode([value])
        #expect(throws: DecodingError.self) {
            try JSONDecoder().decode([AccountType].self, from: json)
        }
    }
}
