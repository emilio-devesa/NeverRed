import Foundation
import NeverRedCore
import NeverRedMarket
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

extension SimulationIssue {
    var message: LocalizedStringResource {
        switch self {
        case .amount(let error): error.message
        case .simulation(.amountOutOfRange): .issueSimulationAmount
        case .simulation(.contributionOutOfRange): .issueSimulationContribution
        case .rate, .simulation(.rateOutOfRange): .issueSimulationRate
        case .years, .simulation(.yearsOutOfRange): .issueSimulationYears
        case .simulation(.resultTooLarge): .issueSimulationLarge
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
        case .store(.snapshotFailed(isDiskFull: true)): .changeSnapshotDiskFull
        case .store(.snapshotFailed): .changeSnapshotFailed
        case .store(.invalidSnapshot), .store(.unknownSnapshot): .changeSnapshotInvalid
        case .store: .saveFailed
        }
    }
}

extension Snapshot.Reason {
    var name: LocalizedStringResource {
        switch self {
        case .automatic: .historyReasonAutomatic
        case .beforeImport: .historyReasonImport
        case .beforeRestore: .historyReasonRestore
        }
    }
}

extension ImportError {
    var message: LocalizedStringResource {
        switch self {
        case .unreadable: .importErrorUnreadable
        case .tooLarge: .importErrorLarge
        case .unknownFormat: .importErrorFormat
        case .unsupportedVersion: .importErrorVersion
        case .unsupportedUnit: .importErrorUnit
        case .empty: .importErrorEmpty
        case .invalid(let item, let reason):
            .importErrorItem(item: item.text, reason: String(localized: reason.message))
        }
    }
}

extension ImportError.Item {
    /// «Asiento 3 del archivo, «Compra»». El nombre viene de un archivo ajeno:
    /// se recorta para que no ocupe la pantalla.
    fileprivate var text: String {
        let (kind, name): (LocalizedStringResource, String) =
            switch self {
            case .account(let position, let name): (.importItemAccount(position: position), name)
            case .entry(let position, let name): (.importItemEntry(position: position), name)
            case .template(let position, let name): (.importItemTemplate(position: position), name)
            case .budget(let account): (.importItemBudget, account)
            case .currency: (.importItemCurrency, "")
            case .ledger: (.importItemLedger, "")
            }
        let title = String(localized: kind)
        return name.hasText ? "\(title), «\(name.prefix(60))»" : title
    }
}

extension ImportError.Reason {
    fileprivate var message: LocalizedStringResource {
        switch self {
        case .malformed: .importReasonMalformed
        case .invalidDate: .importReasonDate
        case .tooManyDecimals: .importReasonDecimals
        case .duplicated: .importReasonDuplicated
        case .unknownAccount: .importReasonAccount
        // La divisa del archivo aún no se conoce; el euro solo da el símbolo.
        case .rule(let error): error.message(.euro)
        }
    }
}

extension MarketError {
    var message: LocalizedStringResource {
        switch self {
        case .missingKey: .marketErrorMissingKey
        case .malformedKey: .marketErrorMalformedKey
        case .rejectedKey: .marketErrorRejectedKey
        case .keyStorage: .marketErrorKeyStorage
        case .offline: .marketErrorOffline
        case .tooFast: .marketErrorTooFast
        case .dailyLimit: .marketErrorDailyLimit
        case .malformedSymbol: .marketErrorMalformedSymbol
        case .unknownSymbol: .marketErrorUnknownSymbol
        case .tooManySymbols: .marketErrorTooMany(count: MarketContent.maximumSymbols)
        case .unexpectedResponse: .marketErrorUnexpected
        case .storage, .cancelled: .marketErrorStorage
        }
    }
}
