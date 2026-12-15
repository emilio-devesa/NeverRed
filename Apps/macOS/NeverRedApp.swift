import NeverRedUI
import SwiftUI

@main
struct NeverRedApp: App {
    @State private var model = AppModel.standard()

    var body: some Scene {
        // Ventana única: dos ventanas no deben editar el mismo libro a la vez.
        Window("NeverRed", id: "main") {
            RootView(model: model)
                .frame(minWidth: 640, minHeight: 600)
        }
        .defaultSize(width: 960, height: 700)
        .commands { AppCommands(model: model) }

        Settings {
            SettingsView(model: model)
        }
    }
}
