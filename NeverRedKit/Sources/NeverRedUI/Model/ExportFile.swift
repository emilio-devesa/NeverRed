import Foundation
import NeverRedCore
import NeverRedStore
import SwiftUI
import UniformTypeIdentifiers

/// Archivo preparado para que el usuario elija dónde guardarlo.
struct ExportFile: FileDocument, Equatable {
    static let readableContentTypes: [UTType] = [.json, .commaSeparatedText]

    /// Nombre propuesto, sin extensión.
    let name: String
    let type: UTType
    let data: Data
    /// Contiene toda la contabilidad actual: cuenta como copia de seguridad.
    var isFullBackup = false

    /// Todos los datos, en el formato de la 2.9.1.
    @concurrent
    static func backup(
        of document: LedgerDocument, named name: String, isCurrent: Bool
    ) async throws(ExportError) -> ExportFile {
        ExportFile(
            name: name, type: .json, data: try ExportCoder.encode(document),
            isFullBackup: isCurrent)
    }

    static func trialBalance(_ ledger: Ledger, on day: CalendarDay) -> ExportFile {
        ExportFile(
            name: "neverred-balance-\(day.iso)", type: .commaSeparatedText,
            data: Data(ledger.trialBalanceCSV().utf8))
    }

    private init(name: String, type: UTType, data: Data, isFullBackup: Bool = false) {
        self.name = name
        self.type = type
        self.data = data
        self.isFullBackup = isFullBackup
    }

    init(configuration: ReadConfiguration) throws {
        // Solo se usa para exportar.
        throw CocoaError(.fileReadUnsupportedScheme)
    }

    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        FileWrapper(regularFileWithContents: data)
    }
}

extension Ledger {
    /// Balance de comprobación para una hoja de cálculo en español: separado
    /// por «;», con coma decimal y con la marca que Excel necesita para las
    /// tildes. Como en la 2.9.1, incluye las cuentas sin movimientos.
    func trialBalanceCSV() -> String {
        let totals = accountTotals()
        let header: [LocalizedStringResource] = [
            .accountCode, .entryAccount, .accountType, .entryDebit, .entryCredit, .csvBalance,
        ]
        var rows = [header.map { String(localized: $0).csvText }]
        for account in accounts {
            let sums = totals[account.id]
            rows.append([
                account.code.csvText, account.name.csvText,
                String(localized: account.type.name).csvText,
                (sums?.debit ?? .zero).csvNumber, (sums?.credit ?? .zero).csvNumber,
                (sums?.balance(for: account.type) ?? .zero).csvNumber,
            ])
        }
        return "\u{FEFF}" + rows.map { $0.joined(separator: ";") + "\r\n" }.joined()
    }
}

extension String {
    /// Entre comillas. Un texto que una hoja de cálculo ejecutaría como fórmula
    /// lleva delante un apóstrofo.
    var csvText: String {
        let formulaStarts: Set<Unicode.Scalar> = ["=", "+", "-", "@", "\t", "\r", "\n"]
        let first = trimmingCharacters(in: .whitespaces).unicodeScalars.first
        let isFormula = [unicodeScalars.first, first].contains {
            $0.map(formulaStarts.contains) ?? false
        }
        return "\"\(isFormula ? "'" : "")\(replacing("\"", with: "\"\""))\""
    }
}

extension Money {
    fileprivate var csvNumber: String {
        let digits = cents.magnitude
        let decimals = digits % 100
        return "\(cents < 0 ? "-" : "")\(digits / 100),\(decimals < 10 ? "0" : "")\(decimals)"
    }
}
