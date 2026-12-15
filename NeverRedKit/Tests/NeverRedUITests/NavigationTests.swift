#if os(macOS)
    import AppKit
    import NeverRedCore
    import NeverRedMarket
    import NeverRedStore
    import SwiftUI
    import Testing

    @testable import NeverRedUI

    @MainActor
    @Suite("Navegación en el Mac")
    struct NavigationTests {
        private let directory = TemporaryDirectory()

        /// Una ventana que no se muestra basta para que navegue de verdad.
        private func open() async throws -> (AppModel, NSWindow) {
            let model = makeModel(directory, clock: try TestClock())
            await model.start()
            try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
            _ = NSApplication.shared
            let window = NSWindow(
                contentViewController: NSHostingController(rootView: RootView(model: model)))
            return (model, window)
        }

        /// Con rutas de tipos distintos, SwiftUI cerraba la app al cambiar de
        /// sección. Si vuelve a pasar, se interrumpe toda la ejecución.
        @Test func changingSectionsWithOpenScreens() async throws {
            let (model, window) = try await open()
            defer { window.close() }
            let navigator = model.navigator
            let food = try model.ledger.id("601")
            let symbol = try #require(MarketSymbol("AAPL"))
            let sections: [Navigator.Section] = [
                .reports, .home, .tools, .accounts, .reports, .tools, .journal, .accounts, .home,
            ]
            for section in sections {
                navigator.accountsPath = [.account(food)]
                navigator.journalPath = [.recurring]
                navigator.reportsPath = [.trialBalance, .account(food)]
                navigator.toolsPath = [.loan]
                navigator.section = section
                try await Task.sleep(for: .milliseconds(60))
                navigator.accountsPath = [.budgets]
                navigator.reportsPath = [.evolution]
                navigator.toolsPath = [.savings]
                try await Task.sleep(for: .milliseconds(60))
                navigator.accountsPath = []
                navigator.reportsPath = []
                navigator.toolsPath = [.market, .quote(symbol)]
                try await Task.sleep(for: .milliseconds(60))
                navigator.toolsPath = []
                try await Task.sleep(for: .milliseconds(60))
            }
            #expect(navigator.section == .home)
        }

        /// SwiftUI vaciaba la ruta y el aviso de Inicio acababa en Cuentas.
        @Test func homeAlertOpensBudgets() async throws {
            let (model, window) = try await open()
            defer { window.close() }
            let navigator = model.navigator
            for _ in 0..<5 {
                navigator.section = .home
                try await Task.sleep(for: .milliseconds(200))
                navigator.showBudgets()
                try await Task.sleep(for: .milliseconds(400))
                #expect(navigator.accountsPath == [.budgets])
                #expect(window.title == "Presupuestos")
            }
        }
    }
#endif
