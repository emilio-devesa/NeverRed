/// Apunte en una cuenta. Siempre tiene un importe positivo en un solo lado.
public struct EntryLine: Hashable, Sendable {
    public let account: Account.ID
    public let side: EntrySide
    public let amount: Money

    public init(account: Account.ID, side: EntrySide, amount: Money) throws(LedgerError) {
        guard amount >= .zero else { throw .negativeAmount }
        guard amount <= .maximumAmount else { throw .amountTooLarge }
        guard amount > .zero else { throw .lineWithoutAmount }
        self.account = account
        self.side = side
        self.amount = amount
    }

    /// Crea el apunte desde las dos columnas, como en el editor o en un archivo.
    public init(account: Account.ID, debit: Money, credit: Money) throws(LedgerError) {
        guard debit >= .zero, credit >= .zero else { throw .negativeAmount }
        guard debit == .zero || credit == .zero else { throw .debitAndCreditInLine }
        if debit > .zero {
            try self.init(account: account, side: .debit, amount: debit)
        } else {
            try self.init(account: account, side: .credit, amount: credit)
        }
    }

    public var debit: Money { side == .debit ? amount : .zero }
    public var credit: Money { side == .credit ? amount : .zero }
}

/// Líneas que cuadran: al menos dos, con el mismo total al debe y al haber.
public struct BalancedLines: Hashable, Sendable {
    public let lines: [EntryLine]
    /// Total de cada lado.
    public let total: Money

    public init(_ lines: [EntryLine]) throws(LedgerError) {
        guard lines.count >= 2 else { throw .tooFewLines }
        var debit = Money.zero
        var credit = Money.zero
        for line in lines {
            guard let newDebit = debit.adding(line.debit),
                let newCredit = credit.adding(line.credit)
            else { throw .volumeTooLarge }
            debit = newDebit
            credit = newCredit
        }
        guard debit == credit else { throw .unbalanced(debit: debit, credit: credit) }
        self.lines = lines
        total = debit
    }
}
