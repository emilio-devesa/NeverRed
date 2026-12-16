import Charts
import NeverRedCore
import NeverRedMarket
import SwiftUI

/// Ingresos y gastos de los últimos 6 meses, con las cifras de un mes.
struct FlowSection: View {
    @Environment(AppModel.self) private var model
    @State private var selection: String?

    var body: some View {
        let flows = model.ledger.monthlyFlows(through: model.today.month)
        Section {
            if flows.allSatisfy({ $0.income == .zero && $0.expenses == .zero }) {
                Text(.flowEmpty).secondaryText()
            } else {
                if let shown = flows.first(where: { $0.id == selection }) ?? flows.last {
                    VStack(alignment: .leading, spacing: 10) {
                        Text(verbatim: shown.month.formatted()).font(.headline)
                        chart(flows, shown: shown)
                    }
                    figures(shown)
                }
                DisclosureGroup {
                    ForEach(flows.reversed()) { flow in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(verbatim: flow.month.formatted()).font(.headline)
                            AmountRow(.reportIncome, flow.income)
                            AmountRow(.reportExpenses, flow.expenses)
                        }
                        .accessibilityElement(children: .combine)
                    }
                } label: {
                    Text(.flowTable)
                }
            }
        } header: {
            Text(.flowTitle).secondaryText()
        }
    }

    private func chart(_ flows: [MonthlyFlow], shown: MonthlyFlow) -> some View {
        Chart(flows) { flow in
            bar(flow, "income", flow.income, .income)
            bar(flow, "expenses", flow.expenses, .expenses)
        }
        .chartXAxis {
            AxisMarks { value in
                AxisValueLabel(collisionResolution: .greedy) {
                    if let id = value.as(String.self),
                        let flow = flows.first(where: { $0.id == id })
                    {
                        Text(verbatim: flow.month.shortName()).secondaryText()
                    }
                }
            }
        }
        .modifier(AmountAxis())
        .modifier(PointSelection(selection: $selection))
        .reading(reading(flows), at: flows.firstIndex(of: shown) ?? 0) {
            selection = flows[$0].id
        }
        .accessibilityIdentifier("home.chart")
    }

    private func reading(_ flows: [MonthlyFlow]) -> ChartReading {
        let currency = model.document.currency
        return ChartReading(
            label: .flowChart, count: flows.count, isContinuous: false,
            series: [
                .init(String(localized: .reportIncome), flows.map(\.income), currency),
                .init(String(localized: .reportExpenses), flows.map(\.expenses), currency),
            ]
        ) { flows[$0].month.formatted() }
    }

    private func bar(
        _ flow: MonthlyFlow, _ kind: String, _ amount: Money, _ color: Color
    ) -> some ChartContent {
        BarMark(x: .value("month", flow.id), y: .value("amount", amount.plotted))
            .position(by: .value("kind", kind))
            .foregroundStyle(color)
            .cornerRadius(3)
            .opacity(selection == nil || selection == flow.id ? 1 : 0.4)
    }

    @ViewBuilder
    private func figures(_ flow: MonthlyFlow) -> some View {
        SeriesRow(color: .income, amount: flow.income) { Text(.reportIncome) }
        SeriesRow(color: .expenses, amount: flow.expenses) { Text(.reportExpenses) }
    }
}

/// Saldos de los últimos 180 días, con las cifras del día elegido.
struct EvolutionChart: View {
    let evolution: Evolution
    let group: BalanceSeries.Group

    @Environment(AppModel.self) private var model
    @State private var selection: Int?

    var body: some View {
        let last = evolution.days.count - 1
        let shown = min(max(selection ?? last, 0), last)
        VStack(alignment: .leading, spacing: 10) {
            Text(verbatim: evolution.days[shown].formatted()).font(.headline)
                .accessibilityIdentifier("evolution.day")
            chart(shown: shown, last: last)
        }
        ForEach(evolution.lines) { line in
            SeriesRow(
                color: color(of: line.id), isDashed: line.id == .total,
                amount: line.balances[shown]
            ) {
                Text(verbatim: name(of: line.id)).fontWeight(line.id == .total ? .semibold : nil)
            }
        }
    }

    private func chart(shown: Int, last: Int) -> some View {
        Chart {
            ForEach(evolution.lines) { line in
                ForEach(evolution.days.indices, id: \.self) { index in
                    LineMark(
                        x: .value("day", index),
                        y: .value("balance", line.balances[index].plotted),
                        series: .value("account", String(describing: line.id)))
                }
                .foregroundStyle(color(of: line.id))
                .lineStyle(StrokeStyle(lineWidth: 2, dash: line.id == .total ? [6, 3] : []))
                if selection != nil {
                    PointMark(
                        x: .value("day", shown),
                        y: .value("balance", line.balances[shown].plotted)
                    )
                    .foregroundStyle(color(of: line.id))
                }
            }
            if selection != nil {
                RuleMark(x: .value("day", shown))
                    .foregroundStyle(Color.secondaryText)
                    .lineStyle(StrokeStyle(lineWidth: 1))
            }
        }
        .chartXScale(domain: 0...max(last, 1))
        .chartXAxis {
            AxisMarks(values: evolution.monthStarts) { value in
                AxisGridLine()
                AxisValueLabel(collisionResolution: .greedy) {
                    if let index = value.as(Int.self) {
                        Text(verbatim: evolution.days[index].month.shortName()).secondaryText()
                    }
                }
            }
        }
        .modifier(AmountAxis())
        .modifier(PointSelection(selection: $selection))
        .reading(reading, at: shown) { selection = $0 }
        .accessibilityIdentifier("evolution.chart")
    }

    /// Cada gesto avanza una semana: de día en día serían 180.
    private var reading: ChartReading {
        ChartReading(
            label: .evolutionChart, count: evolution.days.count, step: 7, isContinuous: true,
            series: evolution.lines.map {
                .init(name(of: $0.id), $0.balances, model.document.currency)
            }
        ) { evolution.days[$0].formatted() }
    }

    private func color(of line: Evolution.Kind) -> Color {
        switch line {
        case .account:
            evolution.lines.firstIndex { $0.id == line }.map { Color.accountSeries[$0] } ?? .others
        case .others: .others
        case .total: .primary
        }
    }

    private func name(of line: Evolution.Kind) -> String {
        switch line {
        case .account(let id): model.ledger.account(id)?.labelText ?? ""
        case .others: String(localized: .evolutionOthers)
        case .total: String(localized: group.totalName)
        }
    }
}

/// Barras apiladas por año de una simulación, con las cifras de uno.
struct YearlyChart: View {
    let years: [SimulatedYear]
    let base: LocalizedStringResource
    let top: LocalizedStringResource
    let total: LocalizedStringResource
    let label: LocalizedStringResource

    @Environment(AppModel.self) private var model
    @State private var selection: String?

    var body: some View {
        if let shown = years.first(where: { $0.id == selection }) ?? years.last {
            VStack(alignment: .leading, spacing: 10) {
                Text(.simulationYear(year: shown.number)).font(.headline)
                    .accessibilityIdentifier("simulation.year")
                chart(shown: shown)
            }
            SeriesRow(color: .simulationBase, amount: shown.base) { Text(base) }
            SeriesRow(color: .simulationTop, amount: shown.top) { Text(top) }
            AmountRow(total, shown.total).fontWeight(.semibold)
        }
    }

    private func chart(shown: SimulatedYear) -> some View {
        Chart(years) { year in
            bar(year, year.base, .simulationBase)
            bar(year, year.top, .simulationTop)
        }
        .chartXAxis {
            AxisMarks(values: years.axisYears) { _ in
                AxisValueLabel().foregroundStyle(Color.secondaryText)
            }
        }
        .modifier(AmountAxis())
        .modifier(PointSelection(selection: $selection))
        .reading(reading, at: years.firstIndex(of: shown) ?? 0) { selection = years[$0].id }
        .accessibilityIdentifier("simulation.chart")
    }

    private var reading: ChartReading {
        let currency = model.document.currency
        return ChartReading(
            label: label, count: years.count, isContinuous: false,
            series: [
                .init(String(localized: base), years.map(\.base), currency),
                .init(String(localized: top), years.map(\.top), currency),
                .init(String(localized: total), years.map(\.total), currency),
            ]
        ) { String(localized: .simulationYear(year: years[$0].number)) }
    }

    private func bar(_ year: SimulatedYear, _ amount: Money, _ color: Color) -> some ChartContent {
        BarMark(x: .value("year", year.id), y: .value("amount", amount.plotted))
            .foregroundStyle(color)
            .opacity(selection == nil || selection == year.id ? 1 : 0.4)
    }
}

/// Cierres de un valor, con el del día elegido.
struct PriceChart: View {
    let series: PriceSeries

    @State private var selection: Int?

    var body: some View {
        let last = series.points.count - 1
        let shown = min(max(selection ?? last, 0), last)
        let point = series.points[shown]
        VStack(alignment: .leading, spacing: 10) {
            AdaptiveRow {
                Text(verbatim: point.day.formatted())
            } trailing: {
                Text(verbatim: point.close.priceText()).monospacedDigit()
            }
            .font(.headline)
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("quote.point")
            chart(shown: shown, last: last)
        }
    }

    private func chart(shown: Int, last: Int) -> some View {
        Chart {
            ForEach(series.points.indices, id: \.self) { index in
                LineMark(
                    x: .value("day", index), y: .value("close", series.points[index].close))
            }
            .foregroundStyle(Color.prices)
            .lineStyle(StrokeStyle(lineWidth: 2))
            if selection != nil {
                RuleMark(x: .value("day", shown))
                    .foregroundStyle(Color.secondaryText)
                    .lineStyle(StrokeStyle(lineWidth: 1))
                PointMark(
                    x: .value("day", shown), y: .value("close", series.points[shown].close)
                )
                .foregroundStyle(Color.prices)
            }
        }
        .chartXScale(domain: 0...max(last, 1))
        // Desde cero no se apreciaría la variación.
        .chartYScale(domain: .automatic(includesZero: false))
        .chartXAxis {
            AxisMarks(values: series.monthStarts) { value in
                AxisGridLine()
                AxisValueLabel(collisionResolution: .greedy) {
                    if let index = value.as(Int.self) {
                        Text(verbatim: series.points[index].day.month.shortName()).secondaryText()
                    }
                }
            }
        }
        .modifier(ValueAxis { $0.formatted(.number.precision(.fractionLength(0...4))) })
        .modifier(PointSelection(selection: $selection))
        .reading(reading, at: shown) { selection = $0 }
        .accessibilityIdentifier("quote.chart")
    }

    /// Cada gesto avanza una semana de bolsa.
    private var reading: ChartReading {
        ChartReading(
            label: .quoteChart, count: series.points.count, step: 5, isContinuous: true,
            series: [
                .init(
                    name: String(localized: .quoteCloseName), values: series.points.map(\.close)
                ) { series.points[$0].close.priceText() }
            ]
        ) { series.points[$0].day.formatted() }
    }
}

extension ChartReading.Series {
    fileprivate init(_ name: String, _ amounts: [Money], _ currency: CurrencyCode) {
        self.init(name: name, values: amounts.map(\.plotted)) {
            amounts[$0].formatted(currency)
        }
    }
}

extension BalanceSeries.Group {
    var totalName: LocalizedStringResource {
        switch self {
        case .assets: .homeNetWorth
        case .liabilities: .evolutionTotalLiabilities
        }
    }
}

/// Elegir un punto de la gráfica para ver sus cifras.
///
/// En el iPhone se toca, o se mantiene pulsado y se arrastra, sin impedir el
/// desplazamiento de la lista. Lo elegido se queda al levantar el dedo. En el
/// Mac basta con pasar el puntero, y al apartarlo vuelve al último valor.
private struct PointSelection<Value: Plottable & Sendable>: ViewModifier {
    @Binding var selection: Value?

    func body(content: Content) -> some View {
        #if os(iOS)
            content.chartGesture { chart in
                SpatialTapGesture()
                    .onEnded { select($0.location.x, in: chart) }
                    .simultaneously(
                        with: LongPressGesture(minimumDuration: 0.2)
                            .sequenced(before: DragGesture(minimumDistance: 0))
                            .onChanged {
                                if case .second(_, let drag?) = $0 {
                                    select(drag.location.x, in: chart)
                                }
                            })
            }
        #else
            content.chartOverlay { chart in
                GeometryReader { geometry in
                    let start = chart.plotFrame.map { geometry[$0].minX } ?? 0
                    Color.clear
                        .contentShape(.rect)
                        .onTapGesture { select($0.x - start, in: chart) }
                        .onContinuousHover { phase in
                            switch phase {
                            case .active(let point): select(point.x - start, in: chart)
                            case .ended: selection = nil
                            }
                        }
                }
            }
        #endif
    }

    private func select(_ position: CGFloat, in chart: ChartProxy) {
        if let value = chart.value(atX: position, as: Value.self) { selection = value }
    }
}

/// Eje de importes, con la divisa de la contabilidad.
private struct AmountAxis: ViewModifier {
    @Environment(AppModel.self) private var model

    func body(content: Content) -> some View {
        content.modifier(ValueAxis { $0.axisText(model.document.currency) })
    }
}

/// Eje vertical y alto común de las gráficas.
private struct ValueAxis: ViewModifier {
    let text: (Double) -> String

    @ScaledMetric private var height = 200.0

    func body(content: Content) -> some View {
        content
            .chartYAxis {
                AxisMarks { value in
                    AxisGridLine()
                    AxisValueLabel {
                        if let value = value.as(Double.self) {
                            Text(verbatim: text(value)).secondaryText()
                        }
                    }
                }
            }
            .frame(height: min(height, 320))
            // Con letra mayor, los ejes no dejan sitio a la gráfica. Las cifras
            // de debajo sí crecen.
            .dynamicTypeSize(...DynamicTypeSize.accessibility1)
    }
}

/// Leyenda y cifra de una serie. El texto no lleva el color de la línea.
private struct SeriesRow<Name: View>: View {
    let color: Color
    var isDashed = false
    let amount: Money
    @ViewBuilder let name: Name

    var body: some View {
        AdaptiveRow {
            HStack(spacing: 8) {
                Line()
                    .stroke(color, style: StrokeStyle(lineWidth: 4, dash: isDashed ? [5, 3] : []))
                    .frame(width: 18, height: 4)
                    .accessibilityHidden(true)
                name
            }
        } trailing: {
            AmountText(amount)
        }
        .accessibilityElement(children: .combine)
    }

    private struct Line: Shape {
        func path(in rect: CGRect) -> Path {
            Path { path in
                path.move(to: CGPoint(x: rect.minX, y: rect.midY))
                path.addLine(to: CGPoint(x: rect.maxX, y: rect.midY))
            }
        }
    }
}
