import NeverRedCore
import SwiftUI

/// Calculadoras y cotizaciones, que no leen ni cambian la contabilidad.
struct ToolsView: View {
    var body: some View {
        List {
            Section {
                NavigationLink(value: Navigator.Route.loan) {
                    Label(.loanTitle, systemImage: "building.columns")
                }
                .accessibilityIdentifier("tools.loan")
                NavigationLink(value: Navigator.Route.savings) {
                    Label(.savingsTitle, systemImage: "chart.line.uptrend.xyaxis")
                }
                .accessibilityIdentifier("tools.savings")
                NavigationLink(value: Navigator.Route.market) {
                    Label(.marketTitle, systemImage: "chart.xyaxis.line")
                }
                .accessibilityIdentifier("tools.market")
            } footer: {
                Text(.toolsHelp)
                    .secondaryText()
            }
        }
        .navigationTitle(Text(.sectionTools))
    }
}

/// Cuota, intereses y reparto por años de un préstamo.
struct LoanView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var navigator = model.navigator
        Form {
            Section {
                AmountField(
                    title: .loanAmount, text: $navigator.loan.amount,
                    currency: model.document.currency, replacesOnFocus: true
                )
                .accessibilityIdentifier("loan.amount")
                PercentageField(title: .loanRate, text: $navigator.loan.rate)
                    .accessibilityIdentifier("loan.rate")
                YearsField(text: $navigator.loan.years)
                    .accessibilityIdentifier("loan.years")
            } footer: {
                Text(.loanHelp)
                    .secondaryText()
            }
            SimulationResult(result: Result(catching: navigator.loan.quote)) { quote in
                Section {
                    AmountRow(.loanMonthly, quote.monthlyPayment).fontWeight(.semibold)
                        .accessibilityIdentifier("loan.monthly")
                    AmountRow(.loanTotal, quote.total)
                    AmountRow(.loanInterestTotal, quote.interest)
                } header: {
                    Text(.simulationResult).secondaryText()
                }
                YearlySections(
                    years: quote.simulatedYears, base: .loanPrincipal, top: .loanInterest,
                    total: .loanYearly, chart: .loanChart)
            }
        }
        .modifier(SimulatorStyle(title: .loanTitle))
    }
}

/// Valor futuro de un ahorro con aportaciones mensuales.
struct SavingsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var navigator = model.navigator
        Form {
            Section {
                AmountField(
                    title: .savingsInitial, text: $navigator.savings.initial,
                    currency: model.document.currency, replacesOnFocus: true
                )
                .accessibilityIdentifier("savings.initial")
                AmountField(
                    title: .savingsMonthly, text: $navigator.savings.monthly,
                    currency: model.document.currency, replacesOnFocus: true
                )
                .accessibilityIdentifier("savings.monthly")
                PercentageField(title: .savingsRate, text: $navigator.savings.rate)
                    .accessibilityIdentifier("savings.rate")
                YearsField(text: $navigator.savings.years)
                    .accessibilityIdentifier("savings.years")
            } footer: {
                Text(.savingsHelp)
                    .secondaryText()
            }
            SimulationResult(result: Result(catching: navigator.savings.growth)) { growth in
                Section {
                    AmountRow(.savingsValue, growth.finalValue).fontWeight(.semibold)
                        .accessibilityIdentifier("savings.value")
                    AmountRow(.savingsContributed, growth.contributed)
                    AmountRow(.savingsGain, growth.gain)
                } header: {
                    Text(.simulationResult).secondaryText()
                }
                YearlySections(
                    years: growth.simulatedYears, base: .savingsContributed, top: .savingsGain,
                    total: .savingsYearValue, chart: .savingsChart)
            }
        }
        .modifier(SimulatorStyle(title: .savingsTitle))
    }
}

/// El resultado o, si falta algo, qué hay que corregir.
private struct SimulationResult<Value, Content: View>: View {
    let result: Result<Value, SimulationIssue>
    @ViewBuilder let content: (Value) -> Content

    var body: some View {
        switch result {
        case .success(let value): content(value)
        case .failure(let issue): Section { IssueText(issue.message) }
        }
    }
}

/// Gráfica por años y, debajo, las cifras de todos.
private struct YearlySections: View {
    let years: [SimulatedYear]
    let base: LocalizedStringResource
    let top: LocalizedStringResource
    let total: LocalizedStringResource
    let chart: LocalizedStringResource

    var body: some View {
        Section {
            YearlyChart(years: years, base: base, top: top, total: total, label: chart)
        } header: {
            Text(.simulationChart).secondaryText()
        } footer: {
            Group {
                #if os(iOS)
                    Text(.simulationHelpTouch)
                #else
                    Text(.simulationHelpPointer)
                #endif
            }
            .secondaryText()
        }
        Section {
            ForEach(years) { year in
                VStack(alignment: .leading, spacing: 4) {
                    Text(.simulationYear(year: year.number)).font(.headline)
                    AmountRow(base, year.base)
                    AmountRow(top, year.top)
                    AmountRow(total, year.total)
                }
                .accessibilityElement(children: .combine)
            }
        } header: {
            Text(.simulationTable).secondaryText()
        }
    }
}

private struct SimulatorStyle: ViewModifier {
    let title: LocalizedStringResource

    func body(content: Content) -> some View {
        content
            .formStyle(.grouped)
            .navigationTitle(Text(title))
            #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
                // El teclado de cifras no tiene tecla para cerrarlo.
                .scrollDismissesKeyboard(.immediately)
            #endif
    }
}
