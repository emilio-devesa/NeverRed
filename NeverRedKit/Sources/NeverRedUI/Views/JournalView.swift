import NeverRedCore
import SwiftUI

/// Libro diario: asientos de un mes o de un rango de fechas.
struct JournalView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var navigator = model.navigator
        let entries = navigator.journal.entries(in: model.ledger)
        List {
            Section {
                if navigator.journal.range == nil {
                    MonthBar(
                        month: $navigator.journal.month, today: model.today.month,
                        months: JournalFilter.months(in: model.ledger, today: model.today))
                }
                Toggle(isOn: isRangeActive) { Text(.journalRange) }
                if let range = navigator.journal.range {
                    DayPicker(title: .journalFrom, day: rangeBinding(range, \.first))
                    DayPicker(title: .journalTo, day: rangeBinding(range, \.last))
                }
                RecurringLink()
            }
            if entries.isEmpty {
                emptyMessage(navigator.journal)
            } else {
                Section {
                    ForEach(entries) { entry in
                        EntryRow(entry: entry).modifier(EntryActions(entry: entry))
                    }
                } header: {
                    Text(.journalCount(count: entries.count)).secondaryText()
                }
            }
        }
        .searchable(
            text: $navigator.journal.query, isPresented: $navigator.isSearchingJournal,
            prompt: Text(.journalSearch)
        )
        .navigationTitle(Text(.sectionJournal))
        .toolbar {
            ToolbarItem(placement: .primaryAction) { AddEntryMenu() }
        }
    }

    @ViewBuilder
    private func emptyMessage(_ filter: JournalFilter) -> some View {
        if filter.isSearching {
            ContentUnavailableView {
                Label(.journalNoResults, systemImage: "magnifyingglass")
            } description: {
                Text(filter.range == nil ? .journalNoResultsMonth : .journalNoResultsRange)
                    .secondaryText()
            }
        } else {
            ContentUnavailableView {
                Label(
                    filter.range == nil ? .journalEmpty : .journalEmptyRange, systemImage: "book")
            }
        }
    }

    /// Al activar el rango se parte del mes que se estaba viendo.
    private var isRangeActive: Binding<Bool> {
        let navigator = model.navigator
        return Binding {
            navigator.journal.range != nil
        } set: { isActive in
            let month = navigator.journal.month
            navigator.journal.range =
                isActive ? .init(first: month.firstDay, last: month.lastDay) : nil
        }
    }

    /// Mover un extremo más allá del otro arrastra a los dos.
    private func rangeBinding(
        _ range: JournalFilter.DayRange,
        _ edge: WritableKeyPath<JournalFilter.DayRange, CalendarDay>
    ) -> Binding<CalendarDay> {
        let navigator = model.navigator
        return Binding {
            range[keyPath: edge]
        } set: { day in
            var updated = range
            updated[keyPath: edge] = day
            if updated.first > updated.last { updated = .init(first: day, last: day) }
            navigator.journal.range = updated
        }
    }
}

/// Mes que se ve, con botones para cambiarlo.
struct MonthBar: View {
    @Binding var month: CalendarMonth
    let today: CalendarMonth
    let months: ClosedRange<CalendarMonth>

    var body: some View {
        VStack {
            HStack {
                stepButton(.journalPrevious, image: "chevron.backward", months: -1)
                Text(verbatim: month.formatted())
                    .font(.headline)
                    .frame(maxWidth: .infinity)
                    .accessibilityAddTraits(.isHeader)
                    .accessibilityIdentifier("journal.month")
                stepButton(.journalNext, image: "chevron.forward", months: 1)
            }
            if month != today {
                Button(.journalToday) { month = today }
                    .buttonStyle(.borderless)
            }
        }
    }

    private func stepButton(
        _ title: LocalizedStringResource, image: String, months step: Int
    ) -> some View {
        let target = month.adding(months: step)
        return Button {
            if let target { month = target }
        } label: {
            Label(title, systemImage: image)
                .labelStyle(.iconOnly)
                .frame(minWidth: 44, minHeight: 44)
                .contentShape(.rect)
        }
        .buttonStyle(.borderless)
        .disabled(target.map { !months.contains($0) } ?? true)
    }
}
