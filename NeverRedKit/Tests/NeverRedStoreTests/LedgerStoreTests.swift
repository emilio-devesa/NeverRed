import Foundation
import NeverRedCore
import Testing

@testable import NeverRedStore

@Suite("Almacén")
struct LedgerStoreTests {
    let directory = TemporaryDirectory()
    let clock = TestClock()

    private func openStore() async throws -> LedgerStore {
        let store = makeStore(in: directory, clock: clock)
        _ = try await store.open()
        return store
    }

    private func reopen() async throws -> StoreOpening {
        try await makeStore(in: directory, clock: clock).open()
    }

    // MARK: Apertura y guardado

    @Test func firstLaunchThenLoad() async throws {
        let document = try sampleDocument(entries: 2)
        do {
            let store = makeStore(in: directory, clock: clock)
            await #expect(throws: StoreError.notOpen) { try await store.save(document) }
            #expect(try await store.open() == .firstLaunch)
            #expect(try await store.save(document).isSnapshotMissing == false)
        }
        #expect(try await reopen() == .loaded(document))
        #expect(directory.allFiles() == ["data.json"])
    }

    @Test func filesAreOnlyForTheUser() async throws {
        let store = try await openStore()
        try await store.save(sampleDocument(entries: 1))
        try await store.save(sampleDocument(entries: 2))
        let copy = try #require(try directory.names(in: directory.snapshots).first)
        for (url, expected) in [
            (directory.document, 0o600), (directory.snapshots.appending(path: copy), 0o600),
            (directory.url, 0o700), (directory.ledger, 0o700), (directory.snapshots, 0o700),
        ] {
            let attributes = try FileManager.default.attributesOfItem(atPath: url.path)
            #expect(attributes[.posixPermissions] as? Int == expected, "\(url.lastPathComponent)")
        }
    }

    @Test func savingTheSameDocumentWritesNothing() async throws {
        let store = try await openStore()
        let document = try sampleDocument(entries: 1)
        try await store.save(document)
        clock.advance(hours: 2)
        try await store.save(document)
        #expect(try await store.snapshots().isEmpty)
    }

    @Test func newerVersionIsLeftUntouched() async throws {
        let store = try await openStore()
        try await store.save(sampleDocument(entries: 1))
        try await store.save(sampleDocument(entries: 2))
        let newer = Data(#"{"format":"neverred-ledger","version":9}"#.utf8)
        try newer.write(to: directory.document)
        await #expect(throws: StoreError.newerVersion(9)) { try await store.open() }
        let document = try sampleDocument(entries: 3)
        await #expect(throws: StoreError.notOpen) { try await store.save(document) }
        await #expect(throws: StoreError.notOpen) { try await store.startOver(with: document) }
        await #expect(throws: StoreError.notOpen) { try await store.eraseAll() }
        #expect(try Data(contentsOf: directory.document) == newer)
    }

    /// Con el iPhone sin desbloquear el archivo existe pero no se puede leer.
    /// Tratarlo como dañado perdería los últimos cambios.
    @Test func unreadableDataIsNotDamage() async throws {
        let document = try sampleDocument(entries: 2)
        let store = try await openStore()
        try await store.save(sampleDocument(entries: 1))
        try await store.save(document)
        let path = directory.document.path
        try FileManager.default.setAttributes([.posixPermissions: 0], ofItemAtPath: path)
        await #expect(throws: StoreError.unreadable) { try await store.open() }
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: path)
        #expect(try await store.open() == .loaded(document))
        #expect(try directory.names(in: directory.damaged).isEmpty)
    }

    @Test func standardDirectoryIsNotTheLegacyOne() throws {
        let name = try LedgerStore.standardDirectory().lastPathComponent
        #expect(name == "io.github.emilio-devesa.neverred")
    }

    // MARK: Copias

    @Test func automaticSnapshotsAreHourly() async throws {
        let store = try await openStore()
        try await store.save(sampleDocument(entries: 1))
        #expect(try await store.snapshots().isEmpty)  // No había nada que copiar.

        try await store.save(sampleDocument(entries: 2))
        clock.advance(hours: 0.99)
        try await store.save(sampleDocument(entries: 3))
        #expect(try await store.snapshots().count == 1)
        clock.advance(hours: 0.01)
        try await store.save(sampleDocument(entries: 4))

        let snapshots = try await store.snapshots()
        #expect(snapshots.map(\.id) == [2, 1])
        #expect(snapshots.map(\.reason) == [.automatic, .automatic])
        // Cada copia guarda el estado anterior al cambio.
        #expect(try await store.document(in: snapshots[0]) == sampleDocument(entries: 3))
        #expect(try await store.document(in: snapshots[1]) == sampleDocument(entries: 1))
    }

    @Test func emptyDocumentsAreNotCopied() async throws {
        let store = try await openStore()
        try await store.save(LedgerDocument(ledger: Ledger()))
        try await store.replaceByImport(sampleDocument(entries: 1))
        #expect(try await store.snapshots().isEmpty)
    }

    @Test func importKeepsThePreviousState() async throws {
        let store = try await openStore()
        let before = try sampleDocument(entries: 2)
        let imported = try sampleDocument(entries: 5, name: "Otro")
        try await store.save(before)
        try await store.replaceByImport(imported)
        let snapshot = try #require(try await store.snapshots().first)
        #expect(snapshot.reason == .beforeImport)
        #expect(try await store.document(in: snapshot) == before)
        #expect(try await store.open() == .loaded(imported))
    }

    @Test func restoringCanBeUndone() async throws {
        let store = try await openStore()
        let first = try sampleDocument(entries: 1)
        let second = try sampleDocument(entries: 2)
        try await store.save(first)
        try await store.save(second)
        let copy = try #require(try await store.snapshots().first)
        #expect(try await store.restore(copy) == first)
        #expect(try await store.open() == .loaded(first))
        let undo = try #require(try await store.snapshots().first)
        #expect(undo.reason == .beforeRestore)
        #expect(try await store.restore(undo) == second)
    }

    @Test func invalidSnapshotsChangeNothing() async throws {
        let store = try await openStore()
        let current = try sampleDocument(entries: 2)
        try await store.save(sampleDocument(entries: 1))
        try await store.save(current)
        let snapshot = try #require(try await store.snapshots().first)
        let url = directory.snapshots.appending(path: snapshot.fileName)
        let empty = try DocumentCoder.encode(LedgerDocument(ledger: Ledger()))
        for content in [Data("{}".utf8), empty] {
            try content.write(to: url)
            await #expect(throws: StoreError.invalidSnapshot) { try await store.restore(snapshot) }
        }
        try FileManager.default.removeItem(at: url)
        await #expect(throws: StoreError.unknownSnapshot) { try await store.restore(snapshot) }
        #expect(try await store.snapshots().isEmpty)
        #expect(try await store.open() == .loaded(current))
    }

    @Test func expiredSnapshotsAreDeleted() async throws {
        let store = try await openStore()
        for count in 1...30 {
            try await store.save(sampleDocument(entries: count))
            clock.advance(hours: 1)
        }
        // 29 copias en dos días: las 20 últimas y la última del primer día.
        let snapshots = try await store.snapshots()
        #expect(snapshots.count <= 22)
        #expect(snapshots.prefix(20).map(\.id) == Array((10...29).reversed()))
    }

    // MARK: Recuperación

    @Test(arguments: ["", "{", "no es JSON", "{}"])
    func damagedDataFallsBackToTheLatestValidSnapshot(content: String) async throws {
        let store = try await openStore()
        for count in 1...4 {
            try await store.save(sampleDocument(entries: count))
            clock.advance(hours: 1)
        }
        let snapshots = try await store.snapshots()
        try Data("rota".utf8).write(
            to: directory.snapshots.appending(path: snapshots[0].fileName))
        try Data(content.utf8).write(to: directory.document)

        let expected = try sampleDocument(entries: 2)
        #expect(try await store.open() == .recovered(expected, from: snapshots[1]))
        // El archivo dañado se conserva y el siguiente arranque es normal.
        let damaged = try directory.names(in: directory.damaged)
        #expect(damaged.count == 1)
        let kept = try Data(contentsOf: directory.damaged.appending(path: #require(damaged.first)))
        #expect(kept == Data(content.utf8))
        #expect(try await store.open() == .loaded(expected))
    }

    @Test func missingDataWithSnapshotsIsNotAFirstLaunch() async throws {
        let store = try await openStore()
        let first = try sampleDocument(entries: 1)
        try await store.save(first)
        try await store.save(sampleDocument(entries: 2))
        try FileManager.default.removeItem(at: directory.document)
        let snapshot = try #require(try await store.snapshots().first)
        #expect(try await store.open() == .recovered(first, from: snapshot))
    }

    @Test func withoutValidSnapshotsNothingIsReplaced() async throws {
        let store = try await openStore()
        try await store.save(sampleDocument(entries: 1))
        try Data("rota".utf8).write(to: directory.document)
        let fresh = try sampleDocument(entries: 0)

        for _ in 0..<2 {
            #expect(try await store.open() == .unrecoverable)
            await #expect(throws: StoreError.notOpen) { try await store.save(fresh) }
            #expect(try Data(contentsOf: directory.document) == Data("rota".utf8))
        }
        try await store.startOver(with: fresh)
        #expect(try directory.names(in: directory.damaged).count == 1)
        #expect(try await store.open() == .loaded(fresh))
        await #expect(throws: StoreError.notOpen) { try await store.startOver(with: fresh) }
    }

    // MARK: Borrado

    @Test func eraseLeavesNothing() async throws {
        let store = try await openStore()
        try await store.save(sampleDocument(entries: 1))
        try await store.save(sampleDocument(entries: 2))
        try Data("rota".utf8).write(to: directory.document)
        _ = try await store.open()
        #expect(directory.allFiles().count == 3)

        try await store.eraseAll()
        #expect(directory.allFiles().isEmpty)
        #expect(try await store.open() == .firstLaunch)
        try await store.save(sampleDocument(entries: 1))
        #expect(try await store.snapshots().isEmpty)
    }

    // MARK: Una sola instancia

    /// La fecha no forma parte del documento, sobrevive a un cierre y se borra
    /// con lo demás.
    @Test func lastExportIsRemembered() async throws {
        do {
            let store = try await openStore()
            try await store.save(sampleDocument(entries: 1))
            #expect(await store.lastExport() == nil)
            let content = try Data(contentsOf: directory.document)
            #expect(await store.recordExport() == clock.now)
            #expect(try Data(contentsOf: directory.document) == content)
            #expect(try await store.snapshots().isEmpty)
        }
        try await directory.waitUntilReleased()
        let store = try await openStore()
        #expect(await store.lastExport() == clock.now)
        // Otra instancia, que no ha podido abrir los datos, no escribe en ellos.
        let date = clock.now
        clock.advance(hours: 1)
        #expect(await makeStore(in: directory, clock: clock).recordExport() == date)
        #expect(await store.lastExport() == date)
        try Data("otra cosa".utf8).write(to: directory.ledger.appending(path: "last-export"))
        #expect(await store.lastExport() == nil)
        _ = await store.recordExport()
        try await store.eraseAll()
        #expect(await store.lastExport() == nil)
        #expect(directory.allFiles().isEmpty)
    }

    @Test func secondInstanceCannotOpen() async throws {
        let document = try sampleDocument(entries: 1)
        let second = makeStore(in: directory, clock: clock)
        do {
            let first = try await openStore()
            try await first.save(document)
            await #expect(throws: StoreError.alreadyOpen) { try await second.open() }
            await #expect(throws: StoreError.notOpen) { try await second.save(document) }
        }
        #expect(try await second.open() == .loaded(document))
    }
}
