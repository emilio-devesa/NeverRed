import SwiftUI

/// Lo que se ve en lugar de la contabilidad.
struct LockView: View {
    let lock: AppLock

    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "lock.fill")
                .font(.largeTitle)
                .secondaryText()
                .accessibilityHidden(true)
            // Tapada solo por el selector de apps, no hay nada que pulsar.
            if lock.isLocked {
                Text(.lockTitle)
                    .font(.title2)
                    .multilineTextAlignment(.center)
                    .accessibilityAddTraits(.isHeader)
                if lock.hasFailed { IssueText(.lockFailed) }
                Button(.lockUnlock) { Task { await lock.unlock() } }
                    .buttonStyle(.borderedProminent)
                    .tint(.actionFill)
                    .controlSize(.large)
                    .keyboardShortcut(.defaultAction)
                    .disabled(lock.isAuthenticating)
                    .accessibilityIdentifier("lock.unlock")
            }
        }
        .padding()
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(.background)
        .appColors()
    }
}

/// Activar o quitar el bloqueo, en Ajustes.
struct LockSection: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let lock = model.lock
        let method = lock.method
        Section {
            Toggle(
                isOn: Binding {
                    lock.isEnabled
                } set: { isOn in
                    Task { await lock.setEnabled(isOn) }
                }
            ) {
                Text(method.title)
            }
            .disabled(lock.isAuthenticating || (method == .none && !lock.isEnabled))
            .accessibilityIdentifier("settings.lock")
        } header: {
            Text(.lockSection).secondaryText()
        } footer: {
            VStack(alignment: .leading, spacing: 6) {
                if lock.hasFailed { IssueText(.lockFailed) }
                #if os(iOS)
                    if method == .none { Text(.lockUnavailablePhone) }
                    Text(.lockHelpPhone)
                    Text(.lockLimitsPhone)
                #else
                    if method == .none { Text(.lockUnavailableMac) }
                    Text(.lockHelpMac)
                    Text(.lockLimitsMac)
                #endif
            }
            .secondaryText()
        }
    }
}

extension LockMethod {
    fileprivate var title: LocalizedStringResource {
        switch self {
        case .faceID: .lockFaceID
        case .touchID: .lockTouchID
        case .password, .none:
            #if os(iOS)
                .lockPasscode
            #else
                .lockPassword
            #endif
        }
    }
}
