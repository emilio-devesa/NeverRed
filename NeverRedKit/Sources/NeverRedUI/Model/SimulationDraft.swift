import NeverRedCore

/// Por qué no hay resultado con lo escrito en un simulador.
enum SimulationIssue: Error, Equatable {
    case amount(MoneyInputError)
    case rate
    case years
    case simulation(SimulationError)
}

/// Datos del simulador de préstamos tal como se están escribiendo.
///
/// Los valores iniciales son los de la 2.9.1.
struct LoanDraft: Equatable {
    var amount = "120000"
    var rate = "3"
    var years = "25"

    func quote() throws(SimulationIssue) -> LoanQuote {
        let principal = try amount.simulatedMoney(emptyIsZero: false)
        guard principal > .zero else { throw .amount(.empty) }
        let rate = try rate.percentage()
        let years = try years.wholeYears()
        do {
            return try LoanQuote(principal: principal, annualRate: rate, years: years)
        } catch {
            throw .simulation(error)
        }
    }
}

/// Datos del simulador de rendimientos tal como se están escribiendo.
struct SavingsDraft: Equatable {
    var initial = "10000"
    var monthly = "200"
    var rate = "5"
    var years = "10"

    /// Como en la 2.9.1, un importe vacío es cero.
    func growth() throws(SimulationIssue) -> SavingsGrowth {
        let initial = try initial.simulatedMoney(emptyIsZero: true)
        let monthly = try monthly.simulatedMoney(emptyIsZero: true)
        let rate = try rate.percentage()
        let years = try years.wholeYears()
        do {
            return try SavingsGrowth(
                initial: initial, monthly: monthly, annualRate: rate, years: years)
        } catch {
            throw .simulation(error)
        }
    }
}

extension String {
    fileprivate func simulatedMoney(emptyIsZero: Bool) throws(SimulationIssue) -> Money {
        do {
            return try Money(userInput: self)
        } catch .empty where emptyIsZero {
            return .zero
        } catch {
            throw .amount(error)
        }
    }

    /// Tanto por ciento con coma o punto. No admite miles, así que «2,375» no es
    /// dudoso como lo sería en un importe.
    fileprivate func percentage() throws(SimulationIssue) -> Double {
        let parts = trimmed.split(
            omittingEmptySubsequences: false, whereSeparator: { $0 == "," || $0 == "." })
        guard (1...2).contains(parts.count), parts.allSatisfy(\.isNumeric),
            let value = Double(parts.joined(separator: "."))
        else { throw .rate }
        return value
    }

    fileprivate func wholeYears() throws(SimulationIssue) -> Int {
        guard trimmed[...].isNumeric, let value = Int(trimmed) else { throw .years }
        return value
    }
}

extension Substring {
    fileprivate var isNumeric: Bool { !isEmpty && utf8.allSatisfy { (48...57).contains($0) } }
}

// MARK: - Gráfica y tabla

/// Cifras de un año, para la gráfica de barras apiladas y la tabla.
struct SimulatedYear: Equatable, Identifiable {
    let number: Int
    /// Parte de abajo de la barra.
    let base: Money
    /// Parte de arriba.
    let top: Money
    /// Cifra conjunta que se enseña con ellas.
    let total: Money

    var id: String { String(number) }
}

extension LoanQuote {
    /// La cuota anual es la de 2.9.1: doce cuotas redondeadas, que puede diferir
    /// en céntimos del capital más los intereses.
    var simulatedYears: [SimulatedYear] {
        years.map {
            SimulatedYear(
                number: $0.number, base: $0.principal, top: $0.interest, total: yearlyPayment)
        }
    }
}

extension SavingsGrowth {
    var simulatedYears: [SimulatedYear] {
        years.map {
            SimulatedYear(number: $0.number, base: $0.contributed, top: $0.gain, total: $0.value)
        }
    }
}

extension [SimulatedYear] {
    /// Años con nombre en el eje: como mucho seis, para que quepan.
    var axisYears: [String] {
        let step = Swift.max(1, Int((Double(count) / 6).rounded(.up)))
        return stride(from: step - 1, to: count, by: step).map { self[$0].id }
    }
}
