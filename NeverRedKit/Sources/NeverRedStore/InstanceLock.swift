import Foundation

/// Impide que dos procesos usen los mismos datos a la vez.
///
/// El sistema libera el bloqueo al cerrar el proceso, aunque sea a la fuerza.
final class InstanceLock: Sendable {
    enum Failure: Error {
        case busy
        case unavailable
    }

    private let descriptor: Int32

    init(at url: URL) throws(Failure) {
        let descriptor = open(url.path, O_RDWR | O_CREAT | O_CLOEXEC, 0o600)
        guard descriptor >= 0 else { throw .unavailable }
        guard flock(descriptor, LOCK_EX | LOCK_NB) == 0 else {
            let isBusy = errno == EWOULDBLOCK
            close(descriptor)
            throw isBusy ? .busy : .unavailable
        }
        self.descriptor = descriptor
    }

    deinit {
        close(descriptor)
    }
}
