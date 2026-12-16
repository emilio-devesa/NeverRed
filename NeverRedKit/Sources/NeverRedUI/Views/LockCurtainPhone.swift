#if os(iOS)
    import SwiftUI
    import UIKit

    /// Tapa la app con una ventana propia, por encima de las hojas y los avisos,
    /// que una vista normal dejaría a la vista.
    ///
    /// Lo que hay debajo no se cierra: al desbloquear sigue como estaba.
    @MainActor
    final class LockCurtain {
        private let lock: AppLock
        private let scene: UIWindowScene
        private weak var content: UIWindow?
        private var window: UIWindow?
        private var observers: [any NSObjectProtocol] = []

        init(lock: AppLock, scene: UIWindowScene, content: UIWindow) {
            self.lock = lock
            self.scene = scene
            self.content = content
            lock.onChange = { [weak self] in self?.refresh() }
            // Estos avisos llegan antes de que el sistema fotografíe la app.
            observe(UIScene.willDeactivateNotification) { $0.leave(isBackground: false) }
            observe(UIScene.didEnterBackgroundNotification) { $0.leave(isBackground: true) }
            observe(UIScene.didActivateNotification) {
                $0.start()
                $0.comeBack()
            }
            refresh()
            // Con el iPhone aún sin desbloquear, la preferencia no se puede leer
            // y parecería desactivada: se espera a que la app esté en uso.
            if UIApplication.shared.isProtectedDataAvailable { lock.start() }
        }

        private func observe(
            _ name: Notification.Name, _ body: @escaping @MainActor @Sendable (AppLock) -> Void
        ) {
            // Sin cola, se llama al momento y en el hilo principal.
            observers.append(
                NotificationCenter.default.addObserver(
                    forName: name, object: scene, queue: nil
                ) { [lock] _ in
                    MainActor.assumeIsolated { body(lock) }
                })
        }

        private func refresh() {
            if lock.isCurtainUp {
                raise()
            } else if let window {
                window.isHidden = true
                self.window = nil
                content?.accessibilityElementsHidden = false
                content?.makeKey()
            }
            // Con la app a medio abrir, el sistema cancelaría el aviso.
            if scene.activationState == .foregroundActive {
                Task { await lock.promptIfNeeded() }
            }
        }

        private func raise() {
            if window == nil {
                let window = UIWindow(windowScene: scene)
                window.windowLevel = .alert + 1
                window.rootViewController = UIHostingController(
                    rootView: LockView(lock: lock))
                window.isHidden = false
                content?.accessibilityElementsHidden = true
                self.window = window
            }
            // Así se cierra el teclado. Tapada un momento, no hace falta.
            if lock.isLocked { window?.makeKey() }
        }
    }

    /// Da a `LockCurtain` la ventana en la que está la app.
    struct LockCurtainAnchor: UIViewRepresentable {
        let lock: AppLock

        func makeUIView(context: Context) -> AnchorView { AnchorView(lock: lock) }
        func updateUIView(_ view: AnchorView, context: Context) {}

        final class AnchorView: UIView {
            private let lock: AppLock
            private var curtain: LockCurtain?

            init(lock: AppLock) {
                self.lock = lock
                super.init(frame: .zero)
                isUserInteractionEnabled = false
                isAccessibilityElement = false
            }

            @available(*, unavailable)
            required init?(coder: NSCoder) { nil }

            override func didMoveToWindow() {
                super.didMoveToWindow()
                guard curtain == nil, let window, let scene = window.windowScene else { return }
                curtain = LockCurtain(lock: lock, scene: scene, content: window)
            }
        }
    }
#endif
