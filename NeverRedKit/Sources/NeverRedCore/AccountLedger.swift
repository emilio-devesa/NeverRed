/// Mayor de una cuenta: sus movimientos con el saldo después de cada uno.
public struct AccountLedger: Equatable, Sendable {
    public struct Movement: Equatable, Sendable {
        public let entry: Entry
        public let line: EntryLine
        public let balance: Money
    }

    /// Saldo anterior al periodo; cero si abarca todo el libro.
    public let opening: Money
    public let movements: [Movement]
    public let closing: Money
}

extension Ledger {
    /// Mayor de todo el libro o de un mes, con el saldo anterior arrastrado.
    /// `nil` si la cuenta no existe.
    public func accountLedger(
        for id: Account.ID, in month: CalendarMonth? = nil
    ) -> AccountLedger? {
        guard let account = account(id) else { return nil }
        var opening = Money.zero
        var balance = Money.zero
        var movements: [AccountLedger.Movement] = []
        for entry in entries {
            if let month, entry.day.month > month { break }
            let isPrevious = month.map { entry.day.month < $0 } ?? false
            for line in entry.lines where line.account == id {
                if line.side == account.type.normalSide {
                    balance += line.amount
                } else {
                    balance = balance - line.amount
                }
                if !isPrevious {
                    movements.append(.init(entry: entry, line: line, balance: balance))
                }
            }
            if isPrevious { opening = balance }
        }
        return AccountLedger(opening: opening, movements: movements, closing: balance)
    }
}
