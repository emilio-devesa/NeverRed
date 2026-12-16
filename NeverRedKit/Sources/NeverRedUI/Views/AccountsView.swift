import NeverRedCore
import SwiftUI

/// Plan de cuentas por familias, con el saldo de cada cuenta.
struct AccountsView: View {
    @Environment(AppModel.self) private var model
    @State private var isConfirmingBasePlan = false
    @State private var addedBaseAccounts: Int?
    @State private var problem: LocalizedStringResource?

    var body: some View {
        let totals = model.ledger.accountTotals()
        let archived = model.ledger.accounts.filter(\.isArchived)
        List {
            Section {
                NavigationLink(value: Navigator.Route.budgets) {
                    Label(.budgetTitle, systemImage: "gauge.with.needle")
                }
                .accessibilityIdentifier("accounts.budgets")
            }
            ForEach(AccountType.allCases, id: \.self) { type in
                section(type, totals: totals)
            }
            if !archived.isEmpty {
                Section {
                    rows(archived, totals: totals)
                } header: {
                    Text(.accountsArchived).secondaryText()
                } footer: {
                    Text(.accountsArchivedHelp)
                        .secondaryText()
                }
            }
            Section {
                Button(.accountsBasePlan) { isConfirmingBasePlan = true }
            }
        }
        .navigationTitle(Text(.sectionAccounts))
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button(.accountNew, systemImage: "plus") { model.navigator.editor = .newAccount }
                    .accessibilityIdentifier("accounts.add")
            }
        }
        .confirmationDialog(
            Text(.accountsBasePlanConfirm), isPresented: $isConfirmingBasePlan,
            titleVisibility: .visible
        ) {
            Button(.accountsBasePlanAdd, action: addBasePlan)
            Button(.actionCancel, role: .cancel) {}
        } message: {
            Text(.accountsBasePlanText)
        }
        .alert(
            Text(.accountsBasePlan),
            isPresented: Binding {
                addedBaseAccounts != nil
            } set: {
                if !$0 { addedBaseAccounts = nil }
            }
        ) {
            Button(.actionOk) {}
        } message: {
            if let count = addedBaseAccounts {
                Text(count == 0 ? .accountsBasePlanNone : .accountsBasePlanAdded(count: count))
            }
        }
        .failureAlert($problem)
    }

    private func section(
        _ type: AccountType, totals: [Account.ID: AccountTotals]
    ) -> some View {
        let accounts = model.ledger.accounts.filter { $0.type == type && !$0.isArchived }
        return Section {
            if accounts.isEmpty {
                Text(.accountsEmpty).secondaryText()
            } else {
                rows(accounts, totals: totals)
            }
        } header: {
            Text(type.name).secondaryText()
        } footer: {
            Text(type.help)
                .secondaryText()
        }
    }

    private func rows(
        _ accounts: [Account], totals: [Account.ID: AccountTotals]
    ) -> some View {
        ForEach(accounts) { account in
            NavigationLink(value: Navigator.Route.account(account.id)) {
                AdaptiveRow {
                    VStack(alignment: .leading) {
                        Text(verbatim: account.name)
                        if !account.code.isEmpty {
                            Text(verbatim: account.code)
                                .font(.caption)
                                .secondaryText()
                        }
                    }
                } trailing: {
                    AmountText(totals[account.id]?.balance(for: account.type) ?? .zero)
                }
            }
        }
    }

    private func addBasePlan() {
        Task {
            do throws(AppModel.ChangeError) {
                addedBaseAccounts = try await model.addMissingBaseAccounts()
            } catch {
                problem = error.message(model.document.currency)
            }
        }
    }
}

extension AccountType {
    var name: LocalizedStringResource {
        switch self {
        case .asset: .typeAsset
        case .liability: .typeLiability
        case .equity: .typeEquity
        case .income: .typeIncome
        case .expense: .typeExpense
        }
    }

    var help: LocalizedStringResource {
        switch self {
        case .asset: .typeAssetHelp
        case .liability: .typeLiabilityHelp
        case .equity: .typeEquityHelp
        case .income: .typeIncomeHelp
        case .expense: .typeExpenseHelp
        }
    }

    /// Por qué lado aumenta.
    var nature: LocalizedStringResource {
        normalSide == .debit ? .accountNatureDebit : .accountNatureCredit
    }
}

/// Crear o cambiar una cuenta.
struct AccountForm: View {
    @State var draft: AccountDraft
    let editing: Account?

    @Environment(AppModel.self) private var model

    var body: some View {
        Form {
            Section {
                NamedField(
                    title: .accountName, text: $draft.name, identifier: "account.name",
                    example: .accountNameExample
                )
                NamedField(
                    title: .accountCode, text: $draft.code, identifier: "account.code",
                    example: .accountCodeExample
                )
                Picker(selection: $draft.type) {
                    ForEach(AccountType.allCases, id: \.self) { type in
                        Text(type.name).tag(type)
                    }
                } label: {
                    Text(.accountType)
                }
            } footer: {
                VStack(alignment: .leading, spacing: 6) {
                    Text(draft.type.help)
                    if isChangingUsedAccount {
                        IssueText(.accountTypeWarning)
                    }
                    if isLosingBudget {
                        IssueText(.accountTypeBudget)
                    }
                }
                .secondaryText()
            }
        }
        .modifier(
            SheetForm(
                title: editing == nil ? .accountNew : .accountEdit, issue: draft.issue, height: 280
            ) { () async throws(AppModel.ChangeError) in
                try await model.saveAccount(draft, replacing: editing?.id)
            }
        )
    }

    private var isChangingType: Bool { editing.map { $0.type != draft.type } ?? false }

    private var isChangingUsedAccount: Bool {
        isChangingType && editing.map { model.ledger.isInUse($0.id) } == true
    }

    private var isLosingBudget: Bool {
        isChangingType && editing.map { model.ledger.budgets[$0.id] != nil } == true
    }
}
