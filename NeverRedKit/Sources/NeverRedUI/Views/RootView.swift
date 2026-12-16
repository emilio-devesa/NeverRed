import SwiftUI

/// Contenido de las dos apps: decide qué pantalla toca según los datos.
public struct RootView: View {
    private let model: AppModel
    @Environment(\.scenePhase) private var scenePhase

    public init(model: AppModel) {
        self.model = model
    }

    public var body: some View {
        Group {
            switch model.phase {
            case .loading: ProgressView { Text(.loadingTitle) }
            case .welcome: WelcomeView()
            case .ready: MainView()
            case .blocked(let obstacle): BlockedView(obstacle: obstacle)
            }
        }
        .environment(model)
        .appColors()
        #if os(iOS)
            .background { LockCurtainAnchor(lock: model.lock).accessibilityHidden(true) }
        #else
            .onAppear { LockCurtain.install(for: model.lock) }
        #endif
        // Bloqueada, ni siquiera lee los datos.
        .task(id: model.lock.isLocked) {
            if !model.lock.isLocked { await model.start() }
        }
        .onChange(of: scenePhase) { _, phase in
            guard phase == .active else { return }
            model.refreshToday()
            // El iPhone pudo abrir la app antes del primer desbloqueo.
            if model.phase == .blocked(.unreadable) {
                Task { await model.start() }
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: .NSCalendarDayChanged)) { _ in
            Task { @MainActor in model.refreshToday() }
        }
    }
}
