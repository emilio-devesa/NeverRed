// swift-tools-version: 6.2
import PackageDescription

// Los avisos del compilador se tratan como defectos.
let strict: [SwiftSetting] = [.treatAllWarnings(as: .error)]

let package = Package(
    name: "NeverRedKit",
    defaultLocalization: "es",
    platforms: [.iOS("27.3"), .macOS("27.3")],
    products: [
        .library(name: "NeverRedCore", targets: ["NeverRedCore"]),
        .library(name: "NeverRedStore", targets: ["NeverRedStore"]),
        .library(name: "NeverRedUI", targets: ["NeverRedUI"]),
    ],
    targets: [
        // Dominio contable: sin interfaz, disco ni red.
        .target(name: "NeverRedCore", swiftSettings: strict),
        // Datos en el dispositivo: guardado, copias y recuperación.
        .target(
            name: "NeverRedStore",
            dependencies: ["NeverRedCore"],
            swiftSettings: strict
        ),
        // Cotizaciones: proveedor, datos descargados, cuota y clave del usuario.
        .target(
            name: "NeverRedMarket",
            dependencies: ["NeverRedCore", "NeverRedStore"],
            swiftSettings: strict
        ),
        // Telemetría opcional: permiso, conteos, firma y envío.
        .target(
            name: "NeverRedTelemetry",
            dependencies: ["NeverRedStore"],
            swiftSettings: strict
        ),
        // Vistas SwiftUI y textos compartidos por iPhone y Mac.
        .target(
            name: "NeverRedUI",
            dependencies: ["NeverRedCore", "NeverRedStore", "NeverRedMarket", "NeverRedTelemetry"],
            resources: [.process("Resources")],
            swiftSettings: strict
        ),
        .testTarget(
            name: "NeverRedCoreTests",
            dependencies: ["NeverRedCore"],
            // Casos generados por scripts/generate-fixtures.sh.
            resources: [.copy("Fixtures")],
            swiftSettings: strict
        ),
        .testTarget(
            name: "NeverRedStoreTests",
            dependencies: ["NeverRedStore"],
            // Archivos generados por scripts/generate-fixtures.sh.
            resources: [.copy("Fixtures")],
            swiftSettings: strict
        ),
        .testTarget(
            name: "NeverRedMarketTests",
            dependencies: ["NeverRedMarket"],
            // Casos generados por scripts/generate-fixtures.sh.
            resources: [.copy("Fixtures")],
            swiftSettings: strict
        ),
        .testTarget(
            name: "NeverRedTelemetryTests",
            dependencies: ["NeverRedTelemetry"],
            // Casos generados por scripts/generate-fixtures.sh.
            resources: [.copy("Fixtures")],
            swiftSettings: strict
        ),
        .testTarget(
            name: "NeverRedUITests",
            dependencies: ["NeverRedUI", "NeverRedMarket", "NeverRedTelemetry"],
            swiftSettings: strict
        ),
    ],
    swiftLanguageModes: [.v6]
)
