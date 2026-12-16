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
            SettingsForm().environment(model).appColors()
        } else {
            Text(.settingsUnavailable).padding()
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
    @State private var fileRequest: Navigator.FileRequest?

    var body: some View {
        Form {
            Section {
                NamedField(title: .welcomeName, text: $name, identifier: "settings.name")
                CurrencyPicker(selection: $currency)
            } header: {
                Text(.settingsProfile).secondaryText()
            } footer: {
                VStack(alignment: .leading, spacing: 6) {
                    Text(.welcomeCurrencyHelp)
                    if let problem { IssueText(problem) }
                }
                .secondaryText()
            }
            DataSection(fileRequest: $fileRequest)
            LockSection()
            TelemetrySection()
            EraseSection(fileRequest: $fileRequest)
        }
        .modifier(FileActions(request: $fileRequest))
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
            .frame(width: 480, height: 560)
        #endif
        .onAppear(perform: load)
        // Importar o restaurar cambia el perfil con los ajustes abiertos.
        .onChange(of: [model.document.profileName, model.document.currency.value], load)
    }

    private func load() {
        name = model.document.profileName
        currency = model.document.currency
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

/// Exportar, importar e historial.
private struct DataSection: View {
    @Binding var fileRequest: Navigator.FileRequest?

    @Environment(AppModel.self) private var model
    #if os(macOS)
        @State private var isShowingHistory = false
    #endif

    var body: some View {
        Section {
            Button(.dataExport, systemImage: "square.and.arrow.up") { fileRequest = .exportAll }
                .accessibilityIdentifier("data.export")
            Button(.dataImport, systemImage: "square.and.arrow.down") { fileRequest = .importAll }
                .accessibilityIdentifier("data.import")
            #if os(iOS)
                NavigationLink {
                    HistoryView()
                } label: {
                    Label(.historyTitle, systemImage: "clock.arrow.circlepath")
                }
                .accessibilityIdentifier("data.history")
            #else
                Button(.historyTitle, systemImage: "clock.arrow.circlepath") {
                    isShowingHistory = true
                }
                .sheet(isPresented: $isShowingHistory) {
                    NavigationStack {
                        HistoryView()
                            .frame(width: 480, height: 400)
                            .toolbar {
                                ToolbarItem(placement: .confirmationAction) {
                                    Button(.actionOk) { isShowingHistory = false }
                                }
                            }
                    }
                    .environment(model)
                    .appColors()
                }
            #endif
        } header: {
            Text(.dataTitle).secondaryText()
        } footer: {
            VStack(alignment: .leading, spacing: 6) {
                Text(.dataExportWarning)
                if let date = model.lastExport {
                    Text(.dataExportLast(date: date.formatted(date: .long, time: .omitted)))
                } else {
                    Text(.dataExportNever)
                }
            }
            .secondaryText()
        }
    }
}

/// Borrar todo, con dos confirmaciones.
private struct EraseSection: View {
    @Binding var fileRequest: Navigator.FileRequest?

    @Environment(AppModel.self) private var model
    @State private var isConfirming = false
    @State private var isConfirmingAgain = false
    @State private var problem: LocalizedStringResource?

    var body: some View {
        Section {
            Button(.eraseCommand, role: .destructive) { isConfirming = true }
                .foregroundStyle(Color.danger)
                .accessibilityIdentifier("data.erase")
                .confirmationDialog(
                    Text(.eraseConfirm), isPresented: $isConfirming, titleVisibility: .visible
                ) {
                    Button(.eraseExportFirst) { fileRequest = .exportAll }
                    Button(.actionContinue, role: .destructive) { isConfirmingAgain = true }
                    Button(.actionCancel, role: .cancel) {}
                } message: {
                    Text(.eraseText)
                }
                .alert(Text(.eraseFinal), isPresented: $isConfirmingAgain) {
                    Button(.eraseNow, role: .destructive, action: erase)
                    Button(.actionCancel, role: .cancel) {}
                } message: {
                    Text(.eraseFinalText)
                }
        }
        .alert(.eraseTitle, isPresenting: $problem)
    }

    private func erase() {
        Task {
            do throws(AppModel.ChangeError) {
                try await model.eraseAll()
            } catch {
                problem = .eraseFailed
            }
        }
    }
}
