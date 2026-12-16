/// Lo único que se cuenta. Son nombres del contrato con el receptor
/// (`telemetry_common.py` de la 2.9.1), que rechaza cualquier otro.
///
/// De los quince de la 2.9.1 faltan tres que aquí no existen: el CSV del banco,
/// el modo de demostración y los conflictos con el servidor.
public enum TelemetryEvent: String, CaseIterable, Codable, CodingKeyRepresentable, Sendable {
    case appOpened = "app_opened"
    case homeViewed = "vista_inicio"
    case journalViewed = "vista_diario"
    case accountLedgerViewed = "vista_mayor"
    case accountsViewed = "vista_cuentas"
    case reportsViewed = "vista_informes"
    case toolsViewed = "vista_herramientas"
    case entryCreated = "asiento_creado"
    case entryRemoved = "asiento_eliminado"
    case ledgerImported = "import_json"
    case ledgerExported = "export_json"
    case recurringGenerated = "recurrentes_generados"
}

/// Hora de reloj UTC, como las agrupa el receptor.
struct TelemetryHour: Hashable, Comparable, Codable, Sendable {
    /// «2026-12-15»
    let date: String
    /// «09»
    let hour: String

    static func < (left: Self, right: Self) -> Bool {
        (left.date, left.hour) < (right.date, right.hour)
    }
}

/// Cuántas veces se usó cada función en una hora.
struct HourlyCounts: Equatable, Codable, Sendable {
    /// Tope que admite el receptor.
    static let maximum = 1_000_000

    let hour: TelemetryHour
    private(set) var counts: [TelemetryEvent: Int] = [:]
    /// El receptor ya tiene estos mismos conteos.
    var isSent = false

    init(hour: TelemetryHour) { self.hour = hour }

    mutating func add(_ event: TelemetryEvent) {
        counts[event] = min(Self.maximum, counts[event, default: 0] + 1)
        isSent = false
    }
}
