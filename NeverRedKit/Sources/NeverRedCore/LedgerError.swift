/// Motivo por el que un dato contable no es válido o una operación no procede.
public enum LedgerError: Error, Equatable, Sendable {
    // Líneas y asientos
    case negativeAmount
    case amountTooLarge
    case debitAndCreditInLine
    case lineWithoutAmount
    case tooFewLines
    case unbalanced(debit: Money, credit: Money)
    case emptyDescription
    case invalidEntryNumber(Int)
    /// La suma de todos los asientos supera `Ledger.maximumVolume`.
    case volumeTooLarge

    // Cuentas, plantillas y presupuestos
    case emptyAccountName
    case invalidTemplateDay(Int)
    case budgetNotPositive(Account.ID)
    case budgetForNonExpenseAccount(Account.ID)
    case templateAlreadyExists(RecurringTemplate.ID)

    // Referencias
    case unknownAccount(Account.ID)
    case unknownEntry(Entry.ID)
    case unknownTemplate(RecurringTemplate.ID)
    case duplicateAccount(Account.ID)
    case duplicateEntry(Entry.ID)
    case duplicateTemplate(RecurringTemplate.ID)
}
