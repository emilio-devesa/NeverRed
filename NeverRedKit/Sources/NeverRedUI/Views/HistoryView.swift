import NeverRedCore
import NeverRedStore
import SwiftUI

/// Copias guardadas en el dispositivo, para volver a una o exportarla.
struct HistoryView: View {
    @Environment(AppModel.self) private var model
    @State private var snapshots: [Snapshot]?
    @State private var file: ExportFile?
    @State private var restoring: Snapshot?
    @State private var isConfirming = false
    @State private var isRestored = false
    @State private var problem: LocalizedStringResource?

    var body: some View {
        Group {
            if let snapshots {
                if snapshots.isEmpty {
                    ContentUnavailableView {
                        Label(.historyEmpty, systemImage: "clock.arrow.circlepath")
                    } description: {
                        Text(.historyEmptyHelp)
                            .secondaryText()
                    }
                } else {
                    list(snapshots)
                }
            } else {
                ProgressView { Text(.loadingTitle) }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .navigationTitle(Text(.historyTitle))
        #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
        #endif
        .task { await reload() }
        .modifier(FileSaver(file: $file))
        .confirmationDialog(
            Text(.historyRestoreConfirm(date: restoring?.createdAt.snapshotText ?? "")),
            isPresented: $isConfirming, titleVisibility: .visible, presenting: restoring
        ) { snapshot in
            Button(.historyRestore, role: .destructive) { restore(snapshot) }
            Button(.actionCancel, role: .cancel) {}
        } message: { _ in
            Text(.historyRestoreText)
        }
        .alert(Text(.historyRestored), isPresented: $isRestored) {
            Button(.actionOk) {}
        } message: {
            Text(.historyRestoredText)
        }
        .alert(.historyFailed, isPresenting: $problem)
    }

    private func list(_ snapshots: [Snapshot]) -> some View {
        Form {
            Section {
                ForEach(snapshots) { snapshot in
                    SnapshotGroup(snapshot: snapshot) { document in
                        export(document, from: snapshot)
                    } restore: {
                        restoring = snapshot
                        isConfirming = true
                    }
                }
            } footer: {
                Group {
                    // En el Mac, borrar la app no borra sus datos.
                    #if os(iOS)
                        Text(.historyHelp)
                    #else
                        Text(.historyHelpMac)
                    #endif
                }
                .secondaryText()
            }
        }
        .formStyle(.grouped)
    }

    private func reload() async {
        do throws(AppModel.ChangeError) {
            snapshots = try await model.snapshots()
        } catch {
            snapshots = snapshots ?? []
            problem = error.message(model.document.currency)
        }
    }

    private func restore(_ snapshot: Snapshot) {
        Task {
            do throws(AppModel.ChangeError) {
                try await model.restore(snapshot)
                isRestored = true
            } catch {
                problem = error.message(model.document.currency)
            }
            await reload()
        }
    }

    private func export(_ document: LedgerDocument, from snapshot: Snapshot) {
        Task {
            do {
                file = try await ExportFile.backup(
                    of: document, named: snapshot.createdAt.exportName(in: model.timeZone),
                    isCurrent: false)
            } catch {
                problem = .dataExportFailedText
            }
        }
    }
}

/// Una copia que se despliega para ver lo que contiene.
private struct SnapshotGroup: View {
    let snapshot: Snapshot
    let export: (LedgerDocument) -> Void
    let restore: () -> Void

    @State private var isExpanded = false

    var body: some View {
        DisclosureGroup(isExpanded: $isExpanded) {
            SnapshotDetail(snapshot: snapshot, export: export, restore: restore)
        } label: {
            #if os(iOS)
                SnapshotRow(snapshot: snapshot)
            #else
                // En un formulario del Mac, la fila no responde ni con VoiceOver.
                Button {
                    isExpanded.toggle()
                } label: {
                    SnapshotRow(snapshot: snapshot).contentShape(.rect)
                }
                .buttonStyle(.plain)
            #endif
        }
    }
}

private struct SnapshotRow: View {
    let snapshot: Snapshot

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(verbatim: snapshot.createdAt.snapshotText)
            AdaptiveRow {
                Text(snapshot.reason.name)
            } trailing: {
                Text(verbatim: Int64(snapshot.size).formatted(.byteCount(style: .file)))
            }
            .font(.subheadline)
            .secondaryText()
        }
        .accessibilityElement(children: .combine)
    }
}

/// Contenido de una copia. Se lee al desplegarla, no antes.
private struct SnapshotDetail: View {
    let snapshot: Snapshot
    let export: (LedgerDocument) -> Void
    let restore: () -> Void

    @Environment(AppModel.self) private var model
    @State private var result: Result<LedgerDocument, AppModel.ChangeError>?

    var body: some View {
        Group {
            switch result {
            case nil:
                ProgressView()
            case .success(let document):
                DocumentSummary(document: document)
                Button(.historyRestore, systemImage: "arrow.uturn.backward", action: restore)
                    .accessibilityIdentifier("history.restore")
                Button(.historyExport, systemImage: "square.and.arrow.up") { export(document) }
            case .failure(let error):
                IssueText(error.message(model.document.currency))
            }
        }
        .task {
            do throws(AppModel.ChangeError) {
                result = .success(try await model.document(in: snapshot))
            } catch {
                result = .failure(error)
            }
        }
    }
}

extension Date {
    /// Fecha y hora de una copia, con la hora local del dispositivo.
    fileprivate var snapshotText: String { formatted(date: .long, time: .shortened) }
}

extension Date {
    /// «neverred-copia-2026-12-15-1030», con la hora local.
    func exportName(in timeZone: TimeZone) -> String {
        let style = Date.VerbatimFormatStyle(
            format:
                "\(year: .defaultDigits)-\(month: .twoDigits)-\(day: .twoDigits)-\(hour: .twoDigits(clock: .twentyFourHour, hourCycle: .zeroBased))\(minute: .twoDigits)",
            timeZone: timeZone, calendar: Calendar(identifier: .gregorian))
        return "neverred-copia-" + formatted(style)
    }
}
