import Foundation
import NeverRedStore
import Synchronization
import Testing

@testable import NeverRedUI

@MainActor
@Suite("Bloqueo")
struct AppLockTests {
    private let setting = StubSetting()
    private let authenticator = StubAuthenticator()
    private let time = Elapsed()

    private func lock(isOn: Bool = true) -> AppLock {
        setting.isOn = isOn
        let time = time
        let lock = AppLock(setting: setting, authenticator: authenticator) { time.value }
        return lock
    }

    /// Ya abierta y desbloqueada.
    private func unlocked() async -> AppLock {
        let lock = lock()
        lock.start()
        await lock.unlock()
        #expect(!lock.isLocked)
        authenticator.reasons = []
        return lock
    }

    // MARK: Al abrir

    /// Antes de leer la preferencia no se enseña nada, ni se puede abrir.
    @Test func startsCovered() async {
        let lock = lock(isOn: false)
        #expect(lock.isLocked && lock.isCurtainUp)
        await lock.unlock()
        await lock.promptIfNeeded()
        #expect(lock.isLocked)
        #expect(authenticator.reasons.isEmpty)
        lock.start()
        #expect(!lock.isLocked && !lock.isCurtainUp)
    }

    @Test func opensLockedAndAsksOnce() async {
        let lock = lock()
        lock.start()
        #expect(lock.isLocked)
        authenticator.result = .failure(.cancelled)
        await lock.promptIfNeeded()
        // Al cancelar, el aviso no vuelve a salir solo.
        await lock.promptIfNeeded()
        #expect(authenticator.reasons.count == 1)
        #expect(lock.isLocked)
        authenticator.result = .success(())
        await lock.unlock()
        #expect(!lock.isLocked)
    }

    @Test(arguments: [AuthenticationError.cancelled, .failed])
    func failuresKeepItLocked(_ error: AuthenticationError) async {
        let lock = lock()
        lock.start()
        authenticator.result = .failure(error)
        await lock.unlock()
        #expect(lock.isLocked && lock.isEnabled && setting.isOn)
        #expect(lock.hasFailed == (error == .failed))
    }

    /// Sin contraseña no habría forma de volver a entrar.
    @Test func removedPasswordTurnsItOff() async {
        let lock = lock()
        lock.start()
        authenticator.result = .failure(.noPassword)
        await lock.unlock()
        #expect(!lock.isLocked && !lock.isEnabled && !setting.isOn)
        #expect(lock.wasTurnedOff)
    }

    // MARK: Activar y desactivar

    @Test func bothChangesNeedIdentification() async {
        let lock = lock(isOn: false)
        lock.start()
        for error in [AuthenticationError.cancelled, .failed, .noPassword] {
            authenticator.result = .failure(error)
            await lock.setEnabled(true)
            #expect(!lock.isEnabled && !setting.isOn)
        }
        authenticator.result = .success(())
        await lock.setEnabled(true)
        #expect(lock.isEnabled && setting.isOn && !lock.isLocked)

        for error in [AuthenticationError.cancelled, .failed, .noPassword] {
            authenticator.result = .failure(error)
            await lock.setEnabled(false)
            #expect(lock.isEnabled && setting.isOn)
        }
        authenticator.result = .success(())
        await lock.setEnabled(false)
        #expect(!lock.isEnabled && !setting.isOn && !lock.isLocked)
        #expect(!lock.wasTurnedOff)
    }

    // MARK: Salir y volver

    @Test func shortAbsencesOnlyCover() async {
        let lock = await unlocked()
        lock.leave(isBackground: false)
        #expect(lock.isCurtainUp && !lock.isLocked)
        lock.leave(isBackground: true)
        time.advance(60)
        lock.comeBack()
        #expect(!lock.isCurtainUp)
    }

    @Test func longAbsencesLock() async {
        let lock = await unlocked()
        lock.leave(isBackground: false)
        time.advance(40)
        // Pasar del todo a segundo plano no reinicia la cuenta.
        lock.leave(isBackground: true)
        time.advance(21)
        var isRevealed = false
        lock.onChange = { if !lock.isCurtainUp { isRevealed = true } }
        lock.comeBack()
        #expect(lock.isLocked)
        #expect(!isRevealed)
        await lock.promptIfNeeded()
        #expect(authenticator.reasons.count == 1)
        #expect(!lock.isLocked)
    }

    /// Dos salidas cortas no se suman.
    @Test func absencesAreNotAddedUp() async {
        let lock = await unlocked()
        for _ in 0..<3 {
            lock.leave(isBackground: true)
            time.advance(50)
            lock.comeBack()
            #expect(!lock.isLocked)
        }
    }

    /// El aviso de Face ID aparta la app un momento: no es salir.
    @Test func identificationIsNotLeaving() async {
        let lock = lock()
        lock.start()
        authenticator.whileAsking = {
            lock.leave(isBackground: false)
            #expect(!lock.isCovered)
        }
        await lock.unlock()
        lock.comeBack()
        #expect(!lock.isCurtainUp)
    }

    /// Salir con la app bloqueada y volver pide otra vez la identificación.
    @Test func comingBackLockedAsksAgain() async {
        let lock = lock()
        lock.start()
        authenticator.result = .failure(.cancelled)
        await lock.promptIfNeeded()
        lock.leave(isBackground: true)
        lock.comeBack()
        #expect(lock.isLocked)
        await lock.promptIfNeeded()
        #expect(authenticator.reasons.count == 2)
    }

    @Test func withoutLockNothingIsCovered() {
        let lock = lock(isOn: false)
        lock.start()
        lock.leave(isBackground: true)
        #expect(!lock.isCurtainUp)
        time.advance(1_000)
        lock.comeBack()
        lock.lock()
        #expect(!lock.isLocked)
    }

    @Test func lockNow() async {
        let lock = await unlocked()
        var changes = 0
        lock.onChange = { changes += 1 }
        lock.lock()
        #expect(lock.isLocked && changes == 1)
        // En el Mac, bloquear no abre el aviso: lo pide el botón.
        await lock.promptIfNeeded()
        #expect(authenticator.reasons.isEmpty)
    }

    // MARK: En la app

    @Test func eraseAllTurnsItOff() async throws {
        let directory = TemporaryDirectory()
        let lock = await unlocked()
        let model = AppModel(store: LedgerStore(directory: directory.url), lock: lock)
        await model.start()
        try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
        try await model.eraseAll()
        #expect(!lock.isEnabled && !setting.isOn)
    }

    @Test func systemElapsedMovesForward() async throws {
        let first = AppLock.systemElapsed()
        try await Task.sleep(for: .milliseconds(5))
        #expect(AppLock.systemElapsed() - first >= .milliseconds(5))
    }
}

private final class StubSetting: LockSetting {
    var isOn = false
}

private final class StubAuthenticator: Authenticator {
    var method = LockMethod.touchID
    var result: Result<Void, AuthenticationError> = .success(())
    var reasons: [String] = []
    var whileAsking: (() -> Void)?

    func authenticate(reason: String) async throws(AuthenticationError) {
        reasons.append(reason)
        whileAsking?()
        try result.get()
    }
}

private final class Elapsed: Sendable {
    private let seconds = Mutex(0)
    var value: Duration { .seconds(seconds.withLock { $0 }) }
    func advance(_ amount: Int) { seconds.withLock { $0 += amount } }
}
