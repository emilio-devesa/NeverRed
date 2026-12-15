import Foundation
import NeverRedCore

/// Qué asientos muestra el diario: los de un mes o los de un rango de fechas.
struct JournalFilter: Equatable {
    struct DayRange: Equatable {
        var first: CalendarDay
        var last: CalendarDay
    }

    var month: CalendarMonth
    /// Si hay un rango, sustituye al mes.
    var range: DayRange?
    var query = ""

    var isSearching: Bool { !trimmedQuery.isEmpty }

    /// Asientos del más reciente al más antiguo.
    func entries(in ledger: Ledger) -> [Entry] {
        let names = Dictionary(uniqueKeysWithValues: ledger.accounts.map { ($0.id, $0.name) })
        return ledger.entries.reversed().filter { entry in
            isInPeriod(entry.day) && matches(entry, names)
        }
    }

    /// Meses por los que se puede navegar: desde el primer asiento hasta hoy, o
    /// hasta el último asiento si tiene fecha futura.
    static func months(
        in ledger: Ledger, today: CalendarDay
    ) -> ClosedRange<CalendarMonth> {
        let first = min(ledger.firstMonth ?? today.month, today.month)
        let last = max(ledger.entries.last?.day.month ?? today.month, today.month)
        return first...last
    }

    private var trimmedQuery: String {
        query.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private func isInPeriod(_ day: CalendarDay) -> Bool {
        if let range { return range.first <= day && day <= range.last }
        return day.month == month
    }

    /// Busca en la descripción y en los nombres de las cuentas, sin distinguir
    /// mayúsculas ni acentos.
    private func matches(_ entry: Entry, _ names: [Account.ID: String]) -> Bool {
        guard isSearching else { return true }
        return entry.description.localizedStandardContains(trimmedQuery)
            || entry.lines.contains {
                names[$0.account]?.localizedStandardContains(trimmedQuery) == true
            }
    }
}
