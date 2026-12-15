import LocalAuthentication

/// Face ID, Touch ID y, siempre como alternativa, el código o la contraseña.
struct SystemAuthenticator: Authenticator {
    private static let policy = LAPolicy.deviceOwnerAuthentication

    var method: LockMethod {
        let context = LAContext()
        var error: NSError?
        guard context.canEvaluatePolicy(Self.policy, error: &error) else {
            return error.map(Self.reason) == .noPassword ? .none : .password
        }
        guard context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: nil)
        else { return .password }
        switch context.biometryType {
        case .faceID: return .faceID
        case .touchID: return .touchID
        default: return .password
        }
    }

    func authenticate(reason: String) async throws(AuthenticationError) {
        let isValid: Bool
        do {
            // Uno nuevo cada vez: si se reutiliza, no vuelve a preguntar.
            isValid = try await LAContext().evaluatePolicy(Self.policy, localizedReason: reason)
        } catch {
            throw Self.reason(error)
        }
        guard isValid else { throw .failed }
    }

    private static func reason(_ error: any Error) -> AuthenticationError {
        switch (error as? LAError)?.code {
        case .passcodeNotSet: .noPassword
        case .userCancel, .systemCancel, .appCancel: .cancelled
        default: .failed
        }
    }
}

#if DEBUG
    /// Identificación simulada para las pruebas de interfaz.
    final class DemoAuthenticator: Authenticator {
        private var script: [Character]

        /// - Parameter script: qué pasa cada vez: «0» se cancela y «1» se
        ///   acepta. Al acabarse, se acepta siempre.
        init(script: String = "") { self.script = Array(script) }

        let method = LockMethod.faceID

        func authenticate(reason: String) async throws(AuthenticationError) {
            guard !script.isEmpty else { return }
            if script.removeFirst() == "0" { throw .cancelled }
        }
    }
#endif
