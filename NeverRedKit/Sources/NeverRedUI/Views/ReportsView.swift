import NeverRedCore
import SwiftUI

/// Resultados y balance general, de todo el libro o de un mes.
struct ReportsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var navigator = model.navigator
        let month = navigator.reportMonth
        let report = model.ledger.report(for: month)
        List {
            Section {
                NavigationLink(value: Navigator.Route.evolution) {
                    Label(.evolutionTitle, systemImage: "chart.xyaxis.line")
                }
                .accessibilityIdentifier("reports.evolution")
                NavigationLink(value: Navigator.Route.trialBalance) {
                    Label(.trialTitle, systemImage: "equal.circle")
                }
                .accessibilityIdentifier("reports.trial")
            }
            Section { PeriodPicker(month: $navigator.reportMonth) }
            results(report.results)
            balance(report.balance, month)
        }
        .navigationTitle(Text(.sectionReports))
    }

    private func results(_ totals: TypeTotals) -> some View {
        Section {
            AmountRow(.reportIncome, totals[.income])
            AmountRow(.reportExpenses, totals[.expense])
            AmountRow(.reportResult, totals.result).fontWeight(.semibold)
        } header: {
            Text(.reportResults).secondaryText()
        } footer: {
            Text(totals.resultMessage)
                .secondaryText()
        }
    }

    private func balance(_ totals: TypeTotals, _ month: CalendarMonth?) -> some View {
        Section {
            AmountRow(.homeAssets, totals[.asset])
            AmountRow(.homeLiabilities, totals[.liability])
            AmountRow(.homeNetWorth, totals.netWorth).fontWeight(.semibold)
            AmountRow(.reportEquity, totals[.equity])
            AmountRow(.reportCumulative, totals.result)
        } header: {
            Group {
                if let month {
                    Text(.reportBalanceMonth(month: month.formatted()))
                } else {
                    Text(.reportBalance)
                }
            }
            .secondaryText()
        } footer: {
            // Un libro válido siempre cuadra: no puede existir de otra forma.
            Label(.reportBalanced, systemImage: "checkmark.circle")
                .secondaryText()
        }
    }
}

extension TypeTotals {
    var resultMessage: LocalizedStringResource {
        if self[.income] == .zero, self[.expense] == .zero { return .reportResultNone }
        if result == .zero { return .reportResultEven }
        return result > .zero ? .reportResultPositive : .reportResultNegative
    }
}

/// Saldo diario de los activos o de los pasivos, con gráfica y tabla.
struct EvolutionView: View {
    @Environment(AppModel.self) private var model
    @State private var group = BalanceSeries.Group.assets

    var body: some View {
        let evolution = Evolution(model.ledger.balanceSeries(of: group, endingOn: model.today))
        List {
            Section {
                Picker(selection: $group) {
                    Text(.evolutionAssets).tag(BalanceSeries.Group.assets)
                    Text(.evolutionLiabilities).tag(BalanceSeries.Group.liabilities)
                } label: {
                    Text(.evolutionGroup)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            if evolution.isEmpty {
                ContentUnavailableView {
                    Label(.evolutionEmpty, systemImage: "chart.xyaxis.line")
                }
            } else {
                Section {
                    EvolutionChart(evolution: evolution, group: group).id(group)
                } header: {
                    Text(.evolutionPeriod).secondaryText()
                } footer: {
                    Group {
                        #if os(iOS)
                            Text(.evolutionHelpTouch)
                        #else
                            Text(.evolutionHelpPointer)
                        #endif
                    }
                    .secondaryText()
                }
                Section {
                    ForEach(
                        model.ledger.monthEndBalances(of: group, through: model.today.month),
                        id: \.days, content: monthEnd)
                } header: {
                    Text(.evolutionMonthEnd).secondaryText()
                }
            }
        }
        .navigationTitle(Text(.evolutionTitle))
    }

    /// El total del mes y, al desplegarlo, el saldo de cada cuenta.
    private func monthEnd(_ series: BalanceSeries) -> some View {
        DisclosureGroup {
            ForEach(series.lines, id: \.account.id) { line in
                AdaptiveRow {
                    line.account.label
                } trailing: {
                    AmountText(line.balances.last ?? .zero)
                }
                .accessibilityElement(children: .combine)
            }
        } label: {
            AdaptiveRow {
                Text(verbatim: series.days.last?.month.formatted() ?? "")
            } trailing: {
                AmountText(series.total.last ?? .zero).fontWeight(.semibold)
            }
            .accessibilityElement(children: .combine)
        }
    }
}

/// Sumas al debe y al haber de cada cuenta con movimientos.
struct TrialBalanceView: View {
    @Environment(AppModel.self) private var model
    @State private var file: ExportFile?

    var body: some View {
        let trial = model.ledger.trialBalance()
        List {
            if trial.rows.isEmpty {
                ContentUnavailableView {
                    Label(.accountEmpty, systemImage: "equal.circle")
                }
            } else {
                Section {
                    AmountRow(.entryDebit, trial.debit)
                    AmountRow(.entryCredit, trial.credit)
                } header: {
                    Text(.trialTotals).secondaryText()
                } footer: {
                    Label(.trialBalanced, systemImage: "checkmark.circle")
                        .secondaryText()
                }
                Section {
                    ForEach(trial.rows, id: \.account.id) { row in
                        NavigationLink(value: Navigator.Route.account(row.account.id)) {
                            TrialRow(row: row)
                        }
                    }
                } header: {
                    Text(.sectionAccounts).secondaryText()
                }
            }
        }
        .navigationTitle(Text(.trialTitle))
        .toolbar {
            Button(.csvExport, systemImage: "square.and.arrow.up") {
                file = .trialBalance(model.ledger, on: model.today)
            }
            .disabled(trial.rows.isEmpty)
        }
        .modifier(FileSaver(file: $file))
        #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
        #endif
    }
}

private struct TrialRow: View {
    let row: TrialBalance.Row

    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            AdaptiveRow {
                row.account.label
            } trailing: {
                AmountText(row.balance).fontWeight(.semibold)
            }
            AdaptiveRow {
                Text(row.account.type.name)
            } trailing: {
                Text(
                    .trialSums(
                        debit: row.totals.debit.formatted(model.document.currency),
                        credit: row.totals.credit.formatted(model.document.currency))
                )
                .monospacedDigit()
            }
            .font(.subheadline)
            .secondaryText()
        }
        .accessibilityElement(children: .combine)
    }
}
