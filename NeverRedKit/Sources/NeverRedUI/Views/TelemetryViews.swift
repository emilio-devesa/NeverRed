import NeverRedTelemetry
import SwiftUI

/// Activar la telemetría y ver qué pasa con ella, en Ajustes.
struct TelemetrySection: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let telemetry = model.telemetry
        if telemetry.isAvailable {
            Section {
                Toggle(
                    isOn: Binding {
                        telemetry.isOn
                    } set: { isOn in
                        Task { await telemetry.setOn(isOn) }
                    }
                ) {
                    Text(.telemetryToggle)
                }
                .accessibilityIdentifier("settings.telemetry")
                if telemetry.isOn {
                    LabeledContent {
                        Text(telemetry.state)
                            .secondaryText()
                            .multilineTextAlignment(.trailing)
                            .accessibilityIdentifier("telemetry.state")
                    } label: {
                        Text(.telemetryState)
                    }
                    Button(.telemetrySend) { Task { await telemetry.send() } }
                        .disabled(telemetry.isSending)
                        .accessibilityIdentifier("telemetry.send")
                }
            } header: {
                Text(.telemetryTitle).secondaryText()
            } footer: {
                VStack(alignment: .leading, spacing: 6) {
                    if let problem = telemetry.status.problem { IssueText(problem.message) }
                    Text(.telemetryHelp)
                    Text(.telemetryIdentifier)
                    Text(.telemetryOffHelp)
                }
                .secondaryText()
            }
        }
    }
}

/// La pregunta, una sola vez. Ninguna de las dos respuestas destaca.
struct TelemetryQuestion: ViewModifier {
    @Environment(AppModel.self) private var model

    func body(content: Content) -> some View {
        content.alert(Text(.telemetryAskTitle), isPresented: isShowing) {
            Button(.telemetryAskYes) { model.telemetry.answer(true) }
            Button(.telemetryAskNo) { model.telemetry.answer(false) }
        } message: {
            Text(.telemetryAskText)
        }
    }

    private var isShowing: Binding<Bool> {
        Binding {
            // Espera a que se cierre cualquier otro aviso.
            model.telemetry.isAsking && model.notice == nil && !model.lock.wasTurnedOff
                && !model.lock.isLocked && model.navigator.editor == nil
        } set: { _ in
            // Solo se cierra al responder.
        }
    }
}

extension TelemetryModel {
    /// Lo que de verdad ha pasado, nunca lo que se espera.
    fileprivate var state: LocalizedStringResource {
        if isSending { return .telemetryStateSending }
        switch status.enrollment {
        case .rejected: return .telemetryStateRejected
        case .pending: return .telemetryStatePending
        case .unknown, .approved:
            guard let date = status.lastSent else { return .telemetryStateNever }
            return .telemetryStateSent(
                date: date.formatted(date: .abbreviated, time: .shortened))
        }
    }
}

extension TelemetryStatus.Problem {
    fileprivate var message: LocalizedStringResource {
        switch self {
        case .offline: .telemetryProblemOffline
        case .refused: .telemetryProblemRefused
        case .storage: .telemetryProblemStorage
        }
    }
}
