/// Por qué no se ha podido completar una operación de mercado.
public enum MarketError: Error, Equatable, Sendable {
    case missingKey
    /// Lo escrito no tiene forma de clave.
    case malformedKey
    /// El proveedor ha rechazado la clave.
    case rejectedKey
    case keyStorage
    /// Sin respuesta: no hay conexión o el proveedor no contesta.
    case offline
    /// Demasiadas consultas seguidas.
    case tooFast
    case dailyLimit
    /// Lo escrito no puede ser un símbolo.
    case malformedSymbol
    case unknownSymbol
    case tooManySymbols
    /// Respuesta que no se entiende o que el plan gratuito no incluye.
    case unexpectedResponse
    /// No se ha podido leer o guardar en el dispositivo.
    case storage
    /// Los datos se borraron mientras se esperaba la respuesta.
    case cancelled

    /// No depende del valor: seguir con los demás fallaría igual.
    public var stopsEverything: Bool {
        switch self {
        case .malformedSymbol, .unknownSymbol, .unexpectedResponse, .tooManySymbols: false
        default: true
        }
    }
}
