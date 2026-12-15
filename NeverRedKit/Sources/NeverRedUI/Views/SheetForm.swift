import SwiftUI

/// Parte común de las hojas que guardan algo: aviso, botones y guardado. Si
/// falla, la hoja sigue abierta con lo escrito.
struct SheetForm: ViewModifier {
    let title: LocalizedStringResource
    /// Lo que impide guardar, o `nil` si está listo.
    let issue: DraftIssue?
    /// Alto de la hoja en el Mac. En el iPhone ocupa la pantalla.
    let height: CGFloat
    let save: () async throws(AppModel.ChangeError) -> Void

    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var problem: LocalizedStringResource?
    @State private var isSaving = false

    func body(content form: Content) -> some View {
        form
            .formStyle(.grouped)
            .safeAreaInset(edge: .bottom) {
                if let message = problem ?? issue?.message(model.document.currency) {
                    IssueText(message)
                        .font(.callout)
                        .padding(.horizontal)
                        .padding(.vertical, 10)
                        .frame(maxWidth: .infinity)
                        .background(.bar)
                }
            }
            .navigationTitle(Text(title))
            #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
            #else
                .frame(width: 480, height: height)
            #endif
            .interactiveDismissDisabled()
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(.actionCancel) { dismiss() }
                        .disabled(isSaving)
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(.actionSave, action: submit)
                        .disabled(issue != nil || isSaving)
                        .accessibilityIdentifier("sheet.save")
                }
            }
    }

    private func submit() {
        problem = nil
        isSaving = true
        Task {
            do throws(AppModel.ChangeError) {
                try await save()
                dismiss()
            } catch {
                problem = error.message(model.document.currency)
            }
            isSaving = false
        }
    }
}

extension View {
    /// Aviso de que una acción directa, sin hoja, no se ha podido guardar.
    func failureAlert(_ problem: Binding<LocalizedStringResource?>) -> some View {
        alert(
            Text(.saveFailedTitle),
            isPresented: Binding {
                problem.wrappedValue != nil
            } set: {
                if !$0 { problem.wrappedValue = nil }
            }
        ) {
            Button(.actionOk) {}
        } message: {
            if let text = problem.wrappedValue { Text(text) }
        }
    }
}
