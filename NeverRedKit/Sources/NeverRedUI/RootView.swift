import SwiftUI

/// Pantalla inicial de las dos apps.
public struct RootView: View {
    public init() {}

    public var body: some View {
        ContentUnavailableView {
            Text(.rootTitle)
        } description: {
            Text(.rootDescription)
        }
    }
}

#Preview {
    RootView()
}
