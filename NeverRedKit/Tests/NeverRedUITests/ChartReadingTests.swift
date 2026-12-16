import Accessibility
import Foundation
import Testing

@testable import NeverRedUI

/// Lo que VoiceOver lee de una gráfica.
@Suite("Gráficas con VoiceOver")
struct ChartReadingTests {
    private func reading(step: Int = 1, isContinuous: Bool = false) -> ChartReading {
        ChartReading(
            label: .flowChart, count: 3, step: step, isContinuous: isContinuous,
            series: [
                .init(name: "Ingresos", values: [100, 0, 300]) { ["100 €", "0 €", "300 €"][$0] },
                .init(name: "Gastos", values: [50, 80, 20]) { ["50 €", "80 €", "20 €"][$0] },
            ]
        ) { ["octubre", "noviembre", "diciembre"][$0] }
    }

    @Test func saysTheChosenPoint() {
        #expect(reading().text(at: 1) == "noviembre, Ingresos 0 €, Gastos 80 €")
    }

    @Test func stepsStayInsideTheChart() {
        let single = reading()
        #expect(single.index(from: 1, .increment) == 2)
        #expect(single.index(from: 1, .decrement) == 0)
        #expect(single.index(from: 2, .increment) == 2)
        #expect(single.index(from: 0, .decrement) == 0)
        let weekly = reading(step: 7)
        #expect(weekly.index(from: 0, .increment) == 2)
        #expect(weekly.index(from: 2, .decrement) == 0)
    }

    @Test func theAudioChartHasEveryFigure() throws {
        let chart = reading().makeChartDescriptor()
        let axis = try #require(chart.xAxis as? AXCategoricalDataAxisDescriptor)
        #expect(axis.categoryOrder == ["octubre", "noviembre", "diciembre"])
        #expect(chart.series.map(\.name) == ["Ingresos", "Gastos"])
        #expect(chart.series.allSatisfy { !$0.isContinuous })
        #expect(
            chart.series.map { $0.dataPoints.map { $0.yValue?.__number } } == [
                [100, 0, 300], [50, 80, 20],
            ])
        #expect(chart.series[0].dataPoints[2].label == "300 €")
        #expect(chart.yAxis?.range == 0...300)
        #expect(chart.title?.hasPrefix("Gráfica de ingresos") == true)
    }

    /// Las líneas no empiezan en cero: no se apreciaría la variación.
    @Test func linesUseTheirOwnRange() {
        let chart = ChartReading(
            label: .quoteChart, count: 2, isContinuous: true,
            series: [.init(name: "Cierre", values: [180, 200]) { "\($0)" }]
        ) { "\($0)" }.makeChartDescriptor()
        #expect(chart.yAxis?.range == 180...200)
        #expect(chart.series[0].isContinuous)
    }

    @Test func emptyOrFlatChartsHaveARange() {
        let empty = ChartReading(label: .quoteChart, count: 0, isContinuous: true, series: []) {
            "\($0)"
        }
        #expect(empty.makeChartDescriptor().yAxis?.range == 0...1)
        #expect(empty.index(from: 0, .increment) == 0)
    }
}
