import NeverRedCore
import SwiftUI

/// Campo para escribir un importe, con la divisa a la vista.
struct AmountField: View {
    let title: LocalizedStringResource
    @Binding var text: String
    let currency: CurrencyCode

    @Environment(\.locale) private var locale

    var body: some View {
        LabeledContent {
            HStack {
                TextField(text: $text, prompt: Text(verbatim: "0\(locale.amountSeparator)00")) {
                    Text(title)
                }
                .labelsHidden()
                .multilineTextAlignment(.trailing)
                #if os(iOS)
                    .keyboardType(.decimalPad)
                #endif
                Text(verbatim: currency.value)
                    .foregroundStyle(.secondary)
                    .accessibilityHidden(true)
            }
        } label: {
            Text(title)
        }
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
                label(for: account).tag(Optional(account.id))
            }
        } label: {
            Text(title)
        }
    }

    private func label(for account: Account) -> Text {
        account.isArchived
            ? Text(.entryAccountArchived(name: account.title)) : Text(verbatim: account.title)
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
}
