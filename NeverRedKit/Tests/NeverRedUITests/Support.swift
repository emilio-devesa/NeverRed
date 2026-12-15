import Foundation
import NeverRedCore
import NeverRedStore
import Synchronization
import Testing

@testable import NeverRedUI

/// Carpeta temporal propia de cada prueba. Se borra al terminar.
final class TemporaryDirectory: Sendable {
    let url = FileManager.default.temporaryDirectory
        .appending(path: "neverred-ui-\(UUID().uuidString)", directoryHint: .isDirectory)

    deinit {
        try? setWritable(true)
        try? FileManager.default.removeItem(at: url)
    }

    var ledger: URL { url.appending(path: "Ledger", directoryHint: .isDirectory) }
    var document: URL { ledger.appending(path: "data.json") }

    /// Sin permiso de escritura, todos los guardados fallan.
    func setWritable(_ isWritable: Bool) throws {
        try FileManager.default.setAttributes(
            [.posixPermissions: isWritable ? 0o700 : 0o500], ofItemAtPath: ledger.path)
    }
}

final class TestClock: Sendable {
    private let current: Mutex<Date>

    init(_ iso: String = "2026-12-15T12:00:00Z") throws {
        current = Mutex(try Date(iso, strategy: .iso8601))
    }

    var now: Date { current.withLock { $0 } }

    func set(_ iso: String) throws {
        let date = try Date(iso, strategy: .iso8601)
        current.withLock { $0 = date }
    }
}

@MainActor
func makeModel(_ directory: TemporaryDirectory, clock: TestClock) -> AppModel {
    AppModel(
        store: LedgerStore(directory: directory.url), lock: makeLock(), now: { clock.now },
        timeZone: { .gmt })
}

/// Bloqueo desactivado que no toca las preferencias ni la identificación reales.
@MainActor
func makeLock() -> AppLock {
    AppLock(setting: NoLockSetting(), authenticator: DemoAuthenticator())
}

private final class NoLockSetting: LockSetting {
    var isOn = false
}

func day(_ iso: String) throws -> CalendarDay { try #require(CalendarDay(iso: iso)) }
func month(_ iso: String) throws -> CalendarMonth { try #require(CalendarMonth(iso: iso)) }

/// Libro del plan base con 1.000 € en el banco.
func sampleLedger() throws -> Ledger {
    try Ledger.starting(
        cash: .zero, bank: Money(cents: 100_000), debt: .zero, on: day("2026-11-01"),
        description: "Apertura")
}

extension Ledger {
    func id(_ code: String) throws -> Account.ID {
        try #require(accounts.first { $0.code == code }?.id)
    }

    /// Gasto en comida pagado con el banco.
    @discardableResult
    mutating func spend(_ cents: Int64, on iso: String, _ description: String) throws -> Entry {
        try move(cents, from: "572", to: "601", on: iso, description)
    }

    /// Asiento entre dos cuentas, por sus códigos: del haber al debe.
    @discardableResult
    mutating func move(
        _ cents: Int64, from credit: String, to debit: String, on iso: String,
        _ description: String = "Asiento"
    ) throws -> Entry {
        try addEntry(
            day: day(iso), description: description,
            content: BalancedLines([
                EntryLine(account: id(debit), side: .debit, amount: Money(cents: cents)),
                EntryLine(account: id(credit), side: .credit, amount: Money(cents: cents)),
            ]))
    }
}
