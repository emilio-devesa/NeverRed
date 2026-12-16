import NeverRedCore
import SwiftUI

/// Primer uso: perfil, divisa y saldos de partida.
struct WelcomeView: View {
    @Environment(AppModel.self) private var model
    @State private var draft = WelcomeDraft()
    @State private var problem: LocalizedStringResource?
    @State private var isSaving = false
    @State private var fileRequest: Navigator.FileRequest?

    var body: some View {
        Form {
            Section {
                VStack(alignment: .leading, spacing: 8) {
                    Text(.welcomeTitle)
                        .font(.title.bold())
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityAddTraits(.isHeader)
                    Text(.welcomeHelp)
                        .secondaryText()
                }
            }
            Section {
                NamedField(title: .welcomeName, text: $draft.name, identifier: "welcome.name")
                CurrencyPicker(selection: $draft.currency)
            } footer: {
                Text(.welcomeCurrencyHelp)
                    .secondaryText()
            }
            Section {
                AmountField(title: .welcomeCash, text: $draft.cash, currency: draft.currency)
                    .accessibilityIdentifier("welcome.cash")
                AmountField(title: .welcomeBank, text: $draft.bank, currency: draft.currency)
                    .accessibilityIdentifier("welcome.bank")
                AmountField(title: .welcomeDebt, text: $draft.debt, currency: draft.currency)
                    .accessibilityIdentifier("welcome.debt")
            } footer: {
                Text(.welcomeDebtHelp)
                    .secondaryText()
            }
            Section {
                Button(.welcomeStart) { start(draft) }
                    .fontWeight(.semibold)
                    .accessibilityIdentifier("welcome.start")
                Button(.welcomeSkip) {
                    start(WelcomeDraft(name: draft.name, currency: draft.currency))
                }
                .accessibilityIdentifier("welcome.skip")
            } footer: {
                if let problem { IssueText(problem).secondaryText() }
            }
            .disabled(isSaving)
            Section {
                Button(.welcomeImport, systemImage: "square.and.arrow.down") {
                    fileRequest = .importAll
                }
                .accessibilityIdentifier("welcome.import")
            } footer: {
                Text(.welcomeImportHelp)
                    .secondaryText()
            }
            .disabled(isSaving)
        }
        .formStyle(.grouped)
        .modifier(FileActions(request: $fileRequest))
    }

    private func start(_ draft: WelcomeDraft) {
        problem = nil
        do {
            let document = try draft.document(
                on: model.today, openingDescription: String(localized: .welcomeOpening))
            isSaving = true
            Task {
                do throws(AppModel.ChangeError) {
                    try await model.begin(with: document)
                } catch {
                    problem = error.message(draft.currency)
                }
                isSaving = false
            }
        } catch {
            problem = error.message(draft.currency)
        }
    }
}
