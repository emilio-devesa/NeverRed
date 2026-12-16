import NeverRedCore
import SwiftUI

/// Resumen de la situación actual y accesos para apuntar.
struct HomeView: View {
    @Environment(AppModel.self) private var model
    #if os(iOS)
        @State private var isShowingSettings = false
    #endif

    private static let recentCount = 5

    var body: some View {
        List {
            Section { QuickButtons() }
            Section { figures }
            BudgetAlerts()
            BackupReminder()
            FlowSection()
            Section {
                EquationView(totals: model.ledger.typeTotals())
            } header: {
                Text(.homeEquation).secondaryText()
            }
            Section {
                recentEntries
            } header: {
                Text(.homeRecent).secondaryText()
            }
            Section {
                DisclosureGroup {
                    Text(.homeHow1)
                    Text(.homeHow2)
                    Text(.homeHow3)
                } label: {
                    Text(.homeHow)
                }
            }
        }
        .navigationTitle(Text(greeting))
        .toolbar {
            #if os(iOS)
                ToolbarItem(placement: .primaryAction) {
                    Button(.settingsTitle, systemImage: "gearshape") { isShowingSettings = true }
                }
            #endif
        }
        #if os(iOS)
            .sheet(isPresented: $isShowingSettings) {
                NavigationStack { SettingsForm() }.environment(model).appColors()
            }
        #endif
    }

    private var greeting: LocalizedStringResource {
        let name = model.document.profileName
        return name.hasText ? .homeGreeting(name: name) : .homeGreetingAnonymous
    }

    @ViewBuilder
    private var figures: some View {
        let totals = model.ledger.typeTotals()
        let month = model.ledger.typeTotals(in: model.today.month)
        FigureRow(title: .homeNetWorth, help: .homeNetWorthHelp, amount: totals.netWorth)
        FigureRow(title: .homeAssets, help: .homeAssetsHelp, amount: totals[.asset])
        FigureRow(title: .homeLiabilities, help: .homeLiabilitiesHelp, amount: totals[.liability])
        FigureRow(title: .homeResult, help: .homeResultHelp, amount: month.result)
    }

    @ViewBuilder
    private var recentEntries: some View {
        let entries = model.ledger.entries.suffix(Self.recentCount).reversed()
        if entries.isEmpty {
            Text(.homeRecentEmpty).secondaryText()
        } else {
            ForEach(Array(entries)) { entry in
                EntryRow(entry: entry).modifier(EntryActions(entry: entry))
            }
            Button(.homeRecentAll) { model.navigator.section = .journal }
        }
    }
}

/// Recuerda exportar cuando hace mucho de la última vez.
private struct BackupReminder: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        if model.isExportDue {
            Section {
                VStack(alignment: .leading, spacing: 4) {
                    if let days = model.daysSinceExport {
                        Text(.backupDays(count: days))
                    } else {
                        Text(.dataExportNever)
                    }
                    Text(.backupDevice).font(.subheadline).secondaryText()
                }
                Button(.dataExport, systemImage: "square.and.arrow.up") {
                    model.navigator.fileRequest = .exportAll
                }
                .accessibilityIdentifier("home.export")
            } header: {
                Text(.backupTitle).secondaryText()
            }
        }
    }
}

private struct QuickButtons: View {
    @Environment(AppModel.self) private var model
    @ScaledMetric private var minimumWidth = 130.0

    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: minimumWidth))], spacing: 10) {
            ForEach(QuickEntryDraft.Kind.allCases, id: \.self) { kind in
                button(kind.name, image: kind.image, editor: .quick(kind))
            }
            button(.quickFull, image: "square.and.pencil", editor: .new)
        }
    }

    private func button(
        _ title: LocalizedStringResource, image: String, editor: Navigator.Editor
    ) -> some View {
        Button {
            model.navigator.editor = editor
        } label: {
            VStack(spacing: 4) {
                Image(systemName: image)
                    .accessibilityHidden(true)
                Text(title)
            }
            .frame(maxWidth: .infinity, minHeight: 44)
        }
        .buttonStyle(.bordered)
        .accessibilityIdentifier("home.\(editor.id)")
    }
}

private struct FigureRow: View {
    let title: LocalizedStringResource
    let help: LocalizedStringResource
    let amount: Money

    @Environment(AppModel.self) private var model

    var body: some View {
        AdaptiveRow {
            VStack(alignment: .leading) {
                Text(title)
                Text(help).font(.caption).secondaryText()
            }
        } trailing: {
            Text(verbatim: amount.formatted(model.document.currency))
                .font(.title3.bold())
                .monospacedDigit()
        }
        .accessibilityElement(children: .combine)
    }
}

private struct EquationView: View {
    let totals: TypeTotals

    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(.homeEquationFormula)
            Text(
                .homeEquationValues(
                    assets: text(.asset), liabilities: text(.liability), equity: text(.equity),
                    income: text(.income), expenses: text(.expense))
            )
            .monospacedDigit()
            .secondaryText()
            // Un libro válido siempre cuadra: no puede existir de otra forma.
            Label(.homeEquationBalanced, systemImage: "checkmark.circle")
        }
        .font(.callout)
        .accessibilityElement(children: .combine)
    }

    /// Los negativos van entre paréntesis para no juntar dos signos.
    private func text(_ type: AccountType) -> String {
        let text = totals[type].formatted(model.document.currency)
        return totals[type] < .zero ? "(\(text))" : text
    }
}
