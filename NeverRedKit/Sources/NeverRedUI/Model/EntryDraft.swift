import Foundation
import NeverRedCore
import NeverRedStore

/// Por qué un borrador todavía no se puede guardar.
enum DraftIssue: Error, Equatable {
    case missingDescription
    case missingAccountName
    case missingAccount
    case missingAmount
    case sameAccount
    case amount(MoneyInputError)
    case ledger(LedgerError)
}

/// Borrador que se puede convertir en un asiento.
protocol SavableDraft {
    var day: CalendarDay { get }
    var description: String { get }
    /// Líneas listas para guardar.
    func content() throws(DraftIssue) -> BalancedLines
}

extension SavableDraft {
    /// Lo primero que falta por corregir, o `nil` si se puede guardar.
    var issue: DraftIssue? {
        do {
            _ = try content()
        } catch {
            return error
        }
        return description.hasText ? nil : .missingDescription
    }
}

/// Asiento completo tal como se está escribiendo.
struct EntryDraft: SavableDraft, Equatable {
    struct Line: Identifiable, Equatable {
        let id = UUID()
        var account: Account.ID?
        var side: EntrySide
        var amount = ""
    }

    var day: CalendarDay
    var description = ""
    var lines: [Line]

    /// Borrador vacío: un gasto al debe y un activo al haber.
    init(day: CalendarDay, ledger: Ledger) {
        self.day = day
        lines = [
            Line(account: ledger.suggestedAccount(.expense), side: .debit),
            Line(account: ledger.suggestedAccount(.asset), side: .credit),
        ]
    }

    /// Borrador con el contenido de un asiento, para cambiarlo o duplicarlo.
    init(entry: Entry, day: CalendarDay, description: String, separator: String) {
        self.day = day
        self.description = description
        lines = entry.lines.map {
            Line(
                account: $0.account, side: $0.side,
                amount: $0.amount.inputText(separator: separator))
        }
    }

    /// Suma de los importes correctos de un lado. `nil` si no cabe.
    func total(_ side: EntrySide) -> Money? {
        lines.filter { $0.side == side }.reduce(.zero) { sum, line in
            sum?.adding((try? Money(userInput: line.amount)) ?? .zero)
        }
    }

    /// Como en la 2.9.1, las líneas sin importe se ignoran.
    func content() throws(DraftIssue) -> BalancedLines {
        var result: [EntryLine] = []
        for line in lines {
            guard let amount = try line.amount.optionalMoney(), amount > .zero else { continue }
            guard let account = line.account else { throw .missingAccount }
            do {
                result.append(try EntryLine(account: account, side: line.side, amount: amount))
            } catch {
                throw .ledger(error)
            }
        }
        do {
            return try BalancedLines(result)
        } catch {
            throw .ledger(error)
        }
    }
}

/// Gasto, ingreso o transferencia con un solo importe.
struct QuickEntryDraft: SavableDraft, Equatable {
    enum Kind: CaseIterable {
        case expense
        case income
        case transfer

        /// Tipos de cuenta de los que puede salir el dinero.
        var sourceTypes: [AccountType] {
            switch self {
            case .expense, .transfer: [.asset, .liability]
            case .income: [.income]
            }
        }

        /// Tipos de cuenta a los que puede ir.
        var destinationTypes: [AccountType] {
            switch self {
            case .expense: [.expense]
            case .income: [.asset]
            case .transfer: [.asset, .liability]
            }
        }
    }

    let kind: Kind
    var day: CalendarDay
    var amount = ""
    var description = ""
    var source: Account.ID?
    var destination: Account.ID?

    init(kind: Kind, day: CalendarDay, ledger: Ledger) {
        self.kind = kind
        self.day = day
        switch kind {
        case .expense:
            source = ledger.suggestedAccount(.asset, code: BaseAccountCode.bank)
            destination = ledger.suggestedAccount(.expense, code: BaseAccountCode.groceries)
        case .income:
            source = ledger.suggestedAccount(.income, code: BaseAccountCode.salary)
            destination = ledger.suggestedAccount(.asset, code: BaseAccountCode.bank)
        case .transfer:
            source = ledger.suggestedAccount(.asset, code: BaseAccountCode.bank)
            destination = ledger.suggestedAccount(.asset, code: BaseAccountCode.savings)
        }
    }

    /// El dinero sale por el haber del origen y entra por el debe del destino.
    func content() throws(DraftIssue) -> BalancedLines {
        guard let amount = try amount.optionalMoney(), amount > .zero else { throw .missingAmount }
        guard let source, let destination else { throw .missingAccount }
        guard source != destination else { throw .sameAccount }
        do {
            return try BalancedLines([
                EntryLine(account: destination, side: .debit, amount: amount),
                EntryLine(account: source, side: .credit, amount: amount),
            ])
        } catch {
            throw .ledger(error)
        }
    }
}

/// Datos de la bienvenida.
struct WelcomeDraft: Equatable {
    var name = ""
    var currency = CurrencyCode.euro
    var cash = ""
    var bank = ""
    var debt = ""

    func document(
        on day: CalendarDay, openingDescription: String
    ) throws(DraftIssue) -> LedgerDocument {
        let cash = try cash.optionalMoney() ?? .zero
        let bank = try bank.optionalMoney() ?? .zero
        let debt = try debt.optionalMoney() ?? .zero
        do {
            let ledger = try Ledger.starting(
                cash: cash, bank: bank, debt: debt, on: day, description: openingDescription)
            return LedgerDocument(ledger: ledger, profileName: name.trimmed, currency: currency)
        } catch {
            throw .ledger(error)
        }
    }
}

extension Ledger {
    /// Cuenta que se propone al empezar un asiento: la de ese código si sigue
    /// en uso, o la primera de su tipo.
    func suggestedAccount(_ type: AccountType, code: String? = nil) -> Account.ID? {
        let candidates = accounts.filter { $0.type == type && !$0.isArchived }
        return (candidates.first { $0.code == code } ?? candidates.first)?.id
    }

    /// Cuentas que se pueden elegir. Las archivadas no aparecen, salvo la que
    /// ya está puesta: editar un asiento antiguo no debe cambiarle la cuenta.
    func selectableAccounts(
        _ types: [AccountType] = AccountType.allCases, keeping selected: Account.ID?
    ) -> [Account] {
        accounts.filter { types.contains($0.type) && (!$0.isArchived || $0.id == selected) }
    }
}

extension String {
    var trimmed: String { trimmingCharacters(in: .whitespacesAndNewlines) }
    var hasText: Bool { !trimmed.isEmpty }

    /// Contiene ese texto, sin distinguir mayúsculas ni acentos.
    func matches(_ query: String) -> Bool { localizedStandardContains(query.trimmed) }

    /// Importe escrito, o `nil` si el campo está vacío.
    func optionalMoney() throws(DraftIssue) -> Money? {
        do {
            return try Money(userInput: self)
        } catch .empty {
            return nil
        } catch {
            throw .amount(error)
        }
    }
}
