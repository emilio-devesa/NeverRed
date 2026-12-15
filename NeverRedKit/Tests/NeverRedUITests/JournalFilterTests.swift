import NeverRedCore
import Testing

@testable import NeverRedUI

@Suite("Filtros del diario")
struct JournalFilterTests {
    private func ledger() throws -> Ledger {
        var ledger = try sampleLedger()  // Apertura el 2026-11-01.
        try ledger.spend(100, on: "2026-12-31", "Café")
        try ledger.spend(200, on: "2026-12-01", "Nómina de Óscar")
        try ledger.spend(300, on: "2026-12-01", "Compra")
        return ledger
    }

    private func descriptions(_ filter: JournalFilter) throws -> [String] {
        try filter.entries(in: ledger()).map(\.description)
    }

    @Test func monthShowsNewestFirst() throws {
        let filter = JournalFilter(month: try month("2026-12"))
        #expect(try descriptions(filter) == ["Café", "Compra", "Nómina de Óscar"])
        #expect(try descriptions(JournalFilter(month: month("2026-10"))).isEmpty)
    }

    @Test func rangeReplacesTheMonth() throws {
        var filter = JournalFilter(month: try month("2020-01"))
        filter.range = .init(first: try day("2026-11-01"), last: try day("2026-12-01"))
        #expect(try descriptions(filter) == ["Compra", "Nómina de Óscar", "Apertura"])
    }

    @Test(arguments: [
        ("cafe", ["Café"]), ("OSCAR", ["Nómina de Óscar"]), ("  café ", ["Café"]),
        ("supermercado", ["Café", "Compra", "Nómina de Óscar"]), ("nada", []),
        ("   ", ["Café", "Compra", "Nómina de Óscar"]),
    ])
    func search(query: String, expected: [String]) throws {
        var filter = JournalFilter(month: try month("2026-12"))
        filter.query = query
        #expect(try descriptions(filter) == expected)
    }

    @Test func navigationLimits() throws {
        let today = try day("2027-02-10")
        #expect(
            JournalFilter.months(in: try ledger(), today: today)
                == (try month("2026-11"))...(try month("2027-02")))
        #expect(JournalFilter.months(in: Ledger(), today: today) == today.month...today.month)
        // Un asiento con fecha futura sigue siendo accesible.
        var future = try ledger()
        try future.spend(1, on: "2027-05-01", "x")
        #expect(JournalFilter.months(in: future, today: today).upperBound.iso == "2027-05")
        // Todo el libro es futuro, por ejemplo con el reloj atrasado.
        let past = try day("2020-01-01")
        #expect(
            JournalFilter.months(in: try ledger(), today: past)
                == past.month...(try month("2026-12")))
    }
}
