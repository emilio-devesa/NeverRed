import Foundation

/// Cuenta del plan contable.
public struct Account: Identifiable, Hashable, Sendable {
    public typealias ID = Identifier<Account>

    public let id: ID
    public let code: String
    public let name: String
    public let type: AccountType
    /// Archivar solo la oculta de los selectores: sigue contando en los totales.
    public let isArchived: Bool

    public init(
        id: ID, code: String, name: String, type: AccountType, isArchived: Bool = false
    ) throws(LedgerError) {
        guard !name.isBlank else { throw .emptyAccountName }
        self.id = id
        self.code = code
        self.name = name
        self.type = type
        self.isArchived = isArchived
    }
}

extension String {
    var trimmed: String { trimmingCharacters(in: .whitespacesAndNewlines) }
    var isBlank: Bool { trimmed.isEmpty }
}
