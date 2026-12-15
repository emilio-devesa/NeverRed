import Foundation
import Testing

@testable import NeverRedStore

@Suite("Conservación de copias")
struct SnapshotPolicyTests {
    private let start = Date(timeIntervalSince1970: 1_767_225_600)  // 2026-01-01T00:00Z

    private func snapshot(_ id: Int, hours: Double, size: Int = 1) -> Snapshot {
        Snapshot(id: id, createdAt: start + hours * 3600, reason: .automatic, size: size)
    }

    private func kept(_ snapshots: [Snapshot]) -> [Snapshot] {
        let expired = Set(SnapshotPolicy.expired(snapshots, in: .gmt))
        return snapshots.filter { !expired.contains($0) }.sorted { $0.id > $1.id }
    }

    /// Ocho copias al día durante dos años.
    @Test func longHistoryKeepsRecentDaysAndMonths() throws {
        let all = (0..<(730 * 8)).map { snapshot($0 + 1, hours: Double($0) * 3) }
        let result = kept(all)
        #expect(result.prefix(20).map(\.id) == (0..<20).map { all.count - $0 })
        let days = Set(result.map { Int($0.createdAt.timeIntervalSince(start) / 86400) })
        #expect(days.isSuperset(of: (700..<730)))
        // 20 recientes (tres días) + 27 días más + 11 meses anteriores.
        #expect(result.count == 20 + 27 + 11)
        let oldest = try #require(result.last)
        #expect(all.last!.createdAt.timeIntervalSince(oldest.createdAt) > 330 * 86400)
        // Aplicarlo otra vez no borra nada más.
        #expect(kept(result) == result)
    }

    @Test func eachDayKeepsItsLastCopy() {
        let all = (0..<60).map { snapshot($0 + 1, hours: Double($0) * 12) }
        let older = kept(all).dropFirst(20)
        #expect(older.allSatisfy { $0.id.isMultiple(of: 2) })
        #expect(older.count == 20)
    }

    /// Un reloj adelantado años por error no borra el historial anterior.
    @Test func wrongClockDoesNotEraseHistory() {
        let history = (0..<10).map { snapshot($0 + 1, hours: Double($0) * 24) }
        let future = (0..<30).map { snapshot($0 + 11, hours: 200_000 + Double($0)) }
        #expect(kept(history + future).filter { $0.id <= 10 }.count == 10)
    }

    @Test func limitedSpaceIsShared() {
        // Caben diez copias de 5 MB.
        let size = SnapshotPolicy.maximumBytes / 10
        let all = (0..<(400 * 4)).map { snapshot($0 + 1, hours: Double($0) * 6, size: size) }
        let result = kept(all)
        #expect(result.count == 10)
        #expect(result.first?.id == all.count)
        let ages = result.map { all.last!.createdAt.timeIntervalSince($0.createdAt) / 86400 }
        #expect(ages.contains { $0 < 1.5 })
        #expect(ages.contains { $0 > 2 && $0 < 10 })
        #expect(ages.contains { $0 > 60 })
    }

    @Test func newestIsKeptEvenIfItDoesNotFit() {
        let huge = SnapshotPolicy.maximumBytes + 1
        let all = [snapshot(1, hours: 0), snapshot(2, hours: 1, size: huge)]
        #expect(kept(all).map(\.id) == [2])
    }

    @Test func dueOncePerHourAndWhenTheClockGoesBack() {
        let latest = snapshot(1, hours: 10)
        func isDue(_ hours: Double) -> Bool {
            SnapshotPolicy.isDue(after: latest, now: start + hours * 3600)
        }
        #expect(SnapshotPolicy.isDue(after: nil, now: start))
        #expect(!isDue(10))
        #expect(!isDue(10.99))
        #expect(isDue(11))
        #expect(isDue(9))
    }

    @Test func fileNames() throws {
        let original = Snapshot(
            id: 42, createdAt: start, reason: .beforeImport, size: 7)
        #expect(original.fileName == "snapshot-00000042-1767225600-import.json")
        #expect(Snapshot(StoredFile(name: original.fileName, size: 7)) == original)
        for name in [
            "data.json", "snapshot-1-2-otro.json", "snapshot-0-2-auto.json",
            "snapshot-x-2-auto.json", "snapshot-00000042-1767225600-auto.json.tmp",
            ".DS_Store",
        ] {
            #expect(Snapshot(StoredFile(name: name, size: 1)) == nil, "\(name)")
        }
    }
}
