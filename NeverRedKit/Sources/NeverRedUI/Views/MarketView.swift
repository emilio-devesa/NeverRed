import NeverRedCore
import NeverRedMarket
import SwiftUI

/// Valores que se siguen, con su último cierre, y la clave del proveedor.
struct MarketView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        let market = model.market
        Form {
            if let content = market.content {
                if let problem = market.problem {
                    Section { IssueText(problem.message) }
                }
                if content.wasDamaged {
                    Section { Text(.marketDamaged) }
                }
                if !content.hasKey { KeyForm() }
                if content.hasKey || !content.quotes.isEmpty {
                    QuoteList(content: content)
                }
                if content.hasKey {
                    AddSection()
                    KeySection(usedToday: content.usedToday)
                }
            } else if let problem = market.problem {
                Section {
                    IssueText(problem.message)
                    Button(.actionRetry) { Task { await market.open() } }
                }
            } else {
                ProgressView { Text(.loadingTitle) }
            }
        }
        .formStyle(.grouped)
        .navigationTitle(Text(.marketTitle))
        #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            .scrollDismissesKeyboard(.immediately)
        #endif
        .task { await market.open() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active { Task { await market.open() } }
        }
    }
}

private struct QuoteList: View {
    let content: MarketContent

    @Environment(AppModel.self) private var model

    var body: some View {
        Section {
            if content.quotes.isEmpty {
                Text(.marketEmpty).secondaryText()
            }
            ForEach(content.quotes) { quote in
                NavigationLink(value: Navigator.Route.quote(quote.symbol)) {
                    QuoteRow(quote: quote)
                }
                .accessibilityIdentifier("market.quote.\(quote.symbol.value)")
                .swipeActions { RemoveButton(symbol: quote.symbol) }
                .contextMenu {
                    RefreshButton(symbol: quote.symbol)
                    Button(.marketMoveUp, systemImage: "arrow.up") { move(quote, by: -1) }
                        .disabled(!model.market.canMove(quote.symbol, by: -1))
                    Button(.marketMoveDown, systemImage: "arrow.down") { move(quote, by: 1) }
                        .disabled(!model.market.canMove(quote.symbol, by: 1))
                    Divider()
                    RemoveButton(symbol: quote.symbol)
                }
            }
            .onMove { model.market.move(from: $0, to: $1) }
        } header: {
            Text(.marketQuotes).secondaryText()
        } footer: {
            VStack(alignment: .leading, spacing: 6) {
                if model.market.isRefreshing { Text(.marketRefreshing) }
                if !content.quotes.isEmpty { Text(.marketHelp) }
            }
            .secondaryText()
        }
    }

    private func move(_ quote: MarketQuote, by step: Int) {
        Task { await model.market.move(quote.symbol, by: step) }
    }
}

private struct QuoteRow: View {
    let quote: MarketQuote

    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            AdaptiveRow {
                Text(verbatim: quote.symbol.value).font(.headline)
            } trailing: {
                Text(verbatim: quote.series.last.close.priceText()).monospacedDigit()
            }
            AdaptiveRow {
                Text(.quoteClose(date: quote.series.last.day.formatted()))
                    .secondaryText()
            } trailing: {
                TrendLabel(series: quote.series)
            }
            .font(.subheadline)
            QuoteStatus(quote: quote).font(.subheadline)
        }
        .accessibilityElement(children: .combine)
    }
}

/// Si el precio se está actualizando, no se ha podido o es antiguo.
private struct QuoteStatus: View {
    let quote: MarketQuote

    @Environment(AppModel.self) private var model

    var body: some View {
        if model.market.updating.contains(quote.symbol) {
            Label {
                Text(.quoteUpdating)
            } icon: {
                ProgressView().controlSize(.small)
            }
            .secondaryText()
        } else if let problem = model.market.failures[quote.symbol] {
            IssueText(problem.message)
        } else if model.market.isStale(quote) {
            Label(.quoteStale, systemImage: "clock.badge.exclamationmark")
                .secondaryText()
        }
    }
}

/// Variación del periodo con flecha, signo y palabra: no depende del color.
private struct TrendLabel: View {
    let series: PriceSeries

    @Environment(\.dynamicTypeSize) private var size

    var body: some View {
        // Con letra muy grande no caben en una línea y la cifra se partiría.
        let layout =
            size.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading)) : AnyLayout(HStackLayout(spacing: 4))
        layout {
            HStack(spacing: 4) {
                Image(systemName: series.trend.image).accessibilityHidden(true)
                Text(verbatim: series.change.changeText()).monospacedDigit()
            }
            Text(series.trend.name).secondaryText()
        }
    }
}

private struct RefreshButton: View {
    let symbol: MarketSymbol

    @Environment(AppModel.self) private var model

    var body: some View {
        Button(.quoteRefresh, systemImage: "arrow.clockwise") {
            Task { await model.market.refresh(symbol) }
        }
        .disabled(
            model.market.content?.hasKey != true || model.market.updating.contains(symbol)
        )
        .accessibilityIdentifier("quote.refresh")
    }
}

private struct RemoveButton: View {
    let symbol: MarketSymbol

    @Environment(AppModel.self) private var model

    var body: some View {
        Button(.quoteRemove, systemImage: "trash", role: .destructive) {
            Task {
                await model.market.remove(symbol)
                if model.market.quote(symbol) == nil { model.navigator.close(symbol) }
            }
        }
        .accessibilityIdentifier("quote.remove")
    }
}

private struct AddSection: View {
    @Environment(AppModel.self) private var model
    @State private var symbol = ""

    var body: some View {
        Section {
            NamedField(
                title: .marketSymbol, text: $symbol, identifier: "market.symbol",
                example: .marketSymbolExample
            )
            .autocorrectionDisabled()
            #if os(iOS)
                .textInputAutocapitalization(.characters)
                .keyboardType(.asciiCapable)
            #endif
            .onSubmit(add)
            Button(action: add) {
                HStack {
                    Text(.marketAdd)
                    if model.market.isAdding { ProgressView().controlSize(.small) }
                }
            }
            .disabled(!symbol.hasText || model.market.isAdding)
            .accessibilityIdentifier("market.add")
            if let problem = model.market.addProblem { IssueText(problem.message) }
        } header: {
            Text(.marketAddTitle).secondaryText()
        } footer: {
            Text(.marketAddHelp)
                .secondaryText()
        }
    }

    private func add() {
        guard symbol.hasText else { return }
        Task {
            if await model.market.add(symbol) { symbol = "" }
        }
    }
}

/// Para escribir la clave cuando no hay ninguna.
private struct KeyForm: View {
    @Environment(AppModel.self) private var model
    @State private var key = ""

    var body: some View {
        Section {
            NamedField(title: .marketKey, text: $key, identifier: "market.key", isSecure: true)
                .autocorrectionDisabled()
                #if os(iOS)
                    .textInputAutocapitalization(.never)
                #endif
                .onSubmit(save)
            Button(.marketKeySave, action: save)
                .disabled(!key.hasText)
                .accessibilityIdentifier("market.key.save")
            if let problem = model.market.keyProblem { IssueText(problem.message) }
            if let url = URL(string: "https://www.alphavantage.co/support/#api-key") {
                Link(destination: url) { Text(.marketKeyGet) }
            }
        } header: {
            Text(.marketKeyTitle).secondaryText()
        } footer: {
            VStack(alignment: .leading, spacing: 6) {
                Text(.marketKeyHelp)
                #if os(iOS)
                    Text(.marketKeyStorage)
                #else
                    Text(.marketKeyStorageMac)
                #endif
            }
            .secondaryText()
        }
    }

    private func save() {
        guard key.hasText else { return }
        Task {
            if await model.market.saveKey(key) { key = "" }
        }
    }
}

private struct KeySection: View {
    let usedToday: Int

    @Environment(AppModel.self) private var model
    @State private var isConfirming = false

    var body: some View {
        Section {
            LabeledContent {
                Text(.marketUsed(used: usedToday, limit: MarketContent.dailyLimit))
                    .secondaryText()
            } label: {
                Text(.marketUsage)
            }
            Button(.marketKeyRemove, role: .destructive) { isConfirming = true }
                .foregroundStyle(Color.danger)
                .accessibilityIdentifier("market.key.remove")
                .confirmationDialog(
                    Text(.marketKeyRemoveConfirm), isPresented: $isConfirming,
                    titleVisibility: .visible
                ) {
                    Button(.marketKeyRemove, role: .destructive) {
                        Task { await model.market.removeKey() }
                    }
                    Button(.actionCancel, role: .cancel) {}
                } message: {
                    Text(.marketKeyRemoveText)
                }
        } header: {
            Text(.marketKeyTitle).secondaryText()
        } footer: {
            Text(.marketPrivacy)
                .secondaryText()
        }
    }
}

/// Gráfica y cifras de un valor.
struct QuoteView: View {
    let symbol: MarketSymbol

    @Environment(AppModel.self) private var model

    var body: some View {
        Form {
            if let problem = model.market.problem {
                Section { IssueText(problem.message) }
            }
            if let quote = model.market.quote(symbol) {
                content(quote)
            }
        }
        .formStyle(.grouped)
        .navigationTitle(Text(verbatim: symbol.value))
        #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
        #endif
        .toolbar { RefreshButton(symbol: symbol) }
    }

    @ViewBuilder
    private func content(_ quote: MarketQuote) -> some View {
        let series = quote.series
        Section {
            PriceChart(series: series)
        } header: {
            Text(.quoteSessions(count: series.points.count)).secondaryText()
        } footer: {
            VStack(alignment: .leading, spacing: 6) {
                #if os(iOS)
                    Text(.quoteHelpTouch)
                #else
                    Text(.quoteHelpPointer)
                #endif
                Text(.marketCurrency)
            }
            .secondaryText()
        }
        Section {
            AdaptiveRow {
                Text(.quoteChange)
            } trailing: {
                TrendLabel(series: series)
            }
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("quote.change")
            row(.quoteMaximum, series.maximum)
            row(.quoteMinimum, series.minimum)
            DisclosureGroup {
                ForEach(series.points.reversed(), id: \.day) { point in
                    AdaptiveRow {
                        Text(verbatim: point.day.formatted())
                    } trailing: {
                        Text(verbatim: point.close.priceText()).monospacedDigit()
                    }
                    .accessibilityElement(children: .combine)
                }
            } label: {
                Text(.quoteTable)
            }
            .accessibilityIdentifier("quote.table")
        } header: {
            Text(.quotePeriod).secondaryText()
        }
        Section {
            QuoteStatus(quote: quote)
            AdaptiveRow {
                Text(.quoteUpdated)
            } trailing: {
                Text(verbatim: quote.updatedAt.formatted(date: .abbreviated, time: .shortened))
            }
            .accessibilityElement(children: .combine)
            if let url = quote.symbol.yahooURL {
                Link(destination: url) { Text(.quoteYahoo) }
            }
            RemoveButton(symbol: symbol)
                .labelStyle(.titleOnly)
                .foregroundStyle(Color.danger)
        }
    }

    private func row(_ title: LocalizedStringResource, _ price: Double) -> some View {
        AdaptiveRow {
            Text(title)
        } trailing: {
            Text(verbatim: price.priceText()).monospacedDigit()
        }
        .accessibilityElement(children: .combine)
    }
}

extension MarketSymbol {
    /// Página del valor en Yahoo, como en la 2.9.1.
    fileprivate var yahooURL: URL? {
        URL(string: "https://es.finance.yahoo.com/quote/")?.appending(path: value)
    }
}

extension PriceSeries.Trend {
    fileprivate var name: LocalizedStringResource {
        switch self {
        case .up: .trendUp
        case .down: .trendDown
        case .flat: .trendFlat
        }
    }

    fileprivate var image: String {
        switch self {
        case .up: "arrow.up.right"
        case .down: "arrow.down.right"
        case .flat: "arrow.right"
        }
    }
}
