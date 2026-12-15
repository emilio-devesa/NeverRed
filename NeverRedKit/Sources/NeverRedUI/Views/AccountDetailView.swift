import NeverRedCore
import SwiftUI

/// Mayor de una cuenta: saldo y movimientos, de todo el libro o de un mes.
struct AccountDetailView: View {
    let id: Account.ID

    @Environment(AppModel.self) private var model
    /// `nil` muestra todo el libro.
    @State private var month: CalendarMonth?
    @State private var query = ""
    @State private var isConfirmingRemoval = false
    @State private var problem: LocalizedStringResource?

    var body: some View {
        if let account = model.ledger.account(id),
            let ledger = model.ledger.accountLedger(for: id, in: month)
        {
            List {
                summary(account, ledger)
                if account.type == .expense, !account.isArchived,
                    let status = model.ledger.budgetStatuses(in: model.today.month)
                        .first(where: { $0.account.id == id })
                {
                    Section {
                        BudgetRow(status: status, title: .budgetMonth)
                    }
                }
                period(ledger)
                movements(ledger)
            }
            .searchable(text: $query, prompt: Text(.accountSearch))
            .navigationTitle(Text(verbatim: account.name))
            #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .primaryAction) { actions(account) }
            }
            .confirmationDialog(
                Text(.accountDeleteConfirm), isPresented: $isConfirmingRemoval,
                titleVisibility: .visible
            ) {
                Button(.actionDelete, role: .destructive, action: remove)
                Button(.actionCancel, role: .cancel) {}
            } message: {
                Text(.accountDeleteText(name: account.title))
            }
            .failureAlert($problem)
        }
    }

    private func summary(_ account: Account, _ ledger: AccountLedger) -> some View {
        Section {
            AdaptiveRow {
                Text(month == nil ? .accountBalance : .accountClosing)
            } trailing: {
                AmountText(ledger.closing).font(.title3.bold())
            }
            .accessibilityElement(children: .combine)
            if !account.code.isEmpty {
                LabeledContent {
                    Text(verbatim: account.code)
                } label: {
                    Text(.accountCode)
                }
            }
            LabeledContent {
                Text(account.type.name)
            } label: {
                Text(.accountType)
            }
        } footer: {
            VStack(alignment: .leading, spacing: 6) {
                Text(account.type.nature)
                if account.isArchived {
                    Label(.accountArchived, systemImage: "archivebox")
                }
            }
        }
    }

    private func period(_ ledger: AccountLedger) -> some View {
        Section {
            Picker(selection: isMonthly) {
                Text(.accountAll).tag(false)
                Text(.accountMonthly).tag(true)
            } label: {
                Text(.accountPeriod)
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            if let month {
                MonthBar(
                    month: Binding {
                        month
                    } set: {
                        self.month = $0
                    }, today: model.today.month,
                    months: JournalFilter.months(in: model.ledger, today: model.today))
                AdaptiveRow {
                    Text(.accountOpening)
                } trailing: {
                    AmountText(ledger.opening)
                }
                .accessibilityElement(children: .combine)
            }
        }
    }

    @ViewBuilder
    private func movements(_ ledger: AccountLedger) -> some View {
        let items = ledger.items(matching: query)
        if items.isEmpty {
            ContentUnavailableView {
                Label(
                    query.hasText ? .journalNoResults : .accountEmpty,
                    systemImage: query.hasText ? "magnifyingglass" : "list.bullet.rectangle")
            }
        } else {
            Section {
                ForEach(items) { item in
                    MovementRow(movement: item.movement)
                        .modifier(EntryActions(entry: item.movement.entry))
                }
            } header: {
                Text(.accountMovements(count: items.count))
            }
        }
    }

    private func actions(_ account: Account) -> some View {
        Menu {
            Button(.accountEdit, systemImage: "pencil") {
                model.navigator.editor = .account(account)
            }
            if account.isArchived {
                Button(.accountRestore, systemImage: "tray.and.arrow.up", action: restore)
            } else if model.ledger.isInUse(id) {
                // Se puede recuperar: no hace falta confirmar.
                Button(.accountArchive, systemImage: "archivebox", action: remove)
            }
            if !model.ledger.isInUse(id) {
                Button(.accountDelete, systemImage: "trash", role: .destructive) {
                    isConfirmingRemoval = true
                }
            }
        } label: {
            Label(.accountActions, systemImage: "ellipsis.circle")
        }
        .accessibilityIdentifier("account.actions")
    }

    private var isMonthly: Binding<Bool> {
        Binding {
            month != nil
        } set: {
            month = $0 ? model.today.month : nil
        }
    }

    private func remove() {
        perform { () async throws(AppModel.ChangeError) in try await model.removeAccount(id) }
    }

    private func restore() {
        perform { () async throws(AppModel.ChangeError) in try await model.restoreAccount(id) }
    }

    private func perform(_ action: @escaping () async throws(AppModel.ChangeError) -> Void) {
        Task {
            do throws(AppModel.ChangeError) {
                try await action()
            } catch {
                problem = error.message(model.document.currency)
            }
        }
    }
}

/// Un movimiento con el saldo que deja. Al tocarlo se edita su asiento.
private struct MovementRow: View {
    let movement: AccountLedger.Movement

    @Environment(AppModel.self) private var model

    var body: some View {
        Button {
            model.navigator.editor = .edit(movement.entry)
        } label: {
            VStack(alignment: .leading, spacing: 4) {
                AdaptiveRow {
                    Text(verbatim: movement.entry.description).font(.headline)
                } trailing: {
                    HStack(spacing: 6) {
                        Text(movement.line.side == .debit ? .entryDebit : .entryCredit)
                            .foregroundStyle(.secondary)
                        AmountText(movement.line.amount)
                    }
                }
                AdaptiveRow {
                    Text(verbatim: movement.entry.day.formatted())
                } trailing: {
                    Text(
                        .accountRunning(
                            amount: movement.balance.formatted(model.document.currency))
                    )
                    .monospacedDigit()
                }
                .font(.subheadline)
                .foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
        .accessibilityHint(Text(.actionEdit))
    }
}
