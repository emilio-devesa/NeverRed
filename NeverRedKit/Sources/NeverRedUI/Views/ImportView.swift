import NeverRedCore
import NeverRedStore
import SwiftUI

/// Comprueba un archivo, enseña lo que contiene y lo importa si se confirma.
struct ImportView: View {
    let url: URL

    private enum Stage {
        case reading
        case rejected(ImportError)
        case ready(ImportedDocument)
        case done
    }

    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var stage = Stage.reading
    @State private var problem: LocalizedStringResource?
    @State private var isSaving = false

    var body: some View {
        Group {
            switch stage {
            case .reading:
                ProgressView { Text(.importReading) }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            case .rejected(let error):
                ContentUnavailableView {
                    Label(.importInvalid, systemImage: "doc.badge.ellipsis")
                } description: {
                    Group {
                        Text(error.message).accessibilityIdentifier("import.error")
                        Text(.importUntouched)
                    }
                    .secondaryText()
                }
            case .ready(let imported):
                preview(imported)
            case .done:
                ContentUnavailableView {
                    Label(.importDone, systemImage: "checkmark.circle")
                } description: {
                    Text(.importDoneText)
                        .secondaryText()
                }
            }
        }
        .navigationTitle(Text(.importTitle))
        #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
        #else
            .frame(width: 480, height: 460)
        #endif
        .interactiveDismissDisabled(isSaving)
        .toolbar { buttons }
        .task {
            guard case .reading = stage else { return }
            do throws(ImportError) {
                stage = .ready(try await ExportCoder.read(from: url))
            } catch {
                stage = .rejected(error)
            }
        }
    }

    private func preview(_ imported: ImportedDocument) -> some View {
        Form {
            Section {
                DocumentSummary(document: imported.document)
            } header: {
                Text(.importContent).secondaryText()
            } footer: {
                VStack(alignment: .leading, spacing: 6) {
                    Text(model.phase == .ready ? .importReplace : .importFirstHelp)
                    if let problem { IssueText(problem) }
                }
                .secondaryText()
            }
            if imported.droppedBudgets > 0 || imported.numberedEntries > 0 {
                Section {
                    if imported.droppedBudgets > 0 {
                        Text(.importWarningBudgets(count: imported.droppedBudgets))
                    }
                    if imported.numberedEntries > 0 {
                        Text(.importWarningNumbers(count: imported.numberedEntries))
                    }
                } header: {
                    Text(.importWarnings).secondaryText()
                }
            }
        }
        .formStyle(.grouped)
    }

    @ToolbarContentBuilder
    private var buttons: some ToolbarContent {
        switch stage {
        case .reading, .rejected:
            ToolbarItem(placement: .cancellationAction) {
                Button(.actionCancel) { dismiss() }
            }
        case .ready(let imported):
            ToolbarItem(placement: .cancellationAction) {
                Button(.actionCancel) { dismiss() }.disabled(isSaving)
            }
            ToolbarItem(placement: .confirmationAction) {
                Button(model.phase == .ready ? .importConfirm : .importConfirmFirst) {
                    save(imported)
                }
                .disabled(isSaving)
                .accessibilityIdentifier("import.confirm")
            }
        case .done:
            ToolbarItem(placement: .confirmationAction) {
                Button(.actionOk) { dismiss() }.accessibilityIdentifier("import.done")
            }
        }
    }

    private func save(_ imported: ImportedDocument) {
        problem = nil
        isSaving = true
        Task {
            do throws(AppModel.ChangeError) {
                // Al empezar, la bienvenida se cierra y con ella esta hoja.
                try await model.accept(imported)
                stage = .done
            } catch {
                problem = error.message(imported.document.currency)
            }
            isSaving = false
        }
    }
}

/// Lo que permite reconocer una contabilidad de un vistazo.
struct DocumentSummary: View {
    let document: LedgerDocument

    var body: some View {
        let ledger = document.ledger
        row(.importAccounts, ledger.accounts.count.formatted())
        row(.importEntries, ledger.entries.count.formatted())
        if let first = ledger.entries.first, let last = ledger.entries.last {
            row(.importFirst, first.day.formatted())
            row(.importLast, last.day.formatted())
        }
        row(.importCurrency, document.currency.value)
        row(.importNetWorth, ledger.typeTotals().netWorth.formatted(document.currency))
    }

    private func row(_ title: LocalizedStringResource, _ value: String) -> some View {
        AdaptiveRow {
            Text(title)
        } trailing: {
            Text(verbatim: value).monospacedDigit().secondaryText()
        }
        .accessibilityElement(children: .combine)
    }
}
