import NeverRedUI
import SwiftUI

@main
struct NeverRedApp: App {
    @State private var model = AppModel.standard()

    var body: some Scene {
        WindowGroup {
            RootView(model: model)
        }
    }
}
