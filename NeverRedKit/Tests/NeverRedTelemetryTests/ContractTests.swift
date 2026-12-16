import CryptoKit
import Foundation
import Testing

@testable import NeverRedTelemetry

/// Lo que espera el receptor, con casos generados por el código de la 2.9.1.
@Suite("Contrato con el receptor")
struct ContractTests {
    private struct Fixture: Decodable {
        struct Envelope: Decodable {
            let version, platform, canonical: String
            let sends, fails: Int
            let rows: [Row]
        }

        struct Row: Decodable {
            let event: String
            let hour: TelemetryHour
            let count: Int

            init(from decoder: any Decoder) throws {
                var values = try decoder.unkeyedContainer()
                event = try values.decode(String.self)
                hour = TelemetryHour(
                    date: try values.decode(String.self), hour: try values.decode(String.self))
                count = try values.decode(Int.self)
            }
        }

        let events: [String]
        let namespace, installID: String
        let days, maximumAggregates, maximumCount: Int
        let envelopes: [Envelope]
    }

    private func fixture() throws -> Fixture {
        let url = try #require(
            Bundle.module.url(forResource: "Fixtures/telemetry", withExtension: "json"))
        return try JSONDecoder().decode(Fixture.self, from: Data(contentsOf: url))
    }

    @Test func limitsAndCatalogue() throws {
        let fixture = try fixture()
        let missing = Set(fixture.events).subtracting(TelemetryEvent.allCases.map(\.rawValue))
        #expect(missing == ["csv_importado", "demo_entrada", "conflicto_409"])
        #expect(TelemetryEvent.allCases.allSatisfy { fixture.events.contains($0.rawValue) })
        #expect(IngestRequest.namespace == fixture.namespace)
        #expect(IngestRequest.maximumAggregates == fixture.maximumAggregates)
        #expect(HourlyCounts.maximum == fixture.maximumCount)
        #expect(TelemetryStore.retention == Double(fixture.days) * 86_400)
    }

    /// Los bytes que se firman son los que rehace el receptor.
    @Test func envelopes() throws {
        let fixture = try fixture()
        for envelope in fixture.envelopes {
            var hours: [HourlyCounts] = []
            for row in envelope.rows {
                if hours.last?.hour != row.hour { hours.append(HourlyCounts(hour: row.hour)) }
                let event = try #require(TelemetryEvent(rawValue: row.event))
                // De más, para comprobar también el tope.
                let extra = row.count == HourlyCounts.maximum ? 1 : 0
                for _ in 0..<(row.count + extra) { hours[hours.count - 1].add(event) }
            }
            let request = IngestRequest(
                installID: fixture.installID, version: envelope.version,
                platform: envelope.platform,
                stats: .init(totalSends: envelope.sends, totalFails: envelope.fails),
                hours: hours)
            #expect(String(decoding: try request.encoded(), as: UTF8.self) == envelope.canonical)
        }
    }

    @Test func identitiesAreReadBack() throws {
        let identity = TelemetryIdentity()
        #expect(identity.installID.wholeMatch(of: /[0-9a-f]{32}/) != nil)
        #expect(identity.installID != TelemetryIdentity().installID)
        let again = try #require(TelemetryIdentity(stored: identity.stored))
        #expect(again.installID == identity.installID)
        #expect(again.key.rawRepresentation == identity.key.rawRepresentation)
        let seed = identity.key.rawRepresentation.base64EncodedString()
        for text in ["", "abc \(seed)", identity.installID, identity.stored + " x"] {
            #expect(TelemetryIdentity(stored: text) == nil)
        }
    }
}

#if os(macOS)
    /// Firmas cruzadas con las herramientas de OpenSSH del sistema.
    @Suite("Firma SSHSIG")
    struct SSHSignatureTests {
        private let directory = TemporaryDirectory()
        private let message = Data("sobre de prueba".utf8)

        private func sshKeygen(_ arguments: [String], input: Data = Data()) throws -> Int32 {
            let process = Process()
            process.executableURL = URL(filePath: "/usr/bin/ssh-keygen")
            process.arguments = arguments
            let pipe = Pipe()
            process.standardInput = pipe
            process.standardOutput = FileHandle.nullDevice
            process.standardError = FileHandle.nullDevice
            try process.run()
            try pipe.fileHandleForWriting.write(contentsOf: input)
            try pipe.fileHandleForWriting.close()
            process.waitUntilExit()
            return process.terminationStatus
        }

        private func verify(_ signature: String, _ publicKey: String, _ message: Data) throws
            -> Bool
        {
            let (allowed, file) = (
                directory.url.appending(path: "allowed"), directory.url.appending(path: "s.sig")
            )
            try Data("instalacion \(publicKey)\n".utf8).write(to: allowed)
            try Data(signature.utf8).write(to: file)
            return try sshKeygen(
                [
                    "-Y", "verify", "-f", allowed.path, "-I", "instalacion", "-n",
                    IngestRequest.namespace, "-s", file.path,
                ], input: message) == 0
        }

        /// Lo que firma la app lo acepta `ssh-keygen`, y solo eso.
        @Test func opensshAcceptsOurs() throws {
            let key = Curve25519.Signing.PrivateKey()
            let publicKey = SSHSignature.publicKey(of: key)
            let signature = try SSHSignature.sign(
                message, with: key, namespace: IngestRequest.namespace)
            #expect(try verify(signature, publicKey, message))
            #expect(try !verify(signature, publicKey, message + Data("x".utf8)))
            let other = SSHSignature.publicKey(of: Curve25519.Signing.PrivateKey())
            #expect(try !verify(signature, other, message))
            let elsewhere = try SSHSignature.sign(message, with: key, namespace: "otro")
            #expect(try !verify(elsewhere, publicKey, message))
        }

        /// Con una clave creada por `ssh-keygen`, CryptoKit acepta su firma.
        @Test func weAcceptOpenSSH() throws {
            let (key, text) = (
                directory.url.appending(path: "k"), directory.url.appending(path: "m")
            )
            try message.write(to: text)
            #expect(
                try sshKeygen(["-q", "-t", "ed25519", "-N", "", "-C", "", "-f", key.path]) == 0)
            #expect(
                try sshKeygen([
                    "-Y", "sign", "-f", key.path, "-n", IngestRequest.namespace, text.path,
                ])
                    == 0)
            let armor = try String(contentsOf: text.appendingPathExtension("sig"), encoding: .utf8)
            let blob = try #require(
                Data(base64Encoded: armor.split(separator: "\n").dropFirst().dropLast().joined()))
            // Magia, versión y longitud de la clave: 6 + 4 + 4. Dentro, tipo y 32 bytes.
            let raw = blob.dropFirst(14 + 4 + 11 + 4).prefix(32)
            let publicKey = try Curve25519.Signing.PublicKey(rawRepresentation: raw)

            func field(_ data: Data) -> Data {
                withUnsafeBytes(of: UInt32(data.count).bigEndian) { Data($0) } + data
            }
            let signed =
                Data("SSHSIG".utf8) + field(Data(IngestRequest.namespace.utf8)) + field(Data())
                + field(Data("sha512".utf8)) + field(Data(SHA512.hash(data: message)))
            #expect(publicKey.isValidSignature(blob.suffix(64), for: signed))
        }
    }
#endif
