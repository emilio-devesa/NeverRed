import Foundation

/// Motivo por el que no se pudieron leer o guardar los datos.
///
/// No incluye rutas ni contenido, así que se puede mostrar sin filtrar nada.
public enum StoreError: Error, Equatable, Sendable {
    /// Otra instancia de la app está usando los datos.
    case alreadyOpen
    /// Los guardó una versión más nueva de la app. No se tocan.
    case newerVersion(Int)
    /// Existen, pero el sistema no deja leerlos ahora; por ejemplo, con el
    /// iPhone sin desbloquear tras encenderlo. No significa que estén dañados.
    case unreadable
    /// Los cambios no están guardados. El disco conserva un documento válido.
    case writeFailed(isDiskFull: Bool)
    /// No se pudo hacer la copia previa, así que no se continuó.
    case snapshotFailed(isDiskFull: Bool)
    case unknownSnapshot
    /// La copia no se puede leer o no contiene datos.
    case invalidSnapshot
    /// No hay datos abiertos, o falta decidir qué hacer con los dañados.
    case notOpen
}

extension Error {
    var isDiskFull: Bool {
        switch self {
        case let error as POSIXError: error.code == .ENOSPC || error.code == .EDQUOT
        case let error as CocoaError: error.code == .fileWriteOutOfSpace
        default: false
        }
    }
}
