import NeverRedCore
import NeverRedStore
import SwiftUI
import UniformTypeIdentifiers

/// Exportar e importar desde cualquier pantalla.
///
/// La pantalla pide una acción en `request`; aquí se muestran los paneles del
/// sistema y lo que sigue.
struct FileActions: ViewModifier {
    @Binding var request: Navigator.FileRequest?

    @Environment(AppModel.self) private var model
    @State private var file: ExportFile?
    @State private var isPicking = false
    @State private var candidate: ImportCandidate?
    @State private var importProblem: LocalizedStringResource?
    @State private var exportProblem: LocalizedStringResource?

    func body(content: Content) -> some View {
        content
            .modifier(FileSaver(file: $file))
            .background {
                // Aparte, porque en la misma vista solo funciona uno de los dos
                // paneles.
                Color.clear
                    .accessibilityHidden(true)
                    .fileImporter(isPresented: $isPicking, allowedContentTypes: [.json]) { result in
                        switch result {
                        case .success(let url): candidate = ImportCandidate(url: url)
                        case .failure: importProblem = ImportError.unreadable.message
                        }
                    }
            }
            .sheet(item: $candidate) { candidate in
                NavigationStack { ImportView(url: candidate.url) }
                    .environment(model)
                    .appColors()
            }
            .alert(.importInvalid, isPresenting: $importProblem)
            .alert(.dataExportFailed, isPresenting: $exportProblem)
            .onChange(of: request) { _, new in
                guard let new else { return }
                request = nil
                switch new {
                case .exportAll: exportAll()
                case .importAll: isPicking = true
                }
            }
    }

    private func exportAll() {
        Task {
            do {
                file = try await ExportFile.backup(
                    of: model.document, named: "neverred-\(model.today.iso)", isCurrent: true)
            } catch {
                exportProblem = .dataExportFailedText
            }
        }
    }
}

private struct ImportCandidate: Identifiable {
    let url: URL
    var id: URL { url }
}

/// Panel del sistema para guardar un archivo ya preparado.
struct FileSaver: ViewModifier {
    @Binding var file: ExportFile?

    @Environment(AppModel.self) private var model
    /// El sistema cierra el panel, y con ello vacía `file`, antes de decir si
    /// se guardó.
    @State private var isFullBackup = false
    @State private var problem: LocalizedStringResource?

    func body(content: Content) -> some View {
        content
            .fileExporter(
                isPresented: Binding {
                    file != nil
                } set: {
                    if !$0 { file = nil }
                },
                document: file, contentTypes: [file?.type ?? .json], defaultFilename: file?.name
            ) { result in
                guard case .success = result else {
                    problem = .dataExportFailedText
                    return
                }
                if isFullBackup { Task { await model.recordExport() } }
            }
            .fileDialogMessage(message)
            .onChange(of: file) { _, new in
                if let new { isFullBackup = new.isFullBackup }
            }
            .alert(.dataExportFailed, isPresenting: $problem)
    }

    /// En el Mac, el aviso también sale en el panel: se puede llegar por el menú.
    private var message: Text? {
        file?.type == .json ? Text(.dataExportWarning) : nil
    }
}

extension View {
    /// Aviso con un botón. Se cierra dejando el texto a `nil`.
    func alert(
        _ title: LocalizedStringResource, isPresenting text: Binding<LocalizedStringResource?>
    ) -> some View {
        alert(
            Text(title),
            isPresented: Binding {
                text.wrappedValue != nil
            } set: {
                if !$0 { text.wrappedValue = nil }
            }
        ) {
            Button(.actionOk) {}
        } message: {
            if let text = text.wrappedValue { Text(text) }
        }
    }
}
