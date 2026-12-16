import NeverRedCore
import SwiftUI

/// Hoja para crear o cambiar un asiento, una cuenta o un presupuesto.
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
        case .newAccount:
            AccountForm(draft: AccountDraft(), editing: nil)
        case .account(let account):
            AccountForm(draft: AccountDraft(account), editing: account)
        case .budget(let account):
            BudgetForm(
                account: account,
                draft: BudgetDraft(
                    amount: model.ledger.budgets[account.id]?
                        .inputText(separator: locale.amountSeparator) ?? ""))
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
                NamedField(
                    title: .entryDescription, text: $draft.description,
                    identifier: "entry.description",
                    example: .entryDescriptionExample
                )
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
        .modifier(
            SheetForm(title: draft.kind.title, issue: draft.issue, height: 300) {
                () async throws(AppModel.ChangeError) in
                try await model.save(draft, replacing: nil)
            }
        )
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
                NamedField(
                    title: .entryDescription, text: $draft.description,
                    identifier: "entry.description",
                    example: .entryDescriptionExample
                )
            }
            ForEach($draft.lines) { $line in
                Section {
                    LineFields(line: $line) {
                        draft.lines.removeAll { $0.id == line.id }
                    }
                } header: {
                    Text(.entryLine(number: position(of: line))).secondaryText()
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
                Text(.entryTotals).secondaryText()
            }
        }
        .modifier(
            SheetForm(title: title, issue: draft.issue, height: 460) {
                () async throws(AppModel.ChangeError) in
                try await model.save(draft, replacing: editing)
            }
        )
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
            .foregroundStyle(Color.danger)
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
                .secondaryText()
        } label: {
            Text(title)
        }
    }
}
