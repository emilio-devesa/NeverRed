#if os(macOS)
    import Foundation
    import NeverRedCore
    import Testing

    @testable import NeverRedStore

    /// Pruebas con procesos de verdad. En el iPhone solo hay una instancia.
    @Suite("Varios procesos", .serialized)
    struct ProcessTests {
        /// Un proceso guarda sin parar y muere con SIGKILL en un momento al azar.
        /// El documento tiene que quedar completo y el bloqueo, libre.
        @Test func killingTheProcessWhileSaving() async throws {
            let directory = TemporaryDirectory()
            var counts: Set<Int> = []
            for round in 0..<20 {
                let path = directory.url.path
                await #expect(processExitsWith: .signal(SIGKILL)) {
                    [path = path as String, round = round as Int] in
                    let store = LedgerStore(directory: URL(filePath: path))
                    let opening = try await store.open()
                    if round > 0, case .loaded = opening {} else if round > 0 { exit(3) }
                    // Documentos grandes, para que escribir dure más.
                    let documents = try (1...8).map { try sampleDocument(entries: $0 * 150) }
                    try await store.save(documents[0])
                    let delay = UInt32.random(in: 0...40_000)
                    Thread.detachNewThread {
                        usleep(delay)
                        kill(getpid(), SIGKILL)
                    }
                    while true {
                        for document in documents { try await store.save(document) }
                    }
                }
                let opening = try await LedgerStore(directory: directory.url).open()
                guard case .loaded(let document) = opening else {
                    Issue.record("Documento no válido en la vuelta \(round)")
                    return
                }
                counts.insert(document.ledger.entries.count)
            }
            // Si siempre quedara el mismo, no se estaría interrumpiendo nada.
            #expect(counts.count > 1)
        }

        @Test func anotherProcessCannotOpen() async throws {
            let directory = TemporaryDirectory()
            let store = LedgerStore(directory: directory.url)
            _ = try await store.open()
            let path = directory.url.path
            await #expect(processExitsWith: .exitCode(7)) { [path = path as String] in
                do {
                    _ = try await LedgerStore(directory: URL(filePath: path)).open()
                } catch StoreError.alreadyOpen {
                    exit(7)
                }
            }
            try await store.save(sampleDocument(entries: 1))
        }
    }
#endif
