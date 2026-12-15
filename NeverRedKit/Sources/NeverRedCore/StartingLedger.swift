/// Cuentas del plan base que la app usa como propuesta inicial.
///
/// Se reconocen por el código. El usuario puede cambiarlas o borrarlas.
public enum BaseAccountCode {
    public static let cash = "570"
    public static let bank = "572"
    public static let savings = "573"
    public static let creditCard = "520"
    public static let openingCapital = "101"
    public static let salary = "700"
    public static let groceries = "601"
}

extension Account {
    /// Plan de cuentas con el que empieza cada usuario, igual que en la 2.9.1.
    /// Los identificadores son nuevos en cada llamada.
    public static func basePlan() throws(LedgerError) -> [Account] {
        let plan: [(code: String, name: String, type: AccountType)] = [
            (BaseAccountCode.cash, "Caja · Efectivo", .asset),
            (BaseAccountCode.bank, "Banco cuenta principal", .asset),
            (BaseAccountCode.savings, "Ahorros", .asset),
            (BaseAccountCode.creditCard, "Tarjeta de crédito", .liability),
            ("521", "Préstamos por pagar", .liability),
            (BaseAccountCode.openingCapital, "Capital inicial", .equity),
            (BaseAccountCode.salary, "Sueldos y salarios", .income),
            ("701", "Ingresos extra", .income),
            ("600", "Alquiler / Vivienda", .expense),
            (BaseAccountCode.groceries, "Comida y supermercado", .expense),
            ("602", "Transporte", .expense),
            ("603", "Ocio y suscripciones", .expense),
            ("604", "Salud", .expense),
        ]
        var accounts: [Account] = []
        for item in plan {
            accounts.append(
                try Account(id: .random(), code: item.code, name: item.name, type: item.type))
        }
        return accounts
    }
}

extension Ledger {
    /// Añade las cuentas del plan base que falten y las devuelve.
    ///
    /// Como en la 2.9.1, una cuenta falta si ninguna tiene su código y su
    /// nombre. No cambia ni recupera las que ya existen.
    @discardableResult
    public mutating func addMissingBaseAccounts() throws(LedgerError) -> [Account] {
        let missing = try Account.basePlan().filter { base in
            !accounts.contains { $0.code == base.code && $0.name == base.name }
        }
        for account in missing { try addAccount(account) }
        return missing
    }

    /// Libro nuevo con el plan base y, si hay saldos, un asiento de apertura.
    ///
    /// La diferencia entre lo que se tiene y lo que se debe va a Capital
    /// inicial: al haber si es positiva y al debe si es negativa. La 2.9.1
    /// omitía esa línea en el segundo caso y el asiento quedaba descuadrado.
    public static func starting(
        cash: Money, bank: Money, debt: Money, on day: CalendarDay, description: String
    ) throws(LedgerError) -> Ledger {
        let accounts = try Account.basePlan()
        var ledger = try Ledger(accounts: accounts)
        guard let owned = cash.adding(bank) else { throw .amountTooLarge }
        let capital = Money(cents: owned.cents - debt.cents)
        let amounts: [(code: String, debit: Money, credit: Money)] = [
            (BaseAccountCode.cash, cash, .zero),
            (BaseAccountCode.bank, bank, .zero),
            (BaseAccountCode.creditCard, .zero, debt),
            (
                BaseAccountCode.openingCapital, max(.zero, .zero - capital), max(.zero, capital)
            ),
        ]
        var lines: [EntryLine] = []
        for (account, item) in amounts.flatMap({ item in
            accounts.filter { $0.code == item.code }.map { ($0, item) }
        }) where item.debit != .zero || item.credit != .zero {
            lines.append(
                try EntryLine(account: account.id, debit: item.debit, credit: item.credit))
        }
        if !lines.isEmpty {
            try ledger.addEntry(
                day: day, description: description, content: BalancedLines(lines))
        }
        return ledger
    }
}
