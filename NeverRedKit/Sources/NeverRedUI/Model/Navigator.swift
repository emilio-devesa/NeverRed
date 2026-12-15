import NeverRedCore
import Observation

/// Qué se está viendo. Se conserva al cambiar de sección.
@MainActor
@Observable
final class Navigator {
    enum Section: Hashable {
        case home
        case journal
    }

    /// Hoja abierta para crear o cambiar un asiento.
    enum Editor: Identifiable {
        case quick(QuickEntryDraft.Kind)
        case new
        case duplicate(Entry)
        case edit(Entry)

        var id: String {
            switch self {
            case .quick(let kind): "quick-\(kind)"
            case .new: "new"
            case .duplicate(let entry): "duplicate-\(entry.id.value)"
            case .edit(let entry): "edit-\(entry.id.value)"
            }
        }
    }

    var section = Section.home
    var editor: Editor?
    var journal: JournalFilter

    init(month: CalendarMonth) {
        journal = JournalFilter(month: month)
    }

    /// Después de guardar, el diario muestra el mes del asiento.
    func showInJournal(_ day: CalendarDay) {
        journal = JournalFilter(month: day.month)
    }
}
