import SwiftUI

/// Un color en cada tema, también con «Aumentar contraste».
///
/// Los de Apple no llegan al contraste que necesita un texto pequeño: en claro,
/// el azul se queda en 3,2 y el gris en 3,3. Estos son los mismos tonos, más
/// oscuros en claro y más claros en oscuro. `PaletteTests` mide cada uno.
struct Shade: Hashable, Sendable {
    let light: UInt32
    let dark: UInt32
    /// Con «Aumentar contraste» en el sistema.
    let strongLight: UInt32
    let strongDark: UInt32

    func value(isDark: Bool, isStrong: Bool) -> UInt32 {
        switch (isDark, isStrong) {
        case (false, false): light
        case (true, false): dark
        case (false, true): strongLight
        case (true, true): strongDark
        }
    }

    var color: Color {
        #if os(iOS)
            Color(
                uiColor: UIColor { traits in
                    UIColor(
                        Color(
                            hex: value(
                                isDark: traits.userInterfaceStyle == .dark,
                                isStrong: traits.accessibilityContrast == .high)))
                })
        #else
            drawn {
                // El nombre del tema nunca dice si el contraste está aumentado.
                NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast
            }
        #endif
    }

    #if os(macOS)
        func drawn(isStrong: @escaping @Sendable () -> Bool) -> Color {
            Color(
                nsColor: NSColor(name: nil) { appearance in
                    let isDark = appearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua
                    return NSColor(Color(hex: value(isDark: isDark, isStrong: isStrong())))
                })
        }
    #endif
}

extension Shade {
    /// Botones, enlaces y lo que se puede pulsar.
    static let action = Shade(
        light: 0x0060C8, dark: 0x3BA3FF, strongLight: 0x003C84, strongDark: 0xBCE2FF)
    /// Fondo de un botón con el texto en blanco.
    static let actionFill = Shade(
        light: 0x0068D6, dark: 0x0068D6, strongLight: 0x00489A, strongDark: 0x00489A)
    /// Textos de ayuda y datos secundarios.
    static let secondary = Shade(
        light: 0x636369, dark: 0xA5A5AC, strongLight: 0x45454B, strongDark: 0xD0D0D6)
    /// Botones que borran algo.
    static let danger = Shade(
        light: 0xD70015, dark: 0xFF7A7C, strongLight: 0x9A000F, strongDark: 0xFFB4B6)
    /// Fondo rojo con el texto o el símbolo en blanco.
    static let dangerFill = Shade(
        light: 0xD70015, dark: 0xD70015, strongLight: 0x9A000F, strongDark: 0x9A000F)

    // Colores de las gráficas, ordenados para que se distingan con daltonismo.
    // El verde y el rojo de la 2.9.1 se confunden entre sí.
    static let blue = Shade(
        light: 0x0068D6, dark: 0x0091FF, strongLight: 0x00489A, strongDark: 0x92CEFF)
    static let orange = Shade(
        light: 0xD96500, dark: 0xFF9230, strongLight: 0x8A3B00, strongDark: 0xFFB57A)
    static let purple = Shade(
        light: 0xB92AD0, dark: 0xDB34F2, strongLight: 0x7F1F8D, strongDark: 0xF2B8FF)
    static let teal = Shade(
        light: 0x0092A0, dark: 0x00D2E0, strongLight: 0x00525F, strongDark: 0x3BDDEC)
    static let pink = Shade(
        light: 0xE7124D, dark: 0xFF375F, strongLight: 0x9E0834, strongDark: 0xFFB0D6)
    static let gray = Shade(
        light: 0x77777C, dark: 0x98989D, strongLight: 0x4E4E52, strongDark: 0xC7C7CC)

    static let accountSeries = [blue, orange, purple, teal, pink]
}

extension Color {
    static let action = Shade.action.color
    static let actionFill = Shade.actionFill.color
    static let secondaryText = Shade.secondary.color
    static let danger = Shade.danger.color
    static let dangerFill = Shade.dangerFill.color
    static let income = Shade.blue.color
    static let expenses = Shade.orange.color
    static let simulationBase = Shade.blue.color
    static let simulationTop = Shade.orange.color
    static let prices = Shade.blue.color
    static let others = Shade.gray.color
    static let accountSeries = Shade.accountSeries.map(\.color)

    fileprivate init(hex: UInt32) {
        func part(_ shift: UInt32) -> Double { Double((hex >> shift) & 0xFF) / 255 }
        self.init(.sRGB, red: part(16), green: part(8), blue: part(0))
    }
}

extension View {
    /// El azul de la app en lugar del del sistema. Cada ventana y cada hoja
    /// necesita el suyo.
    func appColors() -> some View { tint(.action) }

    /// Texto de ayuda o dato secundario. Las listas no heredan este color.
    func secondaryText() -> some View { foregroundStyle(Color.secondaryText) }
}
