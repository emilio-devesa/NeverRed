import NeverRedCore
import SwiftUI

/// Un asiento con sus líneas. Al tocarlo se edita.
struct EntryRow: View {
    let entry: Entry

    @Environment(AppModel.self) private var model

    var body: some View {
        Button {
            model.navigator.editor = .edit(entry)
        } label: {
            VStack(alignment: .leading, spacing: 4) {
                AdaptiveRow {
                    Text(verbatim: entry.description).font(.headline)
                } trailing: {
                    Text(verbatim: entry.total.formatted(currency))
                        .font(.headline)
                        .monospacedDigit()
                }
                Text(verbatim: entry.day.formatted())
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                ForEach(entry.lines.indices, id: \.self) { index in
                    LineRow(line: entry.lines[index])
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
        .accessibilityHint(Text(.actionEdit))
    }

    private var currency: CurrencyCode { model.document.currency }
}

private struct LineRow: View {
    let line: EntryLine

    @Environment(AppModel.self) private var model

    var body: some View {
        AdaptiveRow {
            Text(verbatim: model.ledger.account(line.account)?.name ?? "")
        } trailing: {
            HStack(spacing: 6) {
                Text(line.side == .debit ? .entryDebit : .entryCredit)
                    .foregroundStyle(.secondary)
                Text(verbatim: line.amount.formatted(model.document.currency))
                    .monospacedDigit()
            }
        }
        .font(.subheadline)
    }
}

/// Acciones de un asiento y confirmación para borrarlo.
struct EntryActions: ViewModifier {
    let entry: Entry

    @Environment(AppModel.self) private var model
    @State private var isConfirming = false
    @State private var problem: LocalizedStringResource?
    @State private var template: RecurringTemplate?
    @State private var isShowingTemplate = false

    func body(content: Content) -> some View {
        content
            .contextMenu {
                Button(.actionEdit, systemImage: "pencil") {
                    model.navigator.editor = .edit(entry)
                }
                Button(.actionDuplicate, systemImage: "plus.square.on.square", action: duplicate)
                Button(.actionRepeat, systemImage: "repeat", action: repeatMonthly)
                Divider()
                deleteButton
            }
            .swipeActions(edge: .trailing, allowsFullSwipe: false) {
                deleteButton
                Button(.actionDuplicate, systemImage: "plus.square.on.square", action: duplicate)
                Button(.actionRepeat, systemImage: "repeat", action: repeatMonthly)
                    .tint(.indigo)
            }
            .confirmationDialog(
                Text(.entryDeleteConfirm), isPresented: $isConfirming, titleVisibility: .visible
            ) {
                Button(.actionDelete, role: .destructive, action: delete)
                Button(.actionCancel, role: .cancel) {}
            } message: {
                Text(
                    .entryDeleteText(
                        description: entry.description,
                        amount: entry.total.formatted(model.document.currency)))
            }
            .failureAlert($problem)
            .alert(
                Text(.recurringAdded), isPresented: $isShowingTemplate, presenting: template
            ) { _ in
                Button(.actionOk) {}
            } message: { template in
                Text(.recurringAddedText(day: template.dayOfMonth))
            }
    }

    // Sin `role: .destructive`: en una lista quitaría la fila antes de confirmar.
    private var deleteButton: some View {
        Button(.actionDelete, systemImage: "trash") { isConfirming = true }
            .tint(.red)
    }

    private func duplicate() {
        model.navigator.editor = .duplicate(entry)
    }

    private func repeatMonthly() {
        Task {
            do throws(AppModel.ChangeError) {
                template = try await model.repeatMonthly(entry.id)
                isShowingTemplate = true
            } catch {
                problem = error.message(model.document.currency)
            }
        }
    }

    private func delete() {
        Task {
            do throws(AppModel.ChangeError) {
                try await model.removeEntry(entry.id)
            } catch {
                problem = error.message(model.document.currency)
            }
        }
    }
}
