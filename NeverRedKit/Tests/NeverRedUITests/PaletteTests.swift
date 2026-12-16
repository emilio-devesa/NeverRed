import Foundation
import SwiftUI
import Testing

@testable import NeverRedUI

/// Contraste según WCAG 2.2. Los fondos son los del sistema en iOS y macOS
/// 27.3: pantalla, celda y hoja.
@Suite("Colores")
struct PaletteTests {
    struct Theme: CustomTestStringConvertible, Sendable {
        let isDark: Bool
        let isStrong: Bool
        let surfaces: [UInt32]

        var testDescription: String {
            (isDark ? "oscuro" : "claro") + (isStrong ? ", aumentado" : "")
        }
    }

    static let themes = [
        Theme(isDark: false, isStrong: false, surfaces: [0xFFFFFF, 0xF2F2F7]),
        Theme(isDark: true, isStrong: false, surfaces: [0x000000, 0x1C1C1E, 0x1E1E1E, 0x2C2C2E]),
        Theme(isDark: false, isStrong: true, surfaces: [0xFFFFFF, 0xEBEBF0]),
        Theme(isDark: true, isStrong: true, surfaces: [0x000000, 0x242426, 0x363638]),
    ]

    @Test(arguments: themes)
    func textsAreReadable(theme: Theme) {
        for shade in [Shade.action, .secondary, .danger] {
            let color = shade.value(isDark: theme.isDark, isStrong: theme.isStrong)
            for surface in theme.surfaces {
                #expect(contrast(color, surface) >= (theme.isStrong ? 7 : 4.5), "\(hex(color))")
            }
        }
    }

    /// Los botones de Inicio: el texto va sobre un 18 % de su propio color.
    @Test(arguments: themes)
    func tintedButtonsAreReadable(theme: Theme) {
        let color = Shade.action.value(isDark: theme.isDark, isStrong: theme.isStrong)
        // La celda en la que están, en cada tema.
        let cell: UInt32 =
            theme.isDark ? (theme.isStrong ? 0x242426 : 0x1C1C1E) : 0xFFFFFF
        let fill = [16, 8, 0].reduce(UInt32(0)) { result, shift in
            let mix = Double((color >> shift) & 0xFF) * 0.18 + Double((cell >> shift) & 0xFF) * 0.82
            return result | UInt32(mix.rounded()) << shift
        }
        #expect(contrast(color, fill) >= (theme.isStrong ? 7 : 4.5))
    }

    @Test(arguments: themes)
    func whiteTextsAreReadable(theme: Theme) {
        for shade in [Shade.actionFill, .dangerFill] {
            let color = shade.value(isDark: theme.isDark, isStrong: theme.isStrong)
            #expect(contrast(color, 0xFFFFFF) >= (theme.isStrong ? 7 : 4.5), "\(hex(color))")
        }
    }

    @Test(arguments: themes)
    func chartsAreVisible(theme: Theme) {
        for shade in Shade.accountSeries + [.gray] {
            let color = shade.value(isDark: theme.isDark, isStrong: theme.isStrong)
            for surface in theme.surfaces {
                #expect(contrast(color, surface) >= (theme.isStrong ? 4.5 : 3), "\(hex(color))")
            }
        }
    }

    /// El color que se dibuja es el de la tabla y cambia con el tema.
    @MainActor @Test func colorsFollowTheTheme() {
        var environment = EnvironmentValues()
        #if os(macOS)
            let isStrong = NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast
        #else
            let isStrong = false
        #endif
        for scheme in [ColorScheme.light, .dark] {
            environment.colorScheme = scheme
            let expected = Shade.action.value(isDark: scheme == .dark, isStrong: isStrong)
            let drawn = Color.action.resolve(in: environment)
            let parts = [drawn.red, drawn.green, drawn.blue].map {
                UInt32(($0 * 255).rounded())
            }
            #expect(parts == [expected >> 16, (expected >> 8) & 0xFF, expected & 0xFF])
        }
    }

    #if os(macOS)
        /// «Aumentar contraste» en Ajustes del Sistema, en cada tema.
        @MainActor @Test(arguments: themes)
        func increasedContrastChangesTheColor(theme: Theme) throws {
            let isStrong = theme.isStrong
            let color = Shade.action.drawn { isStrong }
            let appearance = try #require(
                NSAppearance(named: theme.isDark ? .darkAqua : .aqua))
            var parts: [UInt32] = []
            appearance.performAsCurrentDrawingAppearance {
                guard let drawn = NSColor(color).usingColorSpace(.sRGB) else { return }
                parts = [drawn.redComponent, drawn.greenComponent, drawn.blueComponent]
                    .map { UInt32(($0 * 255).rounded()) }
            }
            let expected = Shade.action.value(isDark: theme.isDark, isStrong: isStrong)
            #expect(parts == [expected >> 16, (expected >> 8) & 0xFF, expected & 0xFF])
        }
    #endif

    private func hex(_ color: UInt32) -> String { String(color, radix: 16) }

    private func contrast(_ first: UInt32, _ second: UInt32) -> Double {
        let values = [luminance(first), luminance(second)].sorted()
        return (values[1] + 0.05) / (values[0] + 0.05)
    }

    private func luminance(_ color: UInt32) -> Double {
        func channel(_ shift: UInt32) -> Double {
            let value = Double((color >> shift) & 0xFF) / 255
            return value <= 0.04045 ? value / 12.92 : pow((value + 0.055) / 1.055, 2.4)
        }
        return 0.2126 * channel(16) + 0.7152 * channel(8) + 0.0722 * channel(0)
    }
}
