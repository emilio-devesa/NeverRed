import Foundation
import Observation

/// Bloqueo opcional de la app.
///
/// Solo tapa lo que se ve: los archivos se guardan igual con él o sin él.
@MainActor
@Observable
final class AppLock {
    /// Tiempo que se puede estar fuera de la app en el iPhone sin que se bloquee.
    static let grace = Duration.seconds(60)

    private(set) var isEnabled = false
    /// Empieza bloqueada: hasta leer la preferencia no se enseña nada.
    private(set) var isLocked = true
    /// Tapada sin estar bloqueada, para que no se vea en el selector de apps.
    private(set) var isCovered = false
    private(set) var isAuthenticating = false
    private(set) var hasFailed = false
    /// El bloqueo se quitó solo, porque el dispositivo ya no tiene contraseña.
    var wasTurnedOff = false

    /// Se llama en cuanto cambia lo que hay que tapar, sin esperar a SwiftUI:
    /// el sistema fotografía la app justo al salir de ella.
    @ObservationIgnored var onChange: (() -> Void)?

    private let setting: any LockSetting
    private let authenticator: any Authenticator
    private let grace: Duration
    private let elapsed: @Sendable () -> Duration
    private var hasStarted = false
    private var leftAt: Duration?
    /// Toca pedir la identificación sin esperar a que se pulse el botón.
    private var shouldPrompt = false

    /// - Parameter elapsed: tiempo que no depende de la hora del dispositivo y
    ///   que sigue contando en reposo.
    init(
        setting: any LockSetting, authenticator: any Authenticator, grace: Duration = AppLock.grace,
        elapsed: @escaping @Sendable () -> Duration = AppLock.systemElapsed
    ) {
        self.setting = setting
        self.authenticator = authenticator
        self.grace = grace
        self.elapsed = elapsed
    }

    nonisolated static let systemElapsed: @Sendable () -> Duration = {
        let start = processStart
        return start.duration(to: .now)
    }
    nonisolated private static let processStart = ContinuousClock.now

    var isCurtainUp: Bool { isCovered || isLocked }
    var method: LockMethod { authenticator.method }

    /// Lee la preferencia. Se llama al aparecer la ventana y no antes, porque
    /// el iPhone puede preparar la app cuando aún no se puede leer.
    func start() {
        guard !hasStarted else { return }
        hasStarted = true
        isEnabled = setting.isOn
        isLocked = isEnabled
        shouldPrompt = isEnabled
        onChange?()
    }

    // MARK: Bloquear y desbloquear

    func lock() {
        guard isEnabled, !isLocked else { return }
        isLocked = true
        hasFailed = false
        leftAt = nil
        onChange?()
    }

    /// Pide la identificación si toca hacerlo sin pulsar nada.
    func promptIfNeeded() async {
        guard shouldPrompt, isLocked, hasStarted else { return }
        await unlock()
    }

    func unlock() async {
        guard hasStarted, isLocked, !isAuthenticating else { return }
        shouldPrompt = false
        hasFailed = false
        switch await authenticate(.lockReasonOpen) {
        case .success:
            isLocked = false
        case .failure(.noPassword):
            // Sin contraseña no hay con qué identificarse. Quitarla exige
            // saberla, así que esto no abre la puerta a nadie más.
            turnOff()
            wasTurnedOff = true
        case .failure(.cancelled):
            break
        case .failure(.failed):
            hasFailed = true
        }
        onChange?()
    }

    /// Activa o desactiva el bloqueo. Las dos cosas exigen identificarse.
    func setEnabled(_ isOn: Bool) async {
        guard hasStarted, isOn != isEnabled, !isAuthenticating else { return }
        hasFailed = false
        switch await authenticate(isOn ? .lockReasonEnable : .lockReasonDisable) {
        case .success:
            if isOn {
                setting.isOn = true
                isEnabled = true
            } else {
                turnOff()
            }
        case .failure(.cancelled):
            break
        case .failure:
            hasFailed = true
        }
        onChange?()
    }

    /// Al borrar todos los datos.
    func reset() {
        turnOff()
        hasFailed = false
        wasTurnedOff = false
        onChange?()
    }

    private func turnOff() {
        setting.isOn = false
        isEnabled = false
        isLocked = false
        isCovered = false
        leftAt = nil
        shouldPrompt = false
    }

    private func authenticate(
        _ reason: LocalizedStringResource
    ) async -> Result<Void, AuthenticationError> {
        isAuthenticating = true
        defer { isAuthenticating = false }
        let phrase = String(localized: reason)
        #if os(iOS)
            // En el Mac va dentro de una frase del sistema; aquí, sola.
            let text = phrase.prefix(1).uppercased() + phrase.dropFirst()
        #else
            let text = phrase
        #endif
        do throws(AuthenticationError) {
            return .success(try await authenticator.authenticate(reason: text))
        } catch {
            return .failure(error)
        }
    }

    // MARK: Salir y volver, en el iPhone

    /// La app deja de estar en primer plano, del todo o solo en parte.
    func leave(isBackground: Bool) {
        guard hasStarted, isEnabled else { return }
        // El aviso de identificación también aparta la app un momento.
        guard isBackground || !isAuthenticating else { return }
        isCovered = true
        if isLocked {
            if isBackground { shouldPrompt = true }
        } else if leftAt == nil {
            leftAt = elapsed()
        }
        onChange?()
    }

    func comeBack() {
        if let leftAt, isEnabled, elapsed() - leftAt > grace {
            isLocked = true
            hasFailed = false
            shouldPrompt = true
        }
        leftAt = nil
        isCovered = false
        onChange?()
    }
}

// MARK: - Dependencias

/// Cómo se identifica el usuario en este dispositivo.
enum LockMethod: Equatable, Sendable {
    case faceID
    case touchID
    /// Solo el código del iPhone o la contraseña del Mac.
    case password
    /// El dispositivo no tiene ni código ni contraseña.
    case none
}

enum AuthenticationError: Error, Equatable {
    case noPassword
    case cancelled
    case failed
}

/// Identificación del usuario. Es un protocolo para poder probar el bloqueo sin
/// huella ni cara.
@MainActor
protocol Authenticator {
    var method: LockMethod { get }
    func authenticate(reason: String) async throws(AuthenticationError)
}

/// Si el bloqueo está activado.
@MainActor
protocol LockSetting: AnyObject {
    var isOn: Bool { get set }
}

/// Preferencia de la app: no va con la contabilidad ni en la exportación.
final class DefaultsLockSetting: LockSetting {
    private let key: String

    init(key: String = "lock.enabled") { self.key = key }

    var isOn: Bool {
        get { UserDefaults.standard.bool(forKey: key) }
        set { UserDefaults.standard.set(newValue, forKey: key) }
    }
}
