import NeverRedCore
import NeverRedTelemetry
import SwiftUI

/// Secciones de la app: pestañas en el iPhone y barra lateral en el Mac.
struct MainView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        @Bindable var navigator = model.navigator
        @Bindable var lock = model.lock
        TabView(selection: $navigator.section) {
            Tab(value: Navigator.Section.home) {
                SectionStack(path: $navigator.homePath) { HomeView() }
            } label: {
                Label(Navigator.Section.home.name, systemImage: "house")
            }
            Tab(value: Navigator.Section.journal) {
                SectionStack(path: $navigator.journalPath) { JournalView() }
            } label: {
                Label(Navigator.Section.journal.name, systemImage: "book")
            }
            Tab(value: Navigator.Section.accounts) {
                SectionStack(path: $navigator.accountsPath) { AccountsView() }
                    .onAppear { navigator.accountsAppeared() }
            } label: {
                Label(Navigator.Section.accounts.name, systemImage: "list.bullet.rectangle")
            }
            Tab(value: Navigator.Section.reports) {
                SectionStack(path: $navigator.reportsPath) { ReportsView() }
            } label: {
                Label(Navigator.Section.reports.name, systemImage: "chart.bar")
            }
            Tab(value: Navigator.Section.tools) {
                SectionStack(path: $navigator.toolsPath) { ToolsView() }
            } label: {
                Label(Navigator.Section.tools.name, systemImage: "function")
            }
        }
        .tabViewStyle(.sidebarAdaptable)
        .modifier(FileActions(request: $navigator.fileRequest))
        .sheet(item: $navigator.editor) { editor in
            NavigationStack { EditorView(editor: editor) }
                .environment(model)
                .appColors()
        }
        .background {
            // Aparte, porque dos avisos en la misma vista se estorban.
            Color.clear
                .accessibilityHidden(true)
                .alert(Text(.lockOffTitle), isPresented: $lock.wasTurnedOff) {
                    Button(.actionOk) {}
                } message: {
                    Text(.lockOffText)
                }
        }
        .background { Color.clear.accessibilityHidden(true).modifier(TelemetryQuestion()) }
        .task(id: model.telemetry.isOn) { await model.telemetry.run() }
        .onChange(of: navigator.section, initial: true) { _, section in
            model.telemetry.record(TelemetryEvent(section))
        }
        .onChange(of: navigator.openAccountLedgers) { old, new in
            if new > old { model.telemetry.record(.accountLedgerViewed) }
        }
        .alert(
            Text(noticeTitle), isPresented: isShowingNotice, presenting: model.notice
        ) { _ in
            Button(.actionOk) { model.notice = nil }
        } message: { notice in
            switch notice {
            case .recovered(let date):
                Text(
                    .noticeRecoveredText(
                        date: date.formatted(date: .long, time: .shortened)))
            case .snapshotMissing: Text(.noticeSnapshotText)
            }
        }
    }

    private var noticeTitle: LocalizedStringResource {
        switch model.notice {
        case .recovered: .noticeRecoveredTitle
        case .snapshotMissing, nil: .noticeSnapshotTitle
        }
    }

    private var isShowingNotice: Binding<Bool> {
        Binding {
            // Con una hoja abierta, el aviso espera a que se cierre.
            model.notice != nil && model.navigator.editor == nil && !model.lock.wasTurnedOff
        } set: {
            if !$0 { model.notice = nil }
        }
    }
}

/// Navegación de una sección.
private struct SectionStack<Root: View>: View {
    @Binding var path: [Navigator.Route]
    @ViewBuilder let root: Root

    var body: some View {
        NavigationStack(path: $path) {
            root.navigationDestination(for: Navigator.Route.self) { route in
                switch route {
                case .account(let id): AccountDetailView(id: id)
                case .budgets: BudgetsView()
                case .recurring: RecurringView()
                case .evolution: EvolutionView()
                case .trialBalance: TrialBalanceView()
                case .loan: LoanView()
                case .savings: SavingsView()
                case .market: MarketView()
                case .quote(let symbol): QuoteView(symbol: symbol)
                }
            }
        }
    }
}

/// Botones para crear un asiento, en un menú.
struct AddEntryMenu: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        Menu {
            ForEach(QuickEntryDraft.Kind.allCases, id: \.self) { kind in
                Button(kind.name, systemImage: kind.image) {
                    model.navigator.editor = .quick(kind)
                }
            }
            Divider()
            Button(.quickFull, systemImage: "square.and.pencil") {
                model.navigator.editor = .new
            }
        } label: {
            Label(.entryAdd, systemImage: "plus")
        }
        .accessibilityIdentifier("entry.add")
    }
}

extension Navigator.Section {
    fileprivate var name: LocalizedStringResource {
        switch self {
        case .home: .sectionHome
        case .journal: .sectionJournal
        case .accounts: .sectionAccounts
        case .reports: .sectionReports
        case .tools: .sectionTools
        }
    }
}

extension QuickEntryDraft.Kind {
    var name: LocalizedStringResource {
        switch self {
        case .expense: .quickExpense
        case .income: .quickIncome
        case .transfer: .quickTransfer
        }
    }

    var image: String {
        switch self {
        case .expense: "arrow.up.right"
        case .income: "arrow.down.left"
        case .transfer: "arrow.left.arrow.right"
        }
    }
}

/// Menús y atajos del Mac.
public struct AppCommands: Commands {
    private let model: AppModel

    public init(model: AppModel) {
        self.model = model
    }

    public var body: some Commands {
        CommandGroup(replacing: .newItem) {
            Button(.entryNew) { model.navigator.editor = .new }
                .keyboardShortcut("n")
                .disabled(!canAdd)
            ForEach(QuickEntryDraft.Kind.allCases, id: \.self) { kind in
                Button(kind.title) { model.navigator.editor = .quick(kind) }
                    .disabled(!canAdd)
            }
        }
        CommandGroup(after: .appSettings) {
            Button(.lockNow) { model.lock.lock() }
                .keyboardShortcut("l", modifiers: [.command, .shift])
                .disabled(!model.lock.isEnabled || model.lock.isLocked)
        }
        CommandGroup(replacing: .importExport) {
            Button(.dataImportCommand) { model.navigator.fileRequest = .importAll }
                .disabled(!canAdd)
            Button(.dataExportCommand) { model.navigator.fileRequest = .exportAll }
                .disabled(!canAdd)
        }
        CommandGroup(after: .textEditing) {
            Button(.journalFind) { model.navigator.searchJournal() }
                .keyboardShortcut("f")
                .disabled(!canAdd)
        }
        CommandMenu(Text(.menuGo)) {
            ForEach(Array(Navigator.Section.allCases.enumerated()), id: \.element) {
                index, section in
                Button(section.name) { model.navigator.section = section }
                    .keyboardShortcut(KeyEquivalent(Character(String(index + 1))))
                    .disabled(!canAdd)
            }
        }
    }

    private var canAdd: Bool {
        model.phase == .ready && model.navigator.editor == nil && !model.lock.isLocked
    }
}
