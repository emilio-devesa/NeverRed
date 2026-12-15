import Foundation
import NeverRedCore
import Synchronization
import Testing

@testable import NeverRedStore

/// Carpeta temporal propia de cada prueba. Se borra al terminar.
final class TemporaryDirectory: Sendable {
    let url = FileManager.default.temporaryDirectory
        .appending(path: "neverred-store-\(UUID().uuidString)", directoryHint: .isDirectory)

    deinit { try? FileManager.default.removeItem(at: url) }

    var ledger: URL { url.appending(path: "Ledger", directoryHint: .isDirectory) }
    var document: URL { ledger.appending(path: "data.json") }
    var snapshots: URL { ledger.appending(path: "snapshots", directoryHint: .isDirectory) }
    var damaged: URL { ledger.appending(path: "damaged", directoryHint: .isDirectory) }

    func names(in folder: URL) throws -> [String] {
        try DiskFiles().files(in: folder).map(\.name).sorted()
    }

    /// Todos los archivos que quedan, sin contar el del bloqueo.
    func allFiles() -> [String] {
        let files = FileManager.default.enumerator(at: url, includingPropertiesForKeys: nil)
        return (files?.allObjects as? [URL] ?? [])
            .filter { !$0.hasDirectoryPath && $0.lastPathComponent != "data.lock" }
            .map(\.lastPathComponent)
    }

    /// Espera a que el almacén anterior suelte el bloqueo. Al salir de su
    /// ámbito, un actor puede tardar un momento en liberarse.
    func waitUntilReleased() async throws {
        for _ in 0..<200 {
            do {
                _ = try InstanceLock(at: url.appending(path: "data.lock"))
                return
            } catch InstanceLock.Failure.busy {
                try await Task.sleep(for: .milliseconds(10))
            } catch {
                return
            }
        }
        Issue.record("El almacén anterior sigue abierto")
    }
}

/// Reloj que avanza solo cuando lo pide la prueba.
final class TestClock: Sendable {
    private let current: Mutex<Date>

    init(_ date: Date = Date(timeIntervalSince1970: 1_800_000_000)) {
        current = Mutex(date)
    }

    var now: Date { current.withLock { $0 } }

    func advance(hours: Double) {
        current.withLock { $0 += hours * 3600 }
    }
}

func makeStore(
    in directory: TemporaryDirectory, files: any StoreFiles = DiskFiles(),
    clock: TestClock = TestClock()
) -> LedgerStore {
    LedgerStore(directory: directory.url, files: files, now: { clock.now }, timeZone: { .gmt })
}

/// Documento sintético con `count` asientos.
func sampleDocument(entries count: Int, name: String = "Prueba") throws -> LedgerDocument {
    let bank = try #require(Account.ID("banco"))
    let food = try #require(Account.ID("comida"))
    var ledger = try Ledger(accounts: [
        Account(id: bank, code: "572", name: "Banco «ñ» /\"", type: .asset),
        Account(id: food, code: "601", name: "Comida 🍎", type: .expense, isArchived: true),
    ])
    for number in 0..<count {
        let amount = Money(cents: Int64(number) + 1)
        try ledger.addEntry(
            id: #require(Entry.ID("e\(number)")), day: #require(CalendarDay(iso: "2026-12-15")),
            description: "Compra \(number)",
            content: BalancedLines([
                EntryLine(account: food, side: .debit, amount: amount),
                EntryLine(account: bank, side: .credit, amount: amount),
            ]))
    }
    return LedgerDocument(ledger: ledger, profileName: name)
}

/// Disco que falla a partir de una operación, como si el proceso muriera o el
/// volumen se llenara en ese punto.
final class FaultyFiles: StoreFiles {
    enum Mode {
        /// Solo falla esa operación; las siguientes funcionan.
        case once
        /// Nada vuelve a funcionar: equivale a un cierre del proceso.
        case crash
    }

    private let disk = DiskFiles()
    private let failingOperation: Int
    private let mode: Mode
    private let code: POSIXErrorCode
    private let counter = Mutex(0)

    init(failingAt operation: Int, mode: Mode, code: POSIXErrorCode = .EIO) {
        failingOperation = operation
        self.mode = mode
        self.code = code
    }

    var operationCount: Int { counter.withLock { $0 } }

    private func check(_ partial: () throws -> Void = {}) throws {
        let current = counter.withLock {
            $0 += 1
            return $0
        }
        guard current == failingOperation || (mode == .crash && current > failingOperation) else {
            return
        }
        if current == failingOperation { try partial() }
        throw POSIXError(code)
    }

    func createDirectory(at url: URL) throws {
        try check()
        try disk.createDirectory(at: url)
    }

    func contents(of url: URL) throws -> Data? {
        try check()
        return try disk.contents(of: url)
    }

    func files(in url: URL) throws -> [StoredFile] {
        try check()
        return try disk.files(in: url)
    }

    func write(_ data: Data, to url: URL) throws {
        // El fallo deja escrita solo la primera mitad.
        try check { try disk.write(data.prefix(data.count / 2), to: url) }
        try disk.write(data, to: url)
    }

    func move(_ source: URL, to destination: URL) throws {
        try check()
        try disk.move(source, to: destination)
    }

    func synchronizeDirectory(at url: URL) throws {
        try check()
        try disk.synchronizeDirectory(at: url)
    }

    func remove(_ url: URL) throws {
        try check()
        try disk.remove(url)
    }
}
