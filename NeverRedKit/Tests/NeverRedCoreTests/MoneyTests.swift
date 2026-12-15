import Testing

@testable import NeverRedCore

@Suite("Importes")
struct MoneyTests {
    @Test(arguments: [
        ("12,50", 1250), ("12.50", 1250), ("12,5", 1250), (" 12 ", 1200), ("12,", 1200),
        ("1.234,56", 123_456), ("1,234.56", 123_456), ("1.234.567,8", 123_456_780),
        ("1234,56", 123_456), ("0,01", 1), ("0", 0),
        ("9.999.999.999.999,99", 999_999_999_999_999),
    ])
    func accepted(text: String, cents: Int64) throws {
        #expect(try Money(userInput: text).cents == cents)
    }

    @Test(arguments: [
        ("", MoneyInputError.empty), ("   ", .empty), ("-5", .negative),
        ("1.234", .ambiguousSeparator), ("12,345", .ambiguousSeparator),
        ("1234,567", .tooManyDecimals), ("0,005", .tooManyDecimals), ("1,0000", .tooManyDecimals),
        ("1.234,567", .tooManyDecimals),
        ("1e3", .malformed), ("+5", .malformed), (",5", .malformed), ("1 000", .malformed),
        ("1_000", .malformed), ("٣", .malformed), ("5 €", .malformed), ("1.23,45", .malformed),
        ("1.234.567", .malformed), ("1,234,56", .malformed), ("0.123,45", .malformed),
        ("1..2", .malformed), (".", .malformed), ("NaN", .malformed),
        ("10000000000000", .tooLarge), ("99999999999999999999999999", .tooLarge),
    ])
    func rejected(text: String, error: MoneyInputError) {
        #expect(throws: error) { try Money(userInput: text) }
    }

    @Test func tenthsAddUpExactly() throws {
        let sum = try Money(userInput: "0,10") + Money(userInput: "0,20")
        #expect(sum == Money(cents: 30))
    }

    @Test func checkedAdditionDetectsOverflow() {
        #expect(Money(cents: .max).adding(Money(cents: 1)) == nil)
        #expect(Money(cents: .min).adding(Money(cents: -1)) == nil)
        #expect(Money(cents: 1).adding(Money(cents: 2)) == Money(cents: 3))
    }
}
