import Foundation
import NeverRedCore
import NeverRedStore
import Testing

@testable import NeverRedUI

/// Exportar, importar, restaurar y borrar desde el modelo.
@MainActor
@Suite("Tus datos")
struct DataTests {
    let directory = TemporaryDirectory()
    let clock: TestClock

    init() throws {
        clock = try TestClock()
    }

    private func readyModel(name: String = "Ana") async throws -> AppModel {
        let model = makeModel(directory, clock: clock)
        await model.start()
        var ledger = try sampleLedger()
        try ledger.spend(1250, on: "2026-12-01", "Pan")
        try await model.begin(with: LedgerDocument(ledger: ledger, profileName: name))
        return model
    }

    /// Otra contabilidad, pasada por un archivo.
    private func importedDocument(name: String = "Eva") throws -> ImportedDocument {
        var ledger = try sampleLedger()
        try ledger.spend(999, on: "2025-06-01", "Otro libro")
        let document = LedgerDocument(
            ledger: ledger, profileName: name, currency: try #require(CurrencyCode("USD")))
        return try ExportCoder.decode(ExportCoder.encode(document))
    }

    private func reopened() async -> AppModel {
        let model = makeModel(directory, clock: clock)
        await model.start()
        return model
    }

    @Test func importReplacesEverythingAndCanBeUndone() async throws {
        let imported = try importedDocument()
        var previous: LedgerDocument
        do {
            let model = try await readyModel()
            previous = model.document
            model.navigator.accountsPath = [.account(try model.ledger.id("572"))]
            try await model.accept(imported)
            #expect(model.ledger == imported.document.ledger)
            #expect(model.document.currency.value == "USD")
            // El perfil que ya existía se conserva.
            #expect(model.document.profileName == "Ana")
            #expect(model.navigator.accountsPath.isEmpty)
        }
        let model = await reopened()
        #expect(model.ledger == imported.document.ledger)
        let snapshot = try #require(try await model.snapshots().first)
        #expect(snapshot.reason == .beforeImport)
        #expect(try await model.document(in: snapshot) == previous)

        model.navigator.reportsPath = [.trialBalance]
        try await model.restore(snapshot)
        #expect(model.document == previous)
        #expect(model.navigator.reportsPath.isEmpty)
        #expect(try await model.snapshots().map(\.reason) == [.beforeRestore, .beforeImport])
    }

    @Test func importTakesTheNameWhenThereIsNone() async throws {
        let model = try await readyModel(name: "")
        try await model.accept(importedDocument())
        #expect(model.document.profileName == "Eva")
    }

    @Test func importFromTheWelcomeScreen() async throws {
        let model = makeModel(directory, clock: clock)
        await model.start()
        let imported = try importedDocument()
        try await model.accept(imported)
        #expect(model.phase == .ready)
        #expect(model.document == imported.document)
    }

    /// Sin copia previa no se sustituye nada, ni en memoria ni en el disco.
    @Test func failedReplacementsChangeNothing() async throws {
        let model = try await readyModel()
        try await model.accept(importedDocument())
        let before = model.document
        let content = try Data(contentsOf: directory.document)
        let snapshot = try #require(try await model.snapshots().first)
        let snapshots = directory.ledger.appending(path: "snapshots")
        try FileManager.default.setAttributes(
            [.posixPermissions: 0o500], ofItemAtPath: snapshots.path)
        let expected = AppModel.ChangeError.store(.snapshotFailed(isDiskFull: false))
        await #expect(throws: expected) { try await model.accept(importedDocument(name: "Otra")) }
        await #expect(throws: expected) { try await model.restore(snapshot) }
        try FileManager.default.setAttributes(
            [.posixPermissions: 0o700], ofItemAtPath: snapshots.path)
        #expect(model.document == before)
        #expect(try Data(contentsOf: directory.document) == content)
        let text = String(localized: expected.message(.euro))
        #expect(text.contains("no se ha cambiado nada"))
    }

    @Test func damagedSnapshotsAreReported() async throws {
        let model = try await readyModel()
        try await model.accept(importedDocument())
        let before = model.document
        let snapshot = try #require(try await model.snapshots().first)
        let folder = directory.ledger.appending(path: "snapshots")
        let name = try #require(
            try FileManager.default.contentsOfDirectory(atPath: folder.path).first)
        try Data("{".utf8).write(to: folder.appending(path: name))
        await #expect(throws: AppModel.ChangeError.store(.invalidSnapshot)) {
            try await model.restore(snapshot)
        }
        #expect(model.document == before)
    }

    /// Lo pedido mientras se importa espera y se aplica sobre lo importado.
    @Test func changesWaitForTheImport() async throws {
        let model = try await readyModel()
        let imported = try importedDocument()
        let replacement = Task { try await model.accept(imported) }
        await Task.yield()
        try await model.updateProfile(name: "Bea", currency: .euro)
        try await replacement.value
        #expect(model.document.profileName == "Bea")
        #expect(model.ledger == imported.document.ledger)
    }

    @Test func eraseGoesBackToTheWelcomeScreen() async throws {
        do {
            let model = try await readyModel()
            await model.recordExport()
            try await model.accept(importedDocument())
            model.navigator.section = .reports
            model.navigator.editor = .new
            model.navigator.journal.month = try #require(CalendarMonth(iso: "2020-01"))
            model.navigator.journal.query = "compra"
            try await model.eraseAll()
            #expect(model.phase == .welcome)
            #expect(model.ledger == Ledger())
            #expect(model.document.profileName.isEmpty)
            #expect(model.lastExport == nil)
            #expect(model.navigator.section == .home)
            #expect(model.navigator.editor == nil)
            #expect(model.navigator.journal == JournalFilter(month: model.today.month))
        }
        let model = await reopened()
        #expect(model.phase == .welcome)
        #expect(try await model.snapshots().isEmpty)
        // Y se puede volver a empezar.
        try await model.accept(importedDocument())
        #expect(model.phase == .ready)
    }

    @Test func exportReminder() async throws {
        let exported: Date
        do {
            let model = try await readyModel()
            #expect(model.isExportDue && model.daysSinceExport == nil)
            await model.recordExport()
            #expect(!model.isExportDue && model.daysSinceExport == 0)
            // El almacén usa el reloj real: se cuenta desde lo que apuntó.
            exported = try #require(model.lastExport)
        }
        let limit = exported.addingTimeInterval(30 * 86_400)
        try clock.set(limit.addingTimeInterval(-1).formatted(.iso8601))
        #expect(await !reopened().isExportDue)
        try clock.set(limit.formatted(.iso8601))
        let model = await reopened()
        #expect(model.isExportDue && model.daysSinceExport == 30)
        // Sin asientos no hay nada que recordar.
        let empty = AppModel(store: nil)
        #expect(!empty.isExportDue)
    }

    @Test func backupFile() async throws {
        let model = try await readyModel()
        let file = try await ExportFile.backup(
            of: model.document, named: "neverred-2026-12-15", isCurrent: true)
        #expect(file.type == .json && file.isFullBackup)
        #expect(try ExportCoder.decode(file.data).document == model.document)
        let madrid = try #require(TimeZone(identifier: "Europe/Madrid"))
        #expect(clock.now.exportName(in: madrid) == "neverred-copia-2026-12-15-1300")
    }

    // MARK: Hoja de cálculo

    @Test func trialBalanceForSpreadsheets() throws {
        var ledger = try sampleLedger()
        try ledger.spend(123_456, on: "2026-12-01", "Compra")
        let file = ExportFile.trialBalance(ledger, on: try day("2026-12-15"))
        #expect(file.name == "neverred-balance-2026-12-15")
        // La marca inicial es lo que hace que Excel lea bien las tildes.
        #expect(file.data.prefix(3) == Data([0xEF, 0xBB, 0xBF]))
        let lines = ledger.trialBalanceCSV().dropFirst().components(separatedBy: "\r\n")
        #expect(lines.first == #""Código";"Cuenta";"Tipo";"Debe";"Haber";"Saldo""#)
        #expect(lines.contains(#""572";"Banco cuenta principal";"Activo";1000,00;1234,56;-234,56"#))
        // También las cuentas sin movimientos, como en la 2.9.1.
        #expect(lines.contains(#""604";"Salud";"Gasto";0,00;0,00;0,00"#))
        #expect(lines.count == ledger.accounts.count + 2)
        #expect(lines.last == "")
    }

    @Test(arguments: [
        ("Comida", #""Comida""#), (#"Bar "El ; 5""#, #""Bar ""El ; 5""""#),
        ("=1+1", #""'=1+1""#), ("+34", #""'+34""#), ("-5", #""'-5""#),
        ("@SUM(A1)", #""'@SUM(A1)""#),
        ("  =1+1", #""'  =1+1""#), ("\t=1", "\"'\t=1\""), ("A=1", #""A=1""#), ("", #""""#),
    ])
    func formulasAreNeutralized(text: String, expected: String) {
        #expect(text.csvText == expected)
    }

    // MARK: Avisos

    @Test func everyImportErrorHasAMessage() {
        let entry = ImportError.Item.entry(position: 3, description: "Compra")
        let errors: [ImportError] = [
            .unreadable, .tooLarge, .unknownFormat, .unsupportedVersion, .unsupportedUnit, .empty,
            .invalid(entry, .malformed), .invalid(entry, .invalidDate),
            .invalid(entry, .tooManyDecimals), .invalid(entry, .duplicated),
            .invalid(entry, .unknownAccount), .invalid(entry, .rule(.amountTooLarge)),
            .invalid(.account(position: 3, name: ""), .malformed),
            .invalid(.template(position: 3, description: ""), .malformed),
            .invalid(.budget(account: "Ocio"), .malformed), .invalid(.currency, .malformed),
            .invalid(.ledger, .rule(.volumeTooLarge)),
        ]
        let texts = errors.map { String(localized: $0.message) }
        #expect(Set(texts).count == errors.count)
        #expect(texts.allSatisfy { $0.contains(" ") && $0.hasSuffix(".") && !$0.contains("..") })
        #expect(
            texts[8] == "Asiento 3 del archivo, «Compra». Hay un importe con más de dos decimales.")
        // Un nombre enorme no llena la pantalla.
        let long = ImportError.invalid(
            .entry(position: 1, description: String(repeating: "a", count: 5000)), .malformed)
        #expect(String(localized: long.message).count < 150)
    }
}
