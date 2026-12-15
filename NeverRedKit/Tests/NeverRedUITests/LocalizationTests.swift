import Foundation
import Testing

@testable import NeverRedUI

@Suite("Textos")
struct LocalizationTests {
    /// Un recurso que no llega al paquete deja la clave en pantalla.
    @Test("El catálogo en español viaja con el módulo")
    func spanishCatalog() {
        #expect(String(localized: .rootTitle) == "NeverRed")
        #expect(
            String(localized: .rootDescription) == "Contabilidad personal por partida doble"
        )
    }
}
