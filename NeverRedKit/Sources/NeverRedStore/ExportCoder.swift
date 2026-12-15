import Foundation
import NeverRedCore

/// Contenido de un archivo exportado, ya comprobado y sin guardar.
public struct ImportedDocument: Equatable, Sendable {
    public let document: LedgerDocument
    /// Límites de cuentas que no existen o que no son de gasto. No se importan.
    public let droppedBudgets: Int
    /// Asientos que venían sin un número válido y reciben uno nuevo.
    public let numberedEntries: Int
}

/// Motivo por el que no se puede importar un archivo.
public enum ImportError: Error, Equatable, Sendable {
    /// Dato del archivo que no es válido. La posición empieza en 1.
    public enum Item: Equatable, Sendable {
        case account(position: Int, name: String)
        case entry(position: Int, description: String)
        case template(position: Int, description: String)
        case budget(account: String)
        case currency
        /// El conjunto, aunque cada parte sea correcta por separado.
        case ledger
    }

    public enum Reason: Equatable, Sendable {
        /// Falta un campo o no es del tipo esperado.
        case malformed
        case invalidDate
        case tooManyDecimals
        /// Otro elemento tiene el mismo identificador.
        case duplicated
        case unknownAccount
        case rule(LedgerError)
    }

    case unreadable
    case tooLarge
    /// No es una exportación de NeverRed.
    case unknownFormat
    case unsupportedVersion
    /// Los importes no son decimales, o el archivo no lo aclara.
    case unsupportedUnit
    /// No contiene ni cuentas ni asientos.
    case empty
    case invalid(Item, Reason)
}

/// No se pudo preparar el archivo.
public struct ExportError: Error, Equatable, Sendable {}

/// Lee y escribe el formato de intercambio, que es el de la 2.9.1.
///
/// Los importes son decimales, al contrario que en el documento guardado. Nunca
/// pasan por `Double`: `Decimal` conserva las cifras tal como están escritas.
public enum ExportCoder {
    static let version = 2
    static let amountUnit = "decimal"
    /// Cinco veces lo que admite la 2.9.1.
    static let maximumBytes = 50_000_000

    public static func encode(_ document: LedgerDocument) throws(ExportError) -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        guard let data = try? encoder.encode(ExportedDocument(document)) else {
            throw ExportError()
        }
        // Un archivo que no se pudiera volver a importar no sirve de copia.
        if !document.isEmpty {
            guard let copy = try? decode(data), copy.document == document else {
                throw ExportError()
            }
        }
        return data
    }

    /// Comprueba el archivo entero. O es válido de principio a fin o falla.
    public static func decode(_ data: Data) throws(ImportError) -> ImportedDocument {
        guard data.count <= maximumBytes else { throw .tooLarge }
        let decoder = JSONDecoder()
        guard let header = try? decoder.decode(ExportHeader.self, from: data),
            header.hasAccounts, header.hasEntries
        else { throw .unknownFormat }
        guard let version = header.version, (1...self.version).contains(version) else {
            throw .unsupportedVersion
        }
        // La versión 1 siempre es decimal. En la 2, sin unidad podrían ser los
        // céntimos que la 2.9.1 guarda por dentro: no se adivina.
        guard header.unit == .decimal || (version == 1 && header.unit == .missing) else {
            throw .unsupportedUnit
        }
        guard let content = try? decoder.decode(ImportedContent.self, from: data) else {
            throw .unknownFormat
        }
        return try content.document()
    }

    /// Lee un archivo elegido por el usuario, fuera del hilo principal.
    @concurrent
    public static func read(from url: URL) async throws(ImportError) -> ImportedDocument {
        let isScoped = url.startAccessingSecurityScopedResource()
        defer { if isScoped { url.stopAccessingSecurityScopedResource() } }

        // El coordinador espera a que el archivo se descargue si está en iCloud.
        var result = Result<Data, ImportError>.failure(.unreadable)
        NSFileCoordinator().coordinate(readingItemAt: url, options: [], error: nil) { url in
            // Nunca se carga más del límite. No se consulta el tamaño porque la
            // URL puede recordar uno antiguo.
            guard let handle = try? FileHandle(forReadingFrom: url) else { return }
            defer { try? handle.close() }
            do {
                let data = try handle.read(upToCount: maximumBytes + 1) ?? Data()
                result = data.count > maximumBytes ? .failure(.tooLarge) : .success(data)
            } catch {
                result = .failure(.unreadable)
            }
        }
        return try decode(result.get())
    }
}

// MARK: - Escritura

/// Archivo exportado. Cambiarlo exige comprobar que la 2.9.1 lo sigue leyendo.
private struct ExportedDocument: Encodable {
    struct User: Encodable {
        let name: String
        let currency: String
    }
    struct AccountItem: Encodable {
        let id: String
        let code: String
        let name: String
        let type: AccountType
        let archived: Bool
    }
    struct LineItem: Encodable {
        let accountId: String
        let debit: Decimal
        let credit: Decimal
    }
    struct EntryItem: Encodable {
        let id: String
        let n: Int
        let date: String
        let desc: String
        let lines: [LineItem]
    }
    struct TemplateItem: Encodable {
        let id: String
        let desc: String
        let day: Int
        let lines: [LineItem]
        /// Si está pendiente no se escribe: la 2.9.1 rechaza un `null`.
        let lastRun: String?
    }

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case amountUnit = "amount_unit"
        case currency, user, accounts, entries, seq, budgets, recurring
    }

    let schemaVersion = ExportCoder.version
    let amountUnit = ExportCoder.amountUnit
    /// Va dos veces: la web de la 2.9.1 la escribe en `user` y la lee de aquí.
    let currency: String
    let user: User
    let accounts: [AccountItem]
    let entries: [EntryItem]
    let seq: Int
    let budgets: [String: Decimal]
    let recurring: [TemplateItem]

    init(_ document: LedgerDocument) {
        let ledger = document.ledger
        currency = document.currency.value
        user = User(name: document.profileName, currency: document.currency.value)
        accounts = ledger.accounts.map {
            AccountItem(
                id: $0.id.value, code: $0.code, name: $0.name, type: $0.type,
                archived: $0.isArchived)
        }
        entries = ledger.entries.map {
            EntryItem(
                id: $0.id.value, n: $0.number, date: $0.day.iso, desc: $0.description,
                lines: $0.lines.map(LineItem.init))
        }
        seq = ledger.nextEntryNumber
        budgets = Dictionary(
            uniqueKeysWithValues: ledger.budgets.map { ($0.key.value, $0.value.decimal) })
        recurring = ledger.templates.map {
            TemplateItem(
                id: $0.id.value, desc: $0.description, day: $0.dayOfMonth,
                lines: $0.lines.map(LineItem.init), lastRun: $0.lastGenerated?.iso)
        }
    }
}

extension ExportedDocument.LineItem {
    init(_ line: EntryLine) {
        self.init(
            accountId: line.account.value, debit: line.debit.decimal, credit: line.credit.decimal)
    }
}

extension Money {
    fileprivate var decimal: Decimal { Decimal(cents) / 100 }
}

// MARK: - Lectura

/// Lo que hay que mirar antes de interpretar el resto.
private struct ExportHeader: Decodable {
    enum Unit {
        case missing
        case decimal
        case other
    }
    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case amountUnit = "amount_unit"
        case accounts, entries
    }

    /// `nil` si no es un número entero. Sin versión, es la 1.
    let version: Int?
    let unit: Unit
    let hasAccounts: Bool
    let hasEntries: Bool

    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        version =
            values.isMissing(.schemaVersion)
            ? 1 : try? values.decode(Int.self, forKey: .schemaVersion)
        if values.isMissing(.amountUnit) {
            unit = .missing
        } else {
            let text = try? values.decode(String.self, forKey: .amountUnit)
            unit = text == ExportCoder.amountUnit ? .decimal : .other
        }
        hasAccounts = (try? values.nestedUnkeyedContainer(forKey: .accounts)) != nil
        hasEntries = (try? values.nestedUnkeyedContainer(forKey: .entries)) != nil
    }
}

extension KeyedDecodingContainer {
    fileprivate func isMissing(_ key: Key) -> Bool {
        !contains(key) || (try? decodeNil(forKey: key)) == true
    }
}

/// Elemento de una lista. Si no se entiende, se conserva su posición para
/// poder decir cuál es.
private struct Item<Value: Decodable>: Decodable {
    let value: Value?

    init(from decoder: any Decoder) {
        // `Decimal(from:)` no entiende los números del JSON: tiene que pedirse al
        // contenedor.
        value = try? decoder.singleValueContainer().decode(Value.self)
    }
}

private struct ImportedContent: Decodable {
    struct User: Decodable {
        let name: Item<String>?
        let currency: Item<String>?
    }
    struct AccountItem: Decodable {
        let id: String
        let code: String?
        let name: String
        let type: AccountType
        let archived: Bool?
    }
    struct LineItem: Decodable {
        let accountId: String
        let debit: Decimal?
        let credit: Decimal?
    }
    struct EntryItem: Decodable {
        let id: String
        let n: Item<Int>?
        let date: String
        let desc: String?
        let lines: [LineItem]
    }
    struct TemplateItem: Decodable {
        let id: String?
        let desc: String
        let day: Int
        let lines: [LineItem]
        let lastRun: String?
    }

    let currency: Item<String>?
    let user: Item<User>?
    let accounts: [Item<AccountItem>]
    let entries: [Item<EntryItem>]
    let seq: Item<Int>?
    let budgets: [String: Item<Decimal>]?
    let recurring: [Item<TemplateItem>]?

    func document() throws(ImportError) -> ImportedDocument {
        guard !accounts.isEmpty || !entries.isEmpty else { throw .empty }
        let currency = try importedCurrency()
        let accounts = try importedAccounts()
        let known = Dictionary(uniqueKeysWithValues: accounts.map { ($0.id, $0) })
        let entries = try importedEntries(using: known)
        let templates = try importedTemplates(using: known)
        let (budgets, dropped) = try importedBudgets(using: known)
        let ledger: Ledger
        do {
            ledger = try Ledger(
                accounts: accounts, entries: entries, budgets: budgets, templates: templates,
                nextEntryNumber: validNumber(seq) ?? 1)
        } catch {
            throw .invalid(.ledger, .rule(error))
        }
        return ImportedDocument(
            document: LedgerDocument(
                ledger: ledger, profileName: user?.value?.name?.value ?? "", currency: currency),
            droppedBudgets: dropped, numberedEntries: missingNumbers().count)
    }

    /// La de arriba manda, como en la 2.9.1. Si no hay ninguna, son euros.
    private func importedCurrency() throws(ImportError) -> CurrencyCode {
        guard let item = currency ?? user?.value?.currency else { return .euro }
        guard let code = item.value.flatMap(CurrencyCode.init) else {
            throw .invalid(.currency, .malformed)
        }
        return code
    }

    private func importedAccounts() throws(ImportError) -> [Account] {
        var accounts: [Account] = []
        var used: Set<Account.ID> = []
        for (index, item) in self.accounts.enumerated() {
            let place = ImportError.Item.account(position: index + 1, name: item.value?.name ?? "")
            guard let value = item.value, let id = Account.ID(value.id) else {
                throw .invalid(place, .malformed)
            }
            guard used.insert(id).inserted else { throw .invalid(place, .duplicated) }
            accounts.append(
                try checked(place) { () throws(LedgerError) in
                    try Account(
                        id: id, code: value.code ?? "", name: value.name, type: value.type,
                        isArchived: value.archived ?? false)
                })
        }
        return accounts
    }

    private func importedEntries(
        using accounts: [Account.ID: Account]
    ) throws(ImportError) -> [Entry] {
        let newNumbers = missingNumbers()
        var entries: [Entry] = []
        var used: Set<Entry.ID> = []
        for (index, item) in self.entries.enumerated() {
            let place = ImportError.Item.entry(
                position: index + 1, description: item.value?.desc ?? "")
            guard let value = item.value, let id = Entry.ID(value.id),
                let number = newNumbers[index] ?? validNumber(value.n)
            else { throw .invalid(place, .malformed) }
            guard used.insert(id).inserted else { throw .invalid(place, .duplicated) }
            guard let day = CalendarDay(iso: value.date) else {
                throw .invalid(place, .invalidDate)
            }
            let content = try content(of: value.lines, at: place, using: accounts)
            entries.append(
                try checked(place) { () throws(LedgerError) in
                    try Entry(
                        id: id, number: number, day: day, description: value.desc ?? "",
                        content: content)
                })
        }
        return entries
    }

    /// Números para los asientos que no traen uno válido, por su posición en el
    /// archivo. Siguen a los que ya hay, por orden de fecha.
    private func missingNumbers() -> [Int: Int] {
        let items = entries.enumerated().compactMap { index, item in
            item.value.map { (index: index, date: $0.date, number: validNumber($0.n)) }
        }
        let last = items.compactMap(\.number).max() ?? 0
        let first = max(validNumber(seq) ?? 1, last + 1)
        let unnumbered = items.filter { $0.number == nil }
            .sorted { ($0.date, $0.index) < ($1.date, $1.index) }
        return Dictionary(
            uniqueKeysWithValues: unnumbered.enumerated().map { ($1.index, first + $0) })
    }

    private func importedTemplates(
        using accounts: [Account.ID: Account]
    ) throws(ImportError) -> [RecurringTemplate] {
        var templates: [RecurringTemplate] = []
        var used: Set<RecurringTemplate.ID> = []
        for (index, item) in (recurring ?? []).enumerated() {
            let place = ImportError.Item.template(
                position: index + 1, description: item.value?.desc ?? "")
            // La 2.9.1 admite plantillas sin identificador.
            guard let value = item.value,
                let id = value.id.map({ RecurringTemplate.ID($0) }) ?? .random()
            else { throw .invalid(place, .malformed) }
            guard used.insert(id).inserted else { throw .invalid(place, .duplicated) }
            var lastGenerated: CalendarMonth?
            if let text = value.lastRun {
                guard let month = CalendarMonth(iso: text) else {
                    throw .invalid(place, .invalidDate)
                }
                lastGenerated = month
            }
            let content = try content(of: value.lines, at: place, using: accounts)
            templates.append(
                try checked(place) { () throws(LedgerError) in
                    try RecurringTemplate(
                        id: id, description: value.desc, dayOfMonth: value.day, content: content,
                        lastGenerated: lastGenerated)
                })
        }
        return templates
    }

    /// Los límites que la 2.9.1 guarda pero no usa se descartan y se cuentan.
    private func importedBudgets(
        using accounts: [Account.ID: Account]
    ) throws(ImportError) -> (budgets: [Account.ID: Money], dropped: Int) {
        var imported: [Account.ID: Money] = [:]
        var dropped = 0
        for (key, item) in (budgets ?? [:]).sorted(by: { $0.key < $1.key }) {
            guard let id = Account.ID(key), let account = accounts[id], account.type == .expense
            else {
                dropped += 1
                continue
            }
            let place = ImportError.Item.budget(account: account.name)
            guard let value = item.value else { throw .invalid(place, .malformed) }
            let limit = try money(value, at: place)
            guard limit >= .zero else { throw .invalid(place, .rule(.budgetNotPositive(id))) }
            // Cero equivale a no tener límite.
            if limit > .zero { imported[id] = limit }
        }
        return (imported, dropped)
    }

    private func content(
        of lines: [LineItem], at place: ImportError.Item, using accounts: [Account.ID: Account]
    ) throws(ImportError) -> BalancedLines {
        var imported: [EntryLine] = []
        for line in lines {
            guard let id = Account.ID(line.accountId), accounts[id] != nil else {
                throw .invalid(place, .unknownAccount)
            }
            let debit = try money(line.debit ?? 0, at: place)
            let credit = try money(line.credit ?? 0, at: place)
            imported.append(
                try checked(place) { () throws(LedgerError) in
                    try EntryLine(account: id, debit: debit, credit: credit)
                })
        }
        return try checked(place) { () throws(LedgerError) in try BalancedLines(imported) }
    }

    /// Céntimos exactos. Nunca redondea.
    private func money(_ value: Decimal, at place: ImportError.Item) throws(ImportError) -> Money {
        guard value.isFinite else { throw .invalid(place, .malformed) }
        // El límite se mira antes de multiplicar, para que el producto sea exacto.
        guard value.magnitude <= Decimal(Money.maximumAmount.cents) / 100 else {
            throw .invalid(place, .rule(.amountTooLarge))
        }
        let cents = value * 100
        let whole = NSDecimalNumber(decimal: cents).int64Value
        guard Decimal(whole) == cents else { throw .invalid(place, .tooManyDecimals) }
        return Money(cents: whole)
    }

    private func validNumber(_ item: Item<Int>?) -> Int? {
        item?.value.flatMap { Entry.validNumbers.contains($0) ? $0 : nil }
    }

    private func checked<Value>(
        _ place: ImportError.Item, _ body: () throws(LedgerError) -> Value
    ) throws(ImportError) -> Value {
        do {
            return try body()
        } catch {
            throw .invalid(place, .rule(error))
        }
    }
}
