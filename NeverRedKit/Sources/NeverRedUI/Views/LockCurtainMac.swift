#if os(macOS)
    import AppKit
    import SwiftUI

    /// Esconde todas las ventanas de la app, también hojas y avisos, y pone en
    /// su lugar la de bloqueo.
    ///
    /// Las ventanas no se cierran, solo se hacen invisibles: al desbloquear,
    /// todo sigue como estaba.
    @MainActor
    final class LockCurtain {
        private static var current: LockCurtain?

        /// Vale para toda la app, así que se instala una sola vez.
        static func install(for lock: AppLock) {
            guard current?.lock !== lock else { return }
            current = LockCurtain(lock: lock)
        }

        private struct Hidden {
            weak var window: NSWindow?
            let alpha: CGFloat
            let ignoresMouse: Bool
            let isExcludedFromMenu: Bool
        }

        private let lock: AppLock
        private var window: NSWindow?
        private var hidden: [Hidden] = []

        private init(lock: AppLock) {
            self.lock = lock
            lock.onChange = { [weak self] in self?.refresh() }
            let workspace = NSWorkspace.shared.notificationCenter
            for name in [
                NSWorkspace.screensDidSleepNotification, NSWorkspace.willSleepNotification,
                NSWorkspace.sessionDidResignActiveNotification,
            ] {
                workspace.addObserver(self, selector: #selector(lockNow), name: name, object: nil)
            }
            // Se repite en cada vuelta de la app: con el bloqueo puesto se puede
            // abrir otra ventana, como la de Ajustes o un aviso que llega tarde.
            NotificationCenter.default.addObserver(
                self, selector: #selector(appUpdated), name: NSApplication.didUpdateNotification,
                object: nil)
            // Al abrir, la ventana aparece antes de que la app esté activa.
            NotificationCenter.default.addObserver(
                self, selector: #selector(appActivated),
                name: NSApplication.didBecomeActiveNotification, object: nil)
            refresh()
            lock.start()
        }

        @objc private func lockNow() { lock.lock() }

        @objc private func appActivated() { refresh() }

        @objc private func appUpdated() {
            if lock.isCurtainUp { raise() }
        }

        private func refresh() {
            if lock.isCurtainUp { raise() } else { drop() }
            if NSApp.isActive { Task { await lock.promptIfNeeded() } }
        }

        private func raise() {
            for other in NSApp.windows where other !== window && other.level < .popUpMenu {
                if let panel = other as? NSSavePanel {
                    // Los paneles de archivos los dibuja otro proceso.
                    if panel.isVisible { panel.cancel(nil) }
                } else if !hidden.contains(where: { $0.window === other }) {
                    hide(other)
                }
            }
            guard let main = NSApp.windows.first(where: { isShown($0) }) else { return }
            if window == nil {
                let window = NSWindow(
                    contentRect: main.frame, styleMask: [.titled, .fullSizeContentView],
                    backing: .buffered, defer: false)
                window.title = "NeverRed"
                window.isReleasedWhenClosed = false
                window.isExcludedFromWindowsMenu = true
                window.collectionBehavior = .fullScreenAuxiliary
                window.contentView = NSHostingView(rootView: LockView(lock: lock))
                window.setFrame(main.frame, display: false)
                self.window = window
            }
            guard let window else { return }
            if !window.isVisible { window.order(.above, relativeTo: main.windowNumber) }
            // Sin esto, el teclado seguiría llegando a una ventana invisible.
            if NSApp.isActive, !window.isKeyWindow { window.makeKey() }
        }

        private func isShown(_ other: NSWindow) -> Bool {
            other !== window && other.isVisible && other.canBecomeMain && other.sheetParent == nil
        }

        private func hide(_ other: NSWindow) {
            hidden.append(
                Hidden(
                    window: other, alpha: other.alphaValue, ignoresMouse: other.ignoresMouseEvents,
                    isExcludedFromMenu: other.isExcludedFromWindowsMenu))
            other.alphaValue = 0
            other.ignoresMouseEvents = true
            // Los títulos pueden llevar el nombre de una cuenta.
            other.isExcludedFromWindowsMenu = true
            // Invisible no basta: VoiceOver seguiría leyendo el contenido. El
            // marco incluye la barra de herramientas.
            other.contentView?.superview?.isHidden = true
            other.setAccessibilityTitle("NeverRed")
            // Si está en el Dock, su miniatura enseñaría el contenido.
            other.miniwindowImage = NSApp.applicationIconImage
        }

        private func drop() {
            for item in hidden {
                guard let other = item.window else { continue }
                other.alphaValue = item.alpha
                other.ignoresMouseEvents = item.ignoresMouse
                other.isExcludedFromWindowsMenu = item.isExcludedFromMenu
                other.contentView?.superview?.isHidden = false
                other.setAccessibilityTitle(nil)
                other.miniwindowImage = nil
            }
            hidden = []
            guard let window else { return }
            let wasKey = window.isKeyWindow
            window.orderOut(nil)
            self.window = nil
            guard wasKey, let main = NSApp.windows.first(where: { isShown($0) }) else { return }
            (main.attachedSheet ?? main).makeKey()
        }
    }
#endif
