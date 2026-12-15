import Foundation
import NeverRedCore
import Testing

@testable import NeverRedStore

/// Cada operación se repite haciendo fallar, uno a uno, todos sus accesos al
/// disco. Después siempre tiene que haber un documento válido: el anterior o
/// el nuevo.
@Suite("Fallos a mitad de una operación")
struct FailureTests {
    enum Operation: CaseIterable {
        case save, replace, restore
    }

    private static let old = 2
    private static let new = 3

    /// Deja preparados unos datos con una copia y devuelve el documento actual.
    private func prepare(_ directory: TemporaryDirectory, _ clock: TestClock) async throws {
        do {
            let store = makeStore(in: directory, clock: clock)
            _ = try await store.open()
            try await store.save(sampleDocument(entries: Self.new))
            try await store.save(sampleDocument(entries: Self.old))
        }
        try await directory.waitUntilReleased()
        clock.advance(hours: 2)
    }

    private func run(_ operation: Operation, on store: LedgerStore) async throws {
        switch operation {
        case .save: try await store.save(sampleDocument(entries: Self.new))
        case .replace: try await store.replaceByImport(sampleDocument(entries: Self.new))
        case .restore:
            // La copia preparada contiene el documento «nuevo».
            let snapshot = Snapshot(
                id: 1, createdAt: TestClock().now, reason: .automatic, size: 0)
            _ = try await store.restore(snapshot)
        }
    }

    @Test(arguments: Operation.allCases, [FaultyFiles.Mode.once, .crash])
    func previousOrNewDocumentSurvives(
        operation: Operation, mode: FaultyFiles.Mode
    ) async throws {
        var results: Set<Int> = []
        var position = 1
        while true {
            let directory = TemporaryDirectory()
            let clock = TestClock()
            try await prepare(directory, clock)
            let files = FaultyFiles(failingAt: position, mode: mode)
            var succeeded = false
            do {
                let store = makeStore(in: directory, files: files, clock: clock)
                // Si el fallo llega durante la apertura, no hay nada que hacer.
                if (try? await store.open()) != nil {
                    succeeded = (try? await run(operation, on: store)) != nil
                }
            }

            try await directory.waitUntilReleased()
            guard
                case .loaded(let document) = try await makeStore(in: directory, clock: clock).open()
            else {
                Issue.record("Sin documento válido tras fallar el acceso \(position)")
                return
            }
            let count = document.ledger.entries.count
            #expect(count == Self.old || count == Self.new, "acceso \(position)")
            if succeeded { #expect(count == Self.new, "acceso \(position)") }
            results.insert(count)
            #expect(try directory.names(in: directory.damaged).isEmpty)
            #expect(!directory.allFiles().contains { $0.hasSuffix(".tmp") })

            if files.operationCount < position { break }
            position += 1
        }
        // Se han recorrido fallos de antes y de después de la sustitución.
        #expect(results == [Self.old, Self.new])
        #expect(position > 10)
    }

    /// Tras un fallo, volver a guardar el documento anterior también escribe:
    /// en el disco podía haber quedado el nuevo.
    @Test func retryAfterAFailureAlwaysWrites() async throws {
        for position in 1...25 {
            let directory = TemporaryDirectory()
            let clock = TestClock()
            try await prepare(directory, clock)
            let old = try sampleDocument(entries: Self.old)
            do {
                let store = makeStore(
                    in: directory, files: FaultyFiles(failingAt: position, mode: .once),
                    clock: clock)
                guard (try? await store.open()) != nil else { continue }
                _ = try? await store.save(sampleDocument(entries: Self.new))
                try await store.save(old)
            } catch {
                continue  // El fallo ha caído en el segundo guardado.
            }
            try await directory.waitUntilReleased()
            #expect(
                try await makeStore(in: directory, clock: clock).open() == .loaded(old),
                "acceso \(position)")
        }
    }

    /// Sin copia previa no se importa ni se restaura.
    @Test func replacementNeedsItsSnapshot() async throws {
        var blocked = 0
        for position in 1...25 {
            let directory = TemporaryDirectory()
            let clock = TestClock()
            try await prepare(directory, clock)
            let store = makeStore(
                in: directory,
                files: FaultyFiles(failingAt: position, mode: .once, code: .ENOSPC), clock: clock)
            guard (try? await store.open()) != nil else { continue }
            do {
                try await store.replaceByImport(sampleDocument(entries: Self.new))
            } catch StoreError.snapshotFailed(let isDiskFull) {
                blocked += 1
                #expect(isDiskFull)
                #expect(
                    try DocumentCoder.decode(Data(contentsOf: directory.document))
                        == sampleDocument(entries: Self.old))
            } catch {
                #expect(error as? StoreError == .writeFailed(isDiskFull: true))
            }
        }
        #expect(blocked > 0)
    }

    /// Una copia automática que falla no impide guardar, pero se comunica.
    @Test func failedAutomaticSnapshotIsReported() async throws {
        var reported = 0
        for position in 1...25 {
            let directory = TemporaryDirectory()
            let clock = TestClock()
            try await prepare(directory, clock)
            let store = makeStore(
                in: directory, files: FaultyFiles(failingAt: position, mode: .once), clock: clock)
            guard (try? await store.open()) != nil,
                let result = try? await store.save(sampleDocument(entries: Self.new))
            else { continue }
            let isComplete = try directory.names(in: directory.snapshots).count == 2
            if result.isSnapshotMissing { reported += 1 } else { #expect(isComplete) }
        }
        #expect(reported > 0)
    }

    /// Si la recuperación se interrumpe, el archivo dañado no se pierde.
    @Test func interruptedRecoveryKeepsTheDamagedFile() async throws {
        let broken = Data("rota".utf8)
        for mode in [FaultyFiles.Mode.once, .crash] {
            var position = 1
            while true {
                let directory = TemporaryDirectory()
                let clock = TestClock()
                try await prepare(directory, clock)
                try broken.write(to: directory.document)
                let files = FaultyFiles(failingAt: position, mode: mode)
                _ = try? await makeStore(in: directory, files: files, clock: clock).open()
                try await directory.waitUntilReleased()

                switch try await makeStore(in: directory, clock: clock).open() {
                case .loaded(let document), .recovered(let document, _):
                    #expect(document.ledger.entries.count == Self.new)
                default: Issue.record("Sin recuperar tras fallar el acceso \(position)")
                }
                let kept = try directory.names(in: directory.damaged).map {
                    try Data(contentsOf: directory.damaged.appending(path: $0))
                }
                #expect(!kept.isEmpty)
                #expect(kept.allSatisfy { $0 == broken })
                if files.operationCount < position { break }
                position += 1
            }
            #expect(position > 8)
        }
    }

    /// Un borrado interrumpido deja todo o nada: nunca se recuperan copias de
    /// unos datos que el usuario quiso borrar.
    @Test func interruptedEraseIsAllOrNothing() async throws {
        var outcomes: Set<Bool> = []
        for mode in [FaultyFiles.Mode.once, .crash] {
            var position = 1
            while true {
                let directory = TemporaryDirectory()
                let clock = TestClock()
                try await prepare(directory, clock)
                let files = FaultyFiles(failingAt: position, mode: mode)
                var succeeded = false
                do {
                    let store = makeStore(in: directory, files: files, clock: clock)
                    if (try? await store.open()) != nil {
                        succeeded = (try? await store.eraseAll()) != nil
                    }
                }
                try await directory.waitUntilReleased()
                let store = makeStore(in: directory, clock: clock)
                switch try await store.open() {
                case .firstLaunch:
                    outcomes.insert(true)
                    #expect(directory.allFiles().isEmpty)
                case .loaded(let document):
                    outcomes.insert(false)
                    #expect(!succeeded)
                    #expect(document.ledger.entries.count == Self.old)
                    #expect(try await store.snapshots().count == 1)
                default: Issue.record("Borrado a medias tras fallar el acceso \(position)")
                }
                if files.operationCount < position { break }
                position += 1
            }
        }
        #expect(outcomes == [true, false])
    }
}
