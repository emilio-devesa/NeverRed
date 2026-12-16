import NeverRedCore
import SwiftUI

/// Campo de texto con su nombre siempre a la vista.
///
/// En el iPhone, el sistema lo enseña dentro del campo, en un gris que apenas se
/// lee y que desaparece al escribir.
struct NamedField: View {
    let title: LocalizedStringResource
    @Binding var text: String
    /// Para las pruebas de interfaz. Solo lo lleva el campo, no su nombre.
    let identifier: String
    var example: LocalizedStringResource?
    var isSecure = false

    @FocusState private var isFocused: Bool

    var body: some View {
        #if os(iOS)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.caption).secondaryText().accessibilityHidden(true)
                field(Text(example ?? "").foregroundStyle(Color.secondaryText))
                    .focused($isFocused)
                    .accessibilityLabel(Text(title))
                    .accessibilityIdentifier(identifier)
            }
            .contentShape(.rect)
            .onTapGesture { isFocused = true }
        #else
            field(example.map { Text($0) }).accessibilityIdentifier(identifier)
        #endif
    }

    @ViewBuilder
    private func field(_ prompt: Text?) -> some View {
        if isSecure {
            SecureField(text: $text, prompt: prompt) { Text(title) }
        } else {
            TextField(text: $text, prompt: prompt) { Text(title) }
        }
    }
}

/// Campo para escribir una cifra, con su unidad a la vista.
private struct FigureField: View {
    let title: LocalizedStringResource
    @Binding var text: String
    let prompt: String
    let unit: Text
    var isWhole = false
    /// Al entrar se selecciona todo, para que escribir sustituya el valor. Sin
    /// esto, tocar el campo deja el cursor delante y «3» pasa a ser «53».
    var replacesOnFocus = false

    @FocusState private var isFocused: Bool
    @State private var selection: TextSelection?

    var body: some View {
        LabeledContent {
            HStack {
                TextField(text: $text, selection: $selection, prompt: Text(verbatim: prompt)) {
                    Text(title)
                }
                .focused($isFocused)
                .onChange(of: isFocused) {
                    guard replacesOnFocus, isFocused else { return }
                    selection = TextSelection(range: text.startIndex..<text.endIndex)
                }
                .labelsHidden()
                .multilineTextAlignment(.trailing)
                #if os(iOS)
                    .keyboardType(isWhole ? .numberPad : .decimalPad)
                #endif
                unit
                    .secondaryText()
                    .accessibilityHidden(true)
            }
        } label: {
            Text(title)
        }
    }
}

/// Campo para escribir un importe, con la divisa a la vista.
struct AmountField: View {
    let title: LocalizedStringResource
    @Binding var text: String
    let currency: CurrencyCode
    var replacesOnFocus = false

    @Environment(\.locale) private var locale

    var body: some View {
        FigureField(
            title: title, text: $text, prompt: "0\(locale.amountSeparator)00",
            unit: Text(verbatim: currency.value), replacesOnFocus: replacesOnFocus)
    }
}

/// Campo para escribir un tanto por ciento.
struct PercentageField: View {
    let title: LocalizedStringResource
    @Binding var text: String

    var body: some View {
        FigureField(
            title: title, text: $text, prompt: "0", unit: Text(verbatim: "%"),
            replacesOnFocus: true)
    }
}

/// Campo para escribir un plazo en años enteros.
struct YearsField: View {
    @Binding var text: String

    var body: some View {
        FigureField(
            title: .simulationTerm, text: $text, prompt: "0", unit: Text(.simulationYears),
            isWhole: true, replacesOnFocus: true)
    }
}

/// Importe con la divisa del libro y cifras alineadas.
struct AmountText: View {
    private let amount: Money

    @Environment(AppModel.self) private var model

    init(_ amount: Money) {
        self.amount = amount
    }

    var body: some View {
        Text(verbatim: amount.formatted(model.document.currency))
            .monospacedDigit()
    }
}

/// Concepto con su importe.
struct AmountRow: View {
    private let title: LocalizedStringResource
    private let amount: Money

    init(_ title: LocalizedStringResource, _ amount: Money) {
        self.title = title
        self.amount = amount
    }

    var body: some View {
        AdaptiveRow {
            Text(title)
        } trailing: {
            AmountText(amount)
        }
        .accessibilityElement(children: .combine)
    }
}

/// Elige entre todo el libro (`nil`) y un mes.
struct PeriodPicker: View {
    @Binding var month: CalendarMonth?

    @Environment(AppModel.self) private var model

    var body: some View {
        Picker(selection: isMonthly) {
            Text(.accountAll).tag(false)
            Text(.accountMonthly).tag(true)
        } label: {
            Text(.accountPeriod)
        }
        .pickerStyle(.segmented)
        .labelsHidden()
        if let month {
            MonthBar(
                month: Binding {
                    month
                } set: {
                    self.month = $0
                }, today: model.today.month,
                months: JournalFilter.months(in: model.ledger, today: model.today))
        }
    }

    private var isMonthly: Binding<Bool> {
        Binding {
            month != nil
        } set: {
            month = $0 ? model.today.month : nil
        }
    }
}

struct CurrencyPicker: View {
    @Binding var selection: CurrencyCode

    var body: some View {
        Picker(selection: $selection) {
            ForEach(options, id: \.self) { code in
                Text(verbatim: "\(code.value) · \(code.name())").tag(code)
            }
        } label: {
            Text(.welcomeCurrency)
        }
    }

    /// Conserva la actual aunque venga de otra versión y no se ofrezca.
    private var options: [CurrencyCode] {
        let known = CurrencyCode.selectable
        return known.contains(selection) ? known : [selection] + known
    }
}

/// Selector de cuenta por código y nombre.
struct AccountPicker: View {
    let title: LocalizedStringResource
    let accounts: [Account]
    @Binding var selection: Account.ID?

    var body: some View {
        Picker(selection: $selection) {
            if selection == nil {
                Text(.entryAccountNone).tag(Account.ID?.none)
            }
            ForEach(accounts) { account in
                account.label.tag(Optional(account.id))
            }
        } label: {
            Text(title)
        }
    }
}

/// Fecha contable. El día elegido no depende de la hora.
struct DayPicker: View {
    let title: LocalizedStringResource
    @Binding var day: CalendarDay

    @Environment(AppModel.self) private var model

    var body: some View {
        DatePicker(selection: date, displayedComponents: .date) { Text(title) }
            .environment(\.timeZone, model.timeZone)
    }

    private var date: Binding<Date> {
        Binding {
            day.date(in: model.timeZone)
        } set: {
            day = CalendarDay(containing: $0, in: model.timeZone) ?? day
        }
    }
}

/// Lo que impide guardar. Lleva símbolo para no depender del color.
struct IssueText: View {
    private let text: LocalizedStringResource

    init(_ text: LocalizedStringResource) {
        self.text = text
    }

    var body: some View {
        Label {
            Text(text)
        } icon: {
            Image(systemName: "exclamationmark.circle")
        }
        .accessibilityIdentifier("issue")
    }
}

/// Dos textos en una línea o, con letra muy grande, uno debajo del otro.
struct AdaptiveRow<Leading: View, Trailing: View>: View {
    @ViewBuilder let leading: Leading
    @ViewBuilder let trailing: Trailing

    @Environment(\.dynamicTypeSize) private var size

    var body: some View {
        if size.isAccessibilitySize {
            VStack(alignment: .leading) {
                leading
                trailing
            }
        } else {
            HStack(alignment: .firstTextBaseline) {
                leading
                Spacer(minLength: 12)
                trailing
            }
        }
    }
}

extension Account {
    var title: String { code.isEmpty ? name : "\(code) · \(name)" }

    /// Código y nombre, y si está archivada.
    var label: Text { Text(verbatim: labelText) }

    var labelText: String {
        isArchived ? String(localized: .entryAccountArchived(name: title)) : title
    }
}
