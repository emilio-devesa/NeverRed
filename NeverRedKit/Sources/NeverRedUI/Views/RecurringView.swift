import NeverRedCore
import SwiftUI

/// Acceso a los recurrentes desde el diario, con los pendientes a la vista.
struct RecurringLink: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        NavigationLink(value: Navigator.Route.recurring) {
            AdaptiveRow {
                Text(.recurringTitle)
            } trailing: {
                let pending = model.ledger.pendingTemplates(in: model.today.month).count
                if pending > 0 {
                    Text(.recurringPending(count: pending)).secondaryText()
                }
            }
        }
        .accessibilityIdentifier("journal.recurring")
    }
}

/// Plantillas que crean un asiento cada mes.
struct RecurringView: View {
    @Environment(AppModel.self) private var model
    @State private var generated: Int?
    @State private var problem: LocalizedStringResource?

    var body: some View {
        let templates = model.ledger.templates
        List {
            if templates.isEmpty {
                ContentUnavailableView {
                    Label(.recurringEmpty, systemImage: "repeat")
                } description: {
                    Text(.recurringEmptyHelp)
                        .secondaryText()
                }
            } else {
                Section {
                    if model.ledger.pendingTemplates(in: model.today.month).isEmpty {
                        Label(.recurringNothing, systemImage: "checkmark.circle")
                    } else {
                        Button(
                            .recurringGenerate, systemImage: "calendar.badge.plus",
                            action: generate
                        )
                        .accessibilityIdentifier("recurring.generate")
                    }
                } header: {
                    Text(verbatim: model.today.month.formatted()).secondaryText()
                } footer: {
                    Text(.recurringGenerateHelp)
                        .secondaryText()
                }
                Section {
                    ForEach(templates) { template in
                        TemplateRow(template: template, problem: $problem)
                    }
                }
            }
        }
        .navigationTitle(Text(.recurringTitle))
        #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
        #endif
        .alert(
            Text(.recurringTitle),
            isPresented: Binding {
                generated != nil
            } set: {
                if !$0 { generated = nil }
            }
        ) {
            Button(.actionOk) {}
        } message: {
            if let generated { Text(.recurringGenerated(count: generated)) }
        }
        .failureAlert($problem)
    }

    private func generate() {
        Task {
            do throws(AppModel.ChangeError) {
                generated = try await model.generateRecurring()
            } catch {
                problem = error.message(model.document.currency)
            }
        }
    }
}

private struct TemplateRow: View {
    let template: RecurringTemplate
    @Binding var problem: LocalizedStringResource?

    @Environment(AppModel.self) private var model
    @State private var isConfirming = false

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            AdaptiveRow {
                Text(verbatim: template.description).font(.headline)
            } trailing: {
                AmountText(template.total).font(.headline)
            }
            AdaptiveRow {
                Text(.recurringDay(day: template.dayOfMonth))
            } trailing: {
                Text(status)
            }
            .font(.subheadline)
            .secondaryText()
        }
        .accessibilityElement(children: .combine)
        .contextMenu { removeButton }
        .swipeActions(edge: .trailing, allowsFullSwipe: false) { removeButton }
        .confirmationDialog(
            Text(.recurringRemoveConfirm), isPresented: $isConfirming, titleVisibility: .visible
        ) {
            Button(.recurringRemove, role: .destructive, action: remove)
            Button(.actionCancel, role: .cancel) {}
        } message: {
            Text(.recurringRemoveText(description: template.description))
        }
    }

    private var status: LocalizedStringResource {
        guard !template.isPending(in: model.today.month), let month = template.lastGenerated else {
            return .recurringStatusPending
        }
        return .recurringStatusDone(month: month.formatted())
    }

    // Sin `role: .destructive`: quitaría la fila antes de confirmar.
    private var removeButton: some View {
        Button(.recurringRemove, systemImage: "trash") { isConfirming = true }
            .tint(.dangerFill)
    }

    private func remove() {
        Task {
            do throws(AppModel.ChangeError) {
                try await model.removeTemplate(template.id)
            } catch {
                problem = error.message(model.document.currency)
            }
        }
    }
}
