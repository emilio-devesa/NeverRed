import Foundation
import NeverRedCore
import NeverRedStore
import Testing

@testable import NeverRedUI

@MainActor
@Suite("Modelo de la app")
struct AppModelTests {
    let directory = TemporaryDirectory()
    let clock: TestClock

    init() throws {
        clock = try TestClock()
    }

    /// Modelo ya pasado por la bienvenida.
    private func readyModel() async throws -> AppModel {
        let model = makeModel(directory, clock: clock)
        await model.start()
        try await model.begin(with: LedgerDocument(ledger: sampleLedger()))
        return model
    }

    private func spending(_ cents: Int64, in model: AppModel) throws -> BalancedLines {
        var draft = QuickEntryDraft(kind: .expense, day: model.today, ledger: model.ledger)
        draft.amount = Money(cents: cents).inputText(separator: ",")
        return try draft.content()
    }

    /// Lo que encontraría la app al volver a abrirse.
    private func stored() throws -> String {
        String(decoding: try Data(contentsOf: directory.document), as: UTF8.self)
    }

    @Test func firstUseThenReopen() async throws {
        var saved: LedgerDocument
        do {
            let model = makeModel(directory, clock: clock)
            #expect(model.phase == .loading)
            await model.start()
            #expect(model.phase == .welcome)

            var draft = WelcomeDraft(name: " Ana ", cash: "100", bank: "1.234,56")
            draft.currency = try #require(CurrencyCode("USD"))
            try await model.begin(
                with: draft.document(on: model.today, openingDescription: "Apertura"))
            #expect(model.phase == .ready)
            try await model.saveEntry(
                nil, day: model.today, description: "Compra", content: spending(1250, in: model))
            saved = model.document
        }
        #expect(saved.profileName == "Ana")
        #expect(saved.ledger.typeTotals().netWorth == Money(cents: 132_206))

        let reopened = makeModel(directory, clock: clock)
        await reopened.start()
        #expect(reopened.phase == .ready)
        #expect(reopened.document == saved)
        #expect(reopened.notice == nil)
    }

    /// La 2.9.1 repetía la bienvenida mientras no hubiera asientos.
    @Test func welcomeIsShownOnlyOnce() async throws {
        do {
            let model = makeModel(directory, clock: clock)
            await model.start()
            try await model.begin(
                with: WelcomeDraft().document(on: model.today, openingDescription: "Apertura"))
            #expect(model.ledger.entries.isEmpty)
        }
        let reopened = makeModel(directory, clock: clock)
        await reopened.start()
        #expect(reopened.phase == .ready)
    }

    @Test func entriesCanBeEditedAndRemoved() async throws {
        let model = try await readyModel()
        try await model.saveEntry(
            nil, day: day("2026-10-02"), description: "Compra", content: spending(100, in: model))
        #expect(model.navigator.journal.month.iso == "2026-10")
        let entry = try #require(model.ledger.entries.first)
        try await model.saveEntry(
            entry.id, day: day("2026-12-03"), description: "Cena", content: spending(200, in: model)
        )
        #expect(model.ledger.entry(entry.id)?.description == "Cena")
        #expect(model.navigator.journal.month.iso == "2026-12")
        try await model.removeEntry(entry.id)
        #expect(model.ledger.entries.count == 1)
        await #expect(throws: AppModel.ChangeError.ledger(.unknownEntry(entry.id))) {
            try await model.removeEntry(entry.id)
        }
    }

    /// Lo que no está guardado no se muestra como guardado.
    @Test func failedSaveKeepsThePreviousDocument() async throws {
        let model = try await readyModel()
        let before = model.document
        let month = model.navigator.journal
        try directory.setWritable(false)
        let content = try spending(100, in: model)
        await #expect(throws: AppModel.ChangeError.store(.writeFailed(isDiskFull: false))) {
            try await model.saveEntry(
                nil, day: day("2026-10-01"), description: "Compra", content: content)
        }
        #expect(model.document == before)
        #expect(model.navigator.journal == month)

        try directory.setWritable(true)
        try await model.saveEntry(
            nil, day: model.today, description: "Compra", content: content)
        #expect(model.ledger.entries.count == before.ledger.entries.count + 1)
        #expect(try stored().contains("Compra"))
    }

    /// Cambios lanzados a la vez: ninguno pisa a otro.
    @Test func simultaneousChangesAreAllKept() async throws {
        let model = try await readyModel()
        let content = try spending(100, in: model)
        await withTaskGroup(of: Void.self) { group in
            for number in 0..<20 {
                group.addTask {
                    try? await model.saveEntry(
                        nil, day: model.today, description: "Compra \(number)", content: content)
                }
            }
        }
        #expect(model.ledger.entries.count == 21)
        #expect(Set(model.ledger.entries.map(\.number)).count == 21)
    }

    @Test func profileChanges() async throws {
        let model = try await readyModel()
        let pound = try #require(CurrencyCode("GBP"))
        try await model.updateProfile(name: " Eva ", currency: pound)
        #expect(model.document.profileName == "Eva")
        #expect(model.document.currency == pound)
        #expect(try stored().contains(#""currency":"GBP""#))
    }

    // MARK: Arranques con problemas

    @Test func secondInstanceCanRetry() async throws {
        let second = makeModel(directory, clock: clock)
        do {
            let first = try await readyModel()
            await second.start()
            #expect(second.phase == .blocked(.alreadyOpen))
            #expect(first.phase == .ready)
        }
        await second.start()
        #expect(second.phase == .ready)
    }

    @Test func recoveredDataIsAnnounced() async throws {
        do {
            let model = try await readyModel()
            try await model.updateProfile(name: "Ana", currency: .euro)
        }
        try Data("rota".utf8).write(to: directory.document)
        let model = makeModel(directory, clock: clock)
        await model.start()
        #expect(model.phase == .ready)
        guard case .recovered = model.notice else {
            Issue.record("Falta el aviso de recuperación")
            return
        }
        #expect(model.document.profileName.isEmpty)
    }

    @Test func startingOverNeedsConfirmation() async throws {
        do { _ = try await readyModel() }
        try Data("rota".utf8).write(to: directory.document)
        let model = makeModel(directory, clock: clock)
        await model.start()
        #expect(model.phase == .blocked(.unrecoverable))
        let document = LedgerDocument(ledger: try sampleLedger(), profileName: "Nuevo")
        await #expect(throws: AppModel.ChangeError.store(.notOpen)) {
            try await model.begin(with: document)
        }
        #expect(try stored() == "rota")
        model.confirmStartOver()
        #expect(model.phase == .welcome)
        try await model.begin(with: document)
        #expect(model.phase == .ready)
        #expect(try stored().contains("Nuevo"))
    }

    @Test func withoutDirectoryItIsBlocked() async throws {
        let model = AppModel(store: nil)
        await model.start()
        #expect(model.phase == .blocked(.unreadable))
    }

    @Test func storeErrors() {
        #expect(AppModel.Obstacle(.alreadyOpen) == .alreadyOpen)
        #expect(AppModel.Obstacle(.newerVersion(2)) == .newerVersion)
        #expect(AppModel.Obstacle(.unreadable) == .unreadable)
        #expect(AppModel.Obstacle(.writeFailed(isDiskFull: true)) == .diskFull)
        #expect(AppModel.Obstacle(.writeFailed(isDiskFull: false)) == .unreadable)
    }

    // MARK: Cambio de día

    @Test func midnightMovesTheCurrentMonth() async throws {
        let model = try await readyModel()
        try clock.set("2027-01-01T00:00:01Z")
        model.refreshToday()
        #expect(model.today.iso == "2027-01-01")
        #expect(model.navigator.journal.month.iso == "2027-01")

        // Quien estaba mirando otro mes se queda donde estaba.
        model.navigator.journal.month = try month("2026-11")
        try clock.set("2027-02-01T00:00:01Z")
        model.refreshToday()
        #expect(model.navigator.journal.month.iso == "2026-11")
    }
}
