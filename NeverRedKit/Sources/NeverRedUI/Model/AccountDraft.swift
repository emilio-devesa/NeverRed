import NeverRedCore

/// Cuenta tal como se está escribiendo.
struct AccountDraft: Equatable {
    var name = ""
    var code = ""
    var type = AccountType.asset

    init() {}

    init(_ account: Account) {
        name = account.name
        code = account.code
        type = account.type
    }

    func account(id: Account.ID, isArchived: Bool) throws(LedgerError) -> Account {
        try Account(
            id: id, code: code.trimmed, name: name.trimmed, type: type, isArchived: isArchived)
    }

    /// Lo que falta por corregir, o `nil` si se puede guardar.
    var issue: DraftIssue? { name.hasText ? nil : .missingAccountName }
}

/// Límite mensual de una cuenta de gasto tal como se está escribiendo.
struct BudgetDraft: Equatable {
    var amount = ""

    /// `nil` quita el límite.
    func limit() throws(DraftIssue) -> Money? {
        guard let limit = try amount.optionalMoney(), limit > .zero else { return nil }
        return limit
    }

    var issue: DraftIssue? {
        do {
            _ = try limit()
            return nil
        } catch {
            return error
        }
    }
}
