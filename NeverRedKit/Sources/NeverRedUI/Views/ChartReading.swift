import Accessibility
import SwiftUI

/// Lo que VoiceOver dice de una gráfica, y sus datos para la gráfica sonora.
///
/// Los textos se piden solo cuando hacen falta: una gráfica de 180 días con
/// varias cuentas tiene más de mil.
struct ChartReading {
    struct Series {
        let name: String
        let values: [Double]
        let text: (Int) -> String
    }

    let label: LocalizedStringResource
    /// Cuántos meses, años o días hay.
    let count: Int
    /// Cuántos avanza cada gesto de VoiceOver.
    var step = 1
    /// Líneas, o barras sueltas.
    let isContinuous: Bool
    let series: [Series]
    /// Nombre de cada mes, año o día.
    let point: (Int) -> String

    /// «diciembre de 2026, Ingresos 1200 €, Gastos 300 €».
    func text(at index: Int) -> String {
        ([point(index)] + series.map { "\($0.name) \($0.text(index))" })
            .joined(separator: ", ")
    }

    /// El siguiente o el anterior, sin salirse de la gráfica.
    func index(from index: Int, _ direction: AccessibilityAdjustmentDirection) -> Int {
        let target = direction == .increment ? index + step : index - step
        return min(max(target, 0), max(count - 1, 0))
    }
}

extension ChartReading: AXChartDescriptorRepresentable {
    func makeChartDescriptor() -> AXChartDescriptor {
        let values = series.flatMap(\.values)
        let low = min(values.min() ?? 0, isContinuous ? .infinity : 0)
        let high = max(values.max() ?? 0, low + 1)
        let points = (0..<count).map(point)
        return AXChartDescriptor(
            title: String(localized: label), summary: nil,
            xAxis: AXCategoricalDataAxisDescriptor(
                title: String(localized: .chartPeriodAxis), categoryOrder: points),
            yAxis: AXNumericDataAxisDescriptor(
                title: String(localized: .chartValueAxis), range: low...high,
                gridlinePositions: []
            ) { $0.formatted(.number.precision(.fractionLength(0...2))) },
            series: series.map { line in
                AXDataSeriesDescriptor(
                    name: line.name, isContinuous: isContinuous,
                    dataPoints: zip(points, line.values).enumerated().map { index, data in
                        AXDataPoint(x: data.0, y: data.1, label: line.text(index))
                    })
            })
    }
}

extension View {
    /// Una gráfica es un solo elemento: dice lo elegido, se cambia deslizando
    /// arriba o abajo y se puede escuchar.
    func reading(
        _ reading: ChartReading, at index: Int, select: @escaping (Int) -> Void
    ) -> some View {
        Group {
            #if os(macOS)
                // Sin esto, el Mac la presenta como un elemento desconocido y
                // VoiceOver no ofrece cambiar el valor con sus teclas.
                accessibilityRepresentation {
                    Slider(
                        value: Binding(get: { Double(index) }, set: { select(Int($0)) }),
                        in: 0...Double(max(reading.count - 1, 1)))
                }
            #else
                accessibilityElement(children: .ignore)
            #endif
        }
        .accessibilityLabel(Text(reading.label))
        .accessibilityValue(Text(verbatim: reading.text(at: index)))
        .accessibilityAdjustableAction { select(reading.index(from: index, $0)) }
        .accessibilityChartDescriptor(reading)
    }
}
