import NeverRedUI
import SwiftUI

@main
struct NeverRedApp: App {
    var body: some Scene {
        // Ventana única: dos ventanas no deben editar el mismo libro a la vez.
        Window("NeverRed", id: "main") {
            RootView()
                .frame(minWidth: 480, minHeight: 320)
        }
    }
}
