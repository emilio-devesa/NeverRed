#if os(macOS)
    import Accessibility
    import AppKit
    import NeverRedCore
    import NeverRedMarket
    import NeverRedStore
    import SwiftUI
    import Testing

    @testable import NeverRedUI

    @MainActor
    @Suite("Ventanas del Mac", .serialized)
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

        /// ⌘F abre el diario con el cursor en el buscador, también desde otra
        /// pantalla del diario.
        @Test func findOpensTheJournalSearch() async throws {
            let (model, window) = try await open()
            defer { window.close() }
            let navigator = model.navigator
            for section in [Navigator.Section.reports, .journal] {
                navigator.isSearchingJournal = false
                navigator.section = section
                try await Task.sleep(for: .milliseconds(200))
                navigator.journalPath = [.recurring]
                try await Task.sleep(for: .milliseconds(200))
                navigator.searchJournal()
                try await Task.sleep(for: .milliseconds(200))
                #expect(navigator.section == .journal)
                #expect(navigator.journalPath.isEmpty)
                #expect(navigator.isSearchingJournal)
            }
        }

        /// VoiceOver lee el día elegido y lo cambia, una semana cada vez. La
        /// gráfica va sola: las filas de una lista no exponen su contenido aquí.
        @Test func voiceOverMovesAlongTheChart() async throws {
            let (model, other) = try await open()
            other.close()
            let evolution = Evolution(
                model.ledger.balanceSeries(of: .assets, endingOn: model.today))
            let window = NSWindow(
                contentViewController: NSHostingController(
                    rootView: EvolutionChart(evolution: evolution, group: .assets)
                        .environment(model).frame(width: 700, height: 400)))
            defer { window.close() }
            // Lo mismo que hace VoiceOver al arrancar: sin ello no hay árbol.
            (NSApplication.shared as NSObject).perform(
                NSSelectorFromString("accessibilitySetValue:forAttribute:"),
                with: true as NSNumber, with: "AXEnhancedUserInterface")
            try await Task.sleep(for: .milliseconds(500))
            let root: NSObject = try #require(window.contentView)
            func chart() throws -> NSObject {
                let children = root.value(forKey: "accessibilityChildren") as? [NSObject]
                return try #require(
                    children?.first {
                        $0.value(forKey: "accessibilityIdentifier") as? String == "evolution.chart"
                    })
            }
            func spoken() throws -> String {
                try #require(chart().value(forKey: "accessibilityValueDescription") as? String)
            }
            let first = try spoken()
            #expect(first.hasPrefix("15 dic 2026"), "\(first)")
            #expect(first.contains("Patrimonio neto 1000,00"), "\(first)")
            let role = try chart().value(forKey: "accessibilityRole") as? String
            #expect(role == NSAccessibility.Role.slider.rawValue)
            let sound = try chart().value(forKey: "accessibilityChartDescriptor")
            #expect((sound as? AXChartDescriptor)?.series.count == 2)
            try chart().perform(NSSelectorFromString("accessibilityPerformDecrement"))
            try await Task.sleep(for: .milliseconds(300))
            let previous = try spoken()
            #expect(previous.hasPrefix("8 dic 2026"), "\(previous)")
            try chart().perform(NSSelectorFromString("accessibilityPerformIncrement"))
            try await Task.sleep(for: .milliseconds(300))
            #expect(try spoken() == first)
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

        /// Al bloquear, ninguna ventana queda a la vista, y al desbloquear todo
        /// sigue como estaba, también una hoja a medias.
        @Test func lockHidesEveryWindow() async throws {
            let setting = OnSetting()
            let lock = AppLock(
                setting: setting, authenticator: DemoAuthenticator())
            let model = AppModel(store: LedgerStore(directory: directory.url), lock: lock)
            _ = NSApplication.shared
            let window = NSWindow(
                contentViewController: NSHostingController(rootView: RootView(model: model)))
            window.setFrameOrigin(NSPoint(x: -20_000, y: -20_000))
            window.orderBack(nil)
            defer { window.close() }
            func hidden() -> Bool {
                window.alphaValue == 0 && window.ignoresMouseEvents
                    && window.isExcludedFromWindowsMenu
                    && window.contentView?.isHiddenOrHasHiddenAncestor == true
                    && window.accessibilityTitle() == "NeverRed"
            }
            func curtain() -> NSWindow? {
                NSApp.windows.first { $0.contentView is NSHostingView<LockView> && $0.isVisible }
            }

            // Al abrir: tapada y sin leer los datos.
            try await Task.sleep(for: .milliseconds(300))
            NotificationCenter.default.post(
                name: NSApplication.didUpdateNotification, object: NSApp)
            #expect(lock.isLocked && hidden())
            #expect(model.phase == .loading)
            #expect(curtain() != nil)
            await lock.unlock()
            try await Task.sleep(for: .milliseconds(300))
            #expect(model.phase == .welcome)
            #expect(window.alphaValue == 1 && !window.ignoresMouseEvents)
            #expect(!window.isExcludedFromWindowsMenu)
            #expect(window.contentView?.isHiddenOrHasHiddenAncestor == false)
            #expect(window.accessibilityTitle() == window.title)
            #expect(curtain() == nil)

            // Con una hoja abierta.
            try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
            try await Task.sleep(for: .milliseconds(300))
            model.navigator.editor = .new
            try await Task.sleep(for: .milliseconds(900))
            let sheet = try #require(window.attachedSheet)
            for name in [
                NSWorkspace.willSleepNotification, NSWorkspace.sessionDidResignActiveNotification,
                NSWorkspace.screensDidSleepNotification,
            ] {
                await lock.unlock()
                #expect(!hidden())
                NSWorkspace.shared.notificationCenter.post(name: name, object: nil)
                #expect(lock.isLocked && hidden(), "\(name.rawValue)")
                #expect(sheet.alphaValue == 0)
                #expect(sheet.contentView?.isHiddenOrHasHiddenAncestor == true)
                #expect(curtain() != nil)
            }

            // Una ventana que aparece después también se esconde.
            let late = NSWindow()
            late.isReleasedWhenClosed = false
            late.orderBack(nil)
            defer { late.close() }
            NotificationCenter.default.post(
                name: NSApplication.didUpdateNotification, object: NSApp)
            #expect(late.alphaValue == 0)

            await lock.unlock()
            #expect(window.alphaValue == 1 && sheet.alphaValue == 1 && late.alphaValue == 1)
            #expect(window.attachedSheet === sheet)
            #expect(model.navigator.editor != nil)
            #expect(curtain() == nil)
        }
    }

    private final class OnSetting: LockSetting {
        var isOn = true
    }
#endif
