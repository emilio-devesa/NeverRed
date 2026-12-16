import SwiftUI

/// Explica por qué no se pueden mostrar los datos y qué se puede hacer.
struct BlockedView: View {
    let obstacle: AppModel.Obstacle

    @Environment(AppModel.self) private var model
    @State private var isConfirming = false

    var body: some View {
        ContentUnavailableView {
            Label(title, systemImage: image)
        } description: {
            Text(text)
                .secondaryText()
        } actions: {
            switch obstacle {
            case .unrecoverable:
                Button(.blockedStartOver) { isConfirming = true }
            case .newerVersion:
                EmptyView()
            case .alreadyOpen, .unreadable, .diskFull:
                Button(.actionRetry) { Task { await model.start() } }
            }
        }
        .confirmationDialog(
            Text(.blockedStartOverConfirm), isPresented: $isConfirming, titleVisibility: .visible
        ) {
            Button(.blockedStartOver, role: .destructive) { model.confirmStartOver() }
            Button(.actionCancel, role: .cancel) {}
        } message: {
            Text(.blockedUnrecoverableText)
        }
    }

    private var title: LocalizedStringResource {
        switch obstacle {
        case .alreadyOpen: .blockedAlreadyOpenTitle
        case .newerVersion: .blockedNewerVersionTitle
        case .unreadable: .blockedUnreadableTitle
        case .diskFull: .blockedDiskFullTitle
        case .unrecoverable: .blockedUnrecoverableTitle
        }
    }

    private var text: LocalizedStringResource {
        switch obstacle {
        case .alreadyOpen: .blockedAlreadyOpenText
        case .newerVersion: .blockedNewerVersionText
        case .unreadable: .blockedUnreadableText
        case .diskFull: .blockedDiskFullText
        case .unrecoverable: .blockedUnrecoverableText
        }
    }

    private var image: String {
        switch obstacle {
        case .alreadyOpen: "macwindow.on.rectangle"
        case .newerVersion: "arrow.up.circle"
        case .unreadable: "lock"
        case .diskFull: "externaldrive.badge.exclamationmark"
        case .unrecoverable: "exclamationmark.triangle"
        }
    }
}
