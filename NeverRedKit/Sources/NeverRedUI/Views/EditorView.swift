import NeverRedCore
import SwiftUI

/// Hoja para crear o cambiar un asiento.
struct EditorView: View {
    let editor: Navigator.Editor

    @Environment(AppModel.self) private var model
    @Environment(\.locale) private var locale

    var body: some View {
        switch editor {
        case .quick(let kind):
            QuickEntryView(
                draft: QuickEntryDraft(kind: kind, day: model.today, ledger: model.ledger))
        case .new:
            EntryView(
                title: .entryNew, draft: EntryDraft(day: model.today, ledger: model.ledger),
                editing: nil)
        case .duplicate(let entry):
            EntryView(
                title: .entryNew,
                draft: EntryDraft(
                    entry: entry, day: model.today,
                    description: String(localized: .entryCopy(description: entry.description)),
                    separator: locale.amountSeparator),
                editing: nil)
        case .edit(let entry):
            EntryView(
                title: .entryEdit,
                draft: EntryDraft(
                    entry: entry, day: entry.day, description: entry.description,
                    separator: locale.amountSeparator),
                editing: entry.id)
        }
    }
}

/// Gasto, ingreso o transferencia con un solo importe.
private struct QuickEntryView: View {
    @Environment(AppModel.self) private var model
    @State var draft: QuickEntryDraft
    @FocusState private var isAmountFocused: Bool

    var body: some View {
        Form {
            Section {
                AmountField(
                    title: .quickAmount, text: $draft.amount, currency: model.document.currency
                )
                .focused($isAmountFocused)
                .accessibilityIdentifier("quick.amount")
                TextField(
                    text: $draft.description, prompt: Text(.entryDescriptionExample)
                ) {
                    Text(.entryDescription)
                }
                .accessibilityIdentifier("entry.description")
            }
            Section {
                AccountPicker(
                    title: sourceTitle,
                    accounts: model.ledger.selectableAccounts(
                        draft.kind.sourceTypes, keeping: draft.source),
                    selection: $draft.source)
                AccountPicker(
                    title: destinationTitle,
                    accounts: model.ledger.selectableAccounts(
                        draft.kind.destinationTypes, keeping: draft.destination),
                    selection: $draft.destination)
                DayPicker(title: .entryDate, day: $draft.day)
            }
        }
        .modifier(EntryForm(title: draft.kind.title, draft: draft, height: 300))
        .onAppear { isAmountFocused = true }
    }

    private var sourceTitle: LocalizedStringResource {
        switch draft.kind {
        case .expense: .quickPaidFrom
        case .income: .quickOrigin
        case .transfer: .quickFrom
        }
    }

    private var destinationTitle: LocalizedStringResource {
        switch draft.kind {
        case .expense: .quickCategory
        case .income: .quickPaidTo
        case .transfer: .quickTo
        }
    }
}

extension QuickEntryDraft.Kind {
    var title: LocalizedStringResource {
        switch self {
        case .expense: .quickExpenseTitle
        case .income: .quickIncomeTitle
        case .transfer: .quickTransferTitle
        }
    }
}

/// Asiento completo, con todas sus líneas al debe y al haber.
private struct EntryView: View {
    let title: LocalizedStringResource
    @State var draft: EntryDraft
    let editing: Entry.ID?

    @Environment(AppModel.self) private var model

    var body: some View {
        Form {
            Section {
                DayPicker(title: .entryDate, day: $draft.day)
                TextField(
                    text: $draft.description, prompt: Text(.entryDescriptionExample)
                ) {
                    Text(.entryDescription)
                }
                .accessibilityIdentifier("entry.description")
            }
            ForEach($draft.lines) { $line in
                Section {
                    LineFields(line: $line) {
                        draft.lines.removeAll { $0.id == line.id }
                    }
                } header: {
                    Text(.entryLine(number: position(of: line)))
                }
            }
            Section {
                Button(.entryAddLine, systemImage: "plus") {
                    draft.lines.append(EntryDraft.Line(side: .debit))
                }
            }
            Section {
                TotalRow(title: .entryDebit, total: draft.total(.debit))
                TotalRow(title: .entryCredit, total: draft.total(.credit))
            } header: {
                Text(.entryTotals)
            }
        }
        .modifier(EntryForm(title: title, draft: draft, editing: editing))
    }

    private func position(of line: EntryDraft.Line) -> Int {
        (draft.lines.firstIndex { $0.id == line.id } ?? 0) + 1
    }
}

private struct LineFields: View {
    @Binding var line: EntryDraft.Line
    let remove: () -> Void

    @Environment(AppModel.self) private var model

    var body: some View {
        AccountPicker(
            title: .entryAccount, accounts: model.ledger.selectableAccounts(keeping: line.account),
            selection: $line.account)
        Picker(selection: $line.side) {
            Text(.entryDebit).tag(EntrySide.debit)
            Text(.entryCredit).tag(EntrySide.credit)
        } label: {
            Text(.entrySide)
        }
        .pickerStyle(.segmented)
        AmountField(title: .entryAmount, text: $line.amount, currency: model.document.currency)
            .accessibilityIdentifier("entry.amount")
        Button(.entryRemoveLine, systemImage: "minus.circle", role: .destructive, action: remove)
    }
}

private struct TotalRow: View {
    let title: LocalizedStringResource
    let total: Money?

    @Environment(AppModel.self) private var model

    var body: some View {
        LabeledContent {
            Text(verbatim: total?.formatted(model.document.currency) ?? "—")
                .monospacedDigit()
        } label: {
            Text(title)
        }
    }
}

/// Parte común de los dos editores: aviso, botones y guardado. Si el guardado
/// falla, la hoja sigue abierta con lo escrito.
private struct EntryForm<Draft: SavableDraft>: ViewModifier {
    let title: LocalizedStringResource
    let draft: Draft
    var editing: Entry.ID?
    /// Alto de la hoja en el Mac. En el iPhone ocupa la pantalla.
    var height: CGFloat = 460

    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var problem: LocalizedStringResource?
    @State private var isSaving = false

    func body(content form: Content) -> some View {
        form
            .formStyle(.grouped)
            .safeAreaInset(edge: .bottom) {
                if let message = problem ?? issue?.message(model.document.currency) {
                    IssueText(message)
                        .font(.callout)
                        .padding(.horizontal)
                        .padding(.vertical, 10)
                        .frame(maxWidth: .infinity)
                        .background(.bar)
                }
            }
            .navigationTitle(Text(title))
            #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
            #else
                .frame(width: 480, height: height)
            #endif
            .interactiveDismissDisabled()
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(.actionCancel) { dismiss() }
                        .disabled(isSaving)
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(.actionSave, action: save)
                        .disabled(issue != nil || isSaving)
                        .accessibilityIdentifier("entry.save")
                }
            }
    }

    private var issue: DraftIssue? { draft.issue }

    private func save() {
        problem = nil
        let content: BalancedLines
        do {
            content = try draft.content()
        } catch {
            problem = error.message(model.document.currency)
            return
        }
        let (day, description) = (draft.day, draft.description)
        isSaving = true
        Task {
            do throws(AppModel.ChangeError) {
                try await model.saveEntry(
                    editing, day: day, description: description, content: content)
                dismiss()
            } catch {
                problem = error.message(model.document.currency)
            }
            isSaving = false
        }
    }
}
