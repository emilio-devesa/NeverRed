import Foundation

// Estimaciones, no contabilidad: usan coma flotante y dan las mismas cifras que
// la 2.9.1. Sus resultados nunca se convierten en asientos.

/// Por qué no se puede hacer una simulación.
public enum SimulationError: Error, Equatable, Sendable {
    case amountOutOfRange
    case contributionOutOfRange
    case rateOutOfRange
    case yearsOutOfRange
    /// Datos válidos cuyo resultado no cabe en un importe.
    case resultTooLarge
}

/// Límites de la 2.9.1.
public enum SimulationLimits {
    public static let amount = Money(cents: 100_000_000_000)
    public static let contribution = Money(cents: 1_000_000_000)
    public static let rate = 0.0...100.0
    public static let years = 1...50

    fileprivate static func check(
        rate: Double, years: Int
    ) throws(SimulationError) {
        guard Self.rate.contains(rate) else { throw .rateOutOfRange }
        guard Self.years.contains(years) else { throw .yearsOutOfRange }
    }
}

/// Préstamo de cuota constante (sistema francés).
public struct LoanQuote: Equatable, Sendable {
    public struct Year: Equatable, Sendable {
        public let number: Int
        /// Lo que se devuelve del préstamo ese año.
        public let principal: Money
        public let interest: Money
    }

    public let monthlyPayment: Money
    /// Todas las cuotas sin redondear, sumadas. Puede diferir en céntimos del
    /// importe más los intereses, que se redondean cada mes.
    public let total: Money
    public let interest: Money
    public let years: [Year]

    public var yearlyPayment: Money { Money(cents: monthlyPayment.cents * 12) }

    /// - Parameter annualRate: TIN en tanto por ciento.
    public init(
        principal: Money, annualRate: Double, years termInYears: Int
    ) throws(SimulationError) {
        guard principal > .zero, principal <= SimulationLimits.amount else {
            throw .amountOutOfRange
        }
        try SimulationLimits.check(rate: annualRate, years: termInYears)

        let months = Double(termInYears * 12)
        let rate = annualRate / 100 / 12
        let amount = principal.decimal
        let payment = rate == 0 ? amount / months : amount * rate / (1 - pow(1 + rate, -months))

        var balance = amount
        var years: [Year] = []
        var totalInterest = 0.0
        for number in 1...termInYears {
            var repaid = 0.0
            var interest = 0.0
            for _ in 1...12 {
                let monthInterest = balance * rate
                let monthRepaid = min(payment - monthInterest, balance)
                balance = try Money(rounding: balance - monthRepaid).decimal
                interest = try Money(rounding: interest + monthInterest).decimal
                repaid = try Money(rounding: repaid + monthRepaid).decimal
                if balance <= 0 { break }
            }
            totalInterest = try Money(rounding: totalInterest + interest).decimal
            years.append(
                Year(
                    number: number, principal: try Money(rounding: repaid),
                    interest: try Money(rounding: interest)))
            if balance <= 0 { break }
        }
        monthlyPayment = try Money(rounding: payment)
        total = try Money(rounding: payment * months)
        self.interest = try Money(rounding: totalInterest)
        self.years = years
    }
}

/// Ahorro con aportaciones mensuales e interés compuesto cada mes.
public struct SavingsGrowth: Equatable, Sendable {
    public struct Year: Equatable, Sendable {
        public let number: Int
        /// Lo aportado desde el principio hasta el final de ese año.
        public let contributed: Money
        public let value: Money

        public var gain: Money { value - contributed }
    }

    /// Un elemento por año; nunca está vacío.
    public let years: [Year]
    public let contributed: Money
    public let finalValue: Money

    public var gain: Money { finalValue - contributed }

    /// - Parameter annualRate: rentabilidad anual en tanto por ciento.
    public init(
        initial: Money, monthly: Money, annualRate: Double, years termInYears: Int
    ) throws(SimulationError) {
        guard initial >= .zero, initial <= SimulationLimits.amount else {
            throw .amountOutOfRange
        }
        guard monthly >= .zero, monthly <= SimulationLimits.contribution else {
            throw .contributionOutOfRange
        }
        try SimulationLimits.check(rate: annualRate, years: termInYears)

        let rate = annualRate / 100 / 12
        var contributed = initial
        var value = initial
        var years: [Year] = []
        for number in 1...termInYears {
            var amount = value.decimal
            for _ in 1...12 {
                amount = amount * (1 + rate) + monthly.decimal
                contributed += monthly
            }
            value = try Money(rounding: amount)
            years.append(Year(number: number, contributed: contributed, value: value))
        }
        self.years = years
        self.contributed = contributed
        finalValue = value
    }
}

extension Money {
    fileprivate var decimal: Double { Double(cents) / 100 }

    /// Redondea como la 2.9.1: mira el tercer decimal del número escrito con sus
    /// cifras mínimas, de modo que 1,005 sube a 1,01.
    ///
    /// Solo para estimaciones. La contabilidad nunca redondea.
    fileprivate init(rounding value: Double) throws(SimulationError) {
        guard value.magnitude <= Money.maximumAmount.decimal,
            var exact = Decimal(
                string: value.description, locale: Locale(identifier: "en_US_POSIX"))
        else { throw .resultTooLarge }
        exact *= 100
        var rounded = Decimal()
        NSDecimalRound(&rounded, &exact, 0, .plain)
        self.init(cents: NSDecimalNumber(decimal: rounded).int64Value)
    }
}
