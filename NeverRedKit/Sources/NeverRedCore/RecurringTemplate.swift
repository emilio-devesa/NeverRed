/// Plantilla que genera un asiento cada mes.
public struct RecurringTemplate: Identifiable, Hashable, Sendable {
    public typealias ID = Identifier<RecurringTemplate>

    /// Hasta el 28 para que el día exista en todos los meses.
    public static let validDays = 1...28

    public let id: ID
    public let description: String
    public let dayOfMonth: Int
    public let content: BalancedLines
    /// Último mes generado; `nil` si aún está pendiente.
    public let lastGenerated: CalendarMonth?

    public init(
        id: ID, description: String, dayOfMonth: Int, content: BalancedLines,
        lastGenerated: CalendarMonth? = nil
    ) throws(LedgerError) {
        guard !description.isBlank else { throw .emptyDescription }
        guard Self.validDays.contains(dayOfMonth) else { throw .invalidTemplateDay(dayOfMonth) }
        self.id = id
        self.description = description
        self.dayOfMonth = dayOfMonth
        self.content = content
        self.lastGenerated = lastGenerated
    }

    public var lines: [EntryLine] { content.lines }
    public var total: Money { content.total }

    /// Un mes ya generado, o anterior al último generado, no está pendiente:
    /// atrasar el reloj del dispositivo no debe duplicar asientos.
    public func isPending(in month: CalendarMonth) -> Bool {
        lastGenerated.map { $0 < month } ?? true
    }
}
