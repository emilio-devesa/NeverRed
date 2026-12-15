import Foundation
import NeverRedCore

/// Copia de un estado anterior de los datos.
public struct Snapshot: Identifiable, Hashable, Sendable {
    /// Por qué se hizo. Los valores forman parte del nombre del archivo.
    public enum Reason: String, Sendable {
        case automatic = "auto"
        /// Antes de importar.
        case beforeImport = "import"
        /// Antes de restaurar otra copia.
        case beforeRestore = "restore"
    }

    /// Crece con cada copia: conserva el orden aunque cambie el reloj.
    public let id: Int
    public let createdAt: Date
    public let reason: Reason
    public let size: Int
}

extension Snapshot {
    var fileName: String {
        let number = String(id)
        let padding = String(repeating: "0", count: max(0, 8 - number.count))
        let seconds = max(0, Int(createdAt.timeIntervalSince1970))
        return "snapshot-\(padding)\(number)-\(seconds)-\(reason.rawValue).json"
    }

    /// `nil` si el archivo no es una copia.
    init?(_ file: StoredFile) {
        let parts = file.name.split(separator: "-", omittingEmptySubsequences: false)
        guard parts.count == 4, parts[0] == "snapshot", parts[3].hasSuffix(".json"),
            let id = Int(parts[1]), id > 0, let seconds = Int(parts[2]),
            let reason = Reason(rawValue: String(parts[3].dropLast(5)))
        else { return nil }
        self.init(
            id: id, createdAt: Date(timeIntervalSince1970: TimeInterval(seconds)),
            reason: reason, size: file.size)
    }
}

/// Qué copias se conservan.
///
/// La 2.9.1 guardaba solo las 20 últimas, que pueden abarcar 20 horas de uso.
enum SnapshotPolicy {
    static let interval: TimeInterval = 3600
    static let recentCount = 20
    static let dayCount = 30
    static let monthCount = 12
    static let maximumBytes = 50 * 1024 * 1024

    /// Como mucho una copia automática por hora. Si el reloj se ha atrasado,
    /// también toca: esperar a alcanzar la última podría ser esperar años.
    static func isDue(after latest: Snapshot?, now: Date) -> Bool {
        guard let latest else { return true }
        return now < latest.createdAt || now.timeIntervalSince(latest.createdAt) >= interval
    }

    /// Copias que sobran: ni recientes, ni la última de su día, ni de su mes.
    ///
    /// Cuenta días y meses con copias, no desde hoy: un reloj adelantado por
    /// error no debe borrar el historial. Si no caben todas, reparte el espacio
    /// entre recientes, días y meses. La más reciente se conserva siempre.
    static func expired(_ snapshots: [Snapshot], in timeZone: TimeZone) -> [Snapshot] {
        let newestFirst = snapshots.sorted { $0.id > $1.id }
        let recent = Array(newestFirst.prefix(recentCount))
        let days = latest(of: newestFirst, limit: dayCount) {
            CalendarDay(containing: $0.createdAt, in: timeZone)
        }
        let months = latest(of: newestFirst, limit: monthCount) {
            CalendarMonth(containing: $0.createdAt, in: timeZone)
        }

        var kept: Set<Int> = []
        var bytes = 0
        for position in 0..<max(recentCount, dayCount, monthCount) {
            for group in [recent, days, months] where position < group.count {
                let snapshot = group[position]
                guard !kept.contains(snapshot.id),
                    kept.isEmpty || bytes + snapshot.size <= maximumBytes
                else { continue }
                kept.insert(snapshot.id)
                bytes += snapshot.size
            }
        }
        return newestFirst.filter { !kept.contains($0.id) }
    }

    /// La copia más reciente de cada periodo, empezando por el último.
    private static func latest<Period: Hashable & Comparable>(
        of newestFirst: [Snapshot], limit: Int, by period: (Snapshot) -> Period?
    ) -> [Snapshot] {
        var found: [Period: Snapshot] = [:]
        for snapshot in newestFirst {
            guard let key = period(snapshot), found[key] == nil else { continue }
            found[key] = snapshot
        }
        return found.sorted { $0.key > $1.key }.prefix(limit).map(\.value)
    }
}
