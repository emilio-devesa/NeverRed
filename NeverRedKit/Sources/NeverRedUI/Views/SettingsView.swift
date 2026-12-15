import NeverRedCore
import SwiftUI

/// Ventana de ajustes del Mac.
public struct SettingsView: View {
    private let model: AppModel

    public init(model: AppModel) {
        self.model = model
    }

    public var body: some View {
        if model.phase == .ready {
            SettingsForm().environment(model)
        } else {
            Text(.loadingTitle).padding()
        }
    }
}

struct SettingsForm: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var name = ""
    @State private var currency = CurrencyCode.euro
    @State private var problem: LocalizedStringResource?
    @State private var isSaving = false

    var body: some View {
        Form {
            Section {
                TextField(text: $name) { Text(.welcomeName) }
                CurrencyPicker(selection: $currency)
            } header: {
                Text(.settingsProfile)
            } footer: {
                VStack(alignment: .leading, spacing: 6) {
                    Text(.welcomeCurrencyHelp)
                    if let problem { IssueText(problem) }
                }
            }
        }
        .formStyle(.grouped)
        .navigationTitle(Text(.settingsTitle))
        #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(.actionCancel) { dismiss() }.disabled(isSaving)
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(.actionSave, action: save).disabled(!hasChanges || isSaving)
                }
            }
        #else
            .safeAreaInset(edge: .bottom) {
                Button(.actionSave, action: save)
                .keyboardShortcut(.defaultAction)
                .disabled(!hasChanges || isSaving)
                .padding()
            }
            .frame(width: 440, height: 260)
        #endif
        .onAppear {
            name = model.document.profileName
            currency = model.document.currency
        }
    }

    private var hasChanges: Bool {
        name.trimmed != model.document.profileName || currency != model.document.currency
    }

    private func save() {
        problem = nil
        isSaving = true
        Task {
            do throws(AppModel.ChangeError) {
                try await model.updateProfile(name: name, currency: currency)
                dismiss()
            } catch {
                problem = error.message(currency)
            }
            isSaving = false
        }
    }
}
