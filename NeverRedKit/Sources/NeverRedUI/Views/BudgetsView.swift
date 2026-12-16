import NeverRedCore
import SwiftUI

/// Límite mensual de cada cuenta de gasto y lo gastado este mes.
struct BudgetsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let statuses = model.ledger.budgetStatuses(in: model.today.month)
        List {
            if statuses.isEmpty {
                ContentUnavailableView {
                    Label(.budgetEmpty, systemImage: "gauge.with.needle")
                }
            } else {
                Section {
                    ForEach(statuses, id: \.account.id) { status in
                        BudgetRow(status: status, title: nil)
                    }
                } header: {
                    Text(verbatim: model.today.month.formatted()).secondaryText()
                } footer: {
                    Text(.budgetHelp)
                        .secondaryText()
                }
            }
        }
        .navigationTitle(Text(.budgetTitle))
        #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
        #endif
    }
}

/// Consumo de un presupuesto. Al tocarlo se cambia el límite.
struct BudgetRow: View {
    let status: BudgetStatus
    /// Título de la fila; sin él, el nombre de la cuenta.
    let title: LocalizedStringResource?

    @Environment(AppModel.self) private var model

    var body: some View {
        Button {
            model.navigator.editor = .budget(status.account)
        } label: {
            VStack(alignment: .leading, spacing: 6) {
                AdaptiveRow {
                    if let title {
                        Text(title).font(.headline)
                    } else {
                        Text(verbatim: status.account.name).font(.headline)
                    }
                } trailing: {
                    Text(amounts).monospacedDigit()
                }
                if let percentage = status.usedPercentage {
                    ProgressView(value: Double(percentage), total: 100)
                        .tint(status.level.tint)
                        .accessibilityHidden(true)
                }
                BudgetLevelText(status: status)
                    .font(.subheadline)
                    .secondaryText()
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
        .accessibilityHint(Text(.budgetEdit))
        .accessibilityIdentifier("budget.\(status.account.code)")
    }

    private var amounts: LocalizedStringResource {
        let currency = model.document.currency
        let spent = status.spent.formatted(currency)
        guard let limit = status.limit else { return .budgetSpent(spent: spent) }
        return .budgetSpentOf(spent: spent, limit: limit.formatted(currency))
    }
}

/// Estado con texto y símbolo, para no depender del color.
private struct BudgetLevelText: View {
    let status: BudgetStatus

    @Environment(AppModel.self) private var model

    var body: some View {
        switch status.level {
        case .unlimited:
            Text(.budgetUnlimited)
        case .normal:
            Text(.budgetUsed(percentage: status.usedPercentage ?? 0))
        case .warning:
            Label(
                .budgetUsed(percentage: status.usedPercentage ?? 0),
                systemImage: "exclamationmark.triangle")
        case .exceeded:
            Label(
                .budgetExceeded(amount: status.excess.formatted(model.document.currency)),
                systemImage: "exclamationmark.octagon")
        }
    }
}

extension BudgetStatus.Level {
    fileprivate var tint: Color {
        switch self {
        case .unlimited, .normal: .action
        case .warning: .expenses
        case .exceeded: .danger
        }
    }
}

/// Presupuestos que conviene mirar, en Inicio.
struct BudgetAlerts: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let alerts = model.ledger.budgetAlerts(in: model.today.month)
        if !alerts.isEmpty {
            Section {
                ForEach(alerts, id: \.account.id) { status in
                    BudgetRow(status: status, title: nil)
                }
                Button(.budgetAll) { model.navigator.showBudgets() }
            } header: {
                Text(.budgetAlerts).secondaryText()
            }
        }
    }
}

/// Cambiar o quitar un límite.
struct BudgetForm: View {
    let account: Account
    @State var draft: BudgetDraft

    @Environment(AppModel.self) private var model
    @FocusState private var isAmountFocused: Bool

    var body: some View {
        Form {
            Section {
                AmountField(
                    title: .budgetLimit, text: $draft.amount, currency: model.document.currency
                )
                .focused($isAmountFocused)
                .accessibilityIdentifier("budget.limit")
            } header: {
                Text(verbatim: account.title).secondaryText()
            } footer: {
                Text(.budgetLimitHelp)
                    .secondaryText()
            }
        }
        .modifier(
            SheetForm(title: .budgetEdit, issue: draft.issue, height: 200) {
                () async throws(AppModel.ChangeError) in
                try await model.saveBudget(draft, for: account.id)
            }
        )
        .onAppear { isAmountFocused = true }
    }
}
