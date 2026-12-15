import Foundation
import NeverRedCore
import NeverRedStore

extension DraftIssue {
    func message(_ currency: CurrencyCode) -> LocalizedStringResource {
        switch self {
        case .missingDescription: .issueDescription
        case .missingAccountName: .issueAccountName
        case .missingAccount: .issueAccount
        case .missingAmount: .issueAmountMissing
        case .sameAccount: .issueSameAccount
        case .amount(let error): error.message
        case .ledger(let error): error.message(currency)
        }
    }
}

extension MoneyInputError {
    var message: LocalizedStringResource {
        switch self {
        case .empty: .issueAmountMissing
        case .malformed: .issueAmountMalformed
        case .negative: .issueAmountNegative
        case .ambiguousSeparator: .issueAmountAmbiguous
        case .tooManyDecimals: .issueAmountDecimals
        case .tooLarge: .issueAmountLarge
        }
    }
}

extension LedgerError {
    func message(_ currency: CurrencyCode) -> LocalizedStringResource {
        switch self {
        case .tooFewLines: .issueLines
        case .unbalanced(let debit, let credit):
            .issueUnbalanced(
                debit: debit.formatted(currency), credit: credit.formatted(currency))
        case .emptyDescription: .issueDescription
        case .emptyAccountName: .issueAccountName
        case .templateAlreadyExists: .issueTemplateExists
        case .amountTooLarge, .volumeTooLarge: .issueAmountLarge
        default: .issueUnexpected
        }
    }
}

extension AppModel.ChangeError {
    func message(_ currency: CurrencyCode) -> LocalizedStringResource {
        switch self {
        case .draft(let issue): issue.message(currency)
        case .ledger(let error): error.message(currency)
        case .store(.writeFailed(isDiskFull: true)): .saveDiskFull
        case .store: .saveFailed
        }
    }
}
