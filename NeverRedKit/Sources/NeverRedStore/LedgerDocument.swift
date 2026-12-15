import NeverRedCore

/// Todo lo que la app guarda del usuario.
public struct LedgerDocument: Equatable, Sendable {
    public var ledger: Ledger
    public var profileName: String
    public var currency: CurrencyCode

    public init(ledger: Ledger, profileName: String = "", currency: CurrencyCode = .euro) {
        self.ledger = ledger
        self.profileName = profileName
        self.currency = currency
    }

    /// Sin cuentas ni asientos no hay nada que merezca una copia.
    var isEmpty: Bool { ledger.accounts.isEmpty && ledger.entries.isEmpty }
}
