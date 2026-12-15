/// Asiento contable. No puede existir descuadrado.
public struct Entry: Identifiable, Hashable, Sendable {
    public typealias ID = Identifier<Entry>

    /// Rango de números admitidos. El tope solo evita desbordamientos.
    public static let validNumbers = 1...1_000_000_000

    public let id: ID
    /// Número correlativo: conserva el orden en que se crearon los asientos.
    public let number: Int
    public let day: CalendarDay
    /// Puede estar vacía solo en datos antiguos; al crear o editar es obligatoria.
    public let description: String
    public let content: BalancedLines

    public init(
        id: ID, number: Int, day: CalendarDay, description: String, content: BalancedLines
    ) throws(LedgerError) {
        guard Self.validNumbers.contains(number) else { throw .invalidEntryNumber(number) }
        self.id = id
        self.number = number
        self.day = day
        self.description = description
        self.content = content
    }

    public var lines: [EntryLine] { content.lines }
    public var total: Money { content.total }

    /// Orden contable: por día y, dentro del mismo día, por número.
    ///
    /// La 2.9.1 desempataba por identificador, que es aleatorio. Aquí el
    /// identificador solo decide si dos números importados coinciden.
    static func precedes(_ lhs: Entry, _ rhs: Entry) -> Bool {
        if lhs.day != rhs.day { return lhs.day < rhs.day }
        if lhs.number != rhs.number { return lhs.number < rhs.number }
        return lhs.id < rhs.id
    }
}
