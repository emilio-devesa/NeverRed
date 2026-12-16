import XCTest

/// Recorrido por la app como lo haría una persona, con datos temporales.
@MainActor
final class JourneyTests: XCTestCase {
    private static let audits: XCUIAccessibilityAuditType = [
        .elementDetection, .hitRegion, .sufficientElementDescription, .trait,
    ]

    private let store = UUID().uuidString

    override func setUp() async throws {
        continueAfterFailure = false
    }

    override func tearDown() async throws {
        XCUIDevice.shared.appearance = .light
    }

    /// - Parameter lock: qué pasa con cada identificación simulada: «0» se
    ///   cancela y «1» se acepta. Al acabarse, se acepta siempre.
    /// - Parameter telemetry: con un receptor simulado, que deja el alta
    ///   pendiente la primera vez y la aprueba la segunda.
    private func launch(
        largeText: Bool = false, lock: String = "", telemetry: Bool = false
    ) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchEnvironment["NEVERRED_TEST_STORE"] = store
        app.launchEnvironment["NEVERRED_TEST_LOCK"] = lock
        if telemetry { app.launchEnvironment["NEVERRED_TEST_TELEMETRY"] = "demo" }
        app.launchArguments = ["-AppleLanguages", "(es)", "-AppleLocale", "es_ES"]
        if largeText {
            app.launchArguments += [
                "-UIPreferredContentSizeCategoryName",
                "UICTContentSizeCategoryAccessibilityXXXL",
            ]
        }
        app.launch()
        return app
    }

    /// Auditoría de accesibilidad de Xcode en la pantalla que se ve.
    ///
    /// Del contraste se descarta lo que no es de la app o no necesita leerse:
    /// botones desactivados, barras del sistema y lo que pasa por detrás de
    /// ellas. `PaletteTests` mide los colores. Faltan el texto cortado y la
    /// letra grande, que aquí dan avisos falsos en filas normales: se miran en
    /// las capturas de `testLargestText`.
    private func audit(_ app: XCUIApplication, line: UInt = #line) throws {
        let top = app.navigationBars.firstMatch
        let bottom = app.tabBars.firstMatch
        let start = top.exists ? top.frame.maxY : 0
        let keyboard = app.keyboards.firstMatch
        let end =
            keyboard.exists
            ? keyboard.frame.minY : bottom.exists ? bottom.frame.minY : app.frame.maxY - 40
        try app.performAccessibilityAudit(for: Self.audits.union(.contrast)) { issue in
            let element = issue.element.flatMap { $0.exists ? $0 : nil }
            if issue.auditType == .contrast {
                guard let element, element.isEnabled, element.frame.minY >= start,
                    element.frame.maxY <= end
                else { return true }
            }
            XCTFail(
                "\(issue.compactDescription): \(element?.debugDescription.prefix(300) ?? "—")",
                line: line)
            return true
        }
    }

    private func element(_ identifier: String, in app: XCUIApplication) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: identifier).firstMatch
    }

    private func type(_ text: String, into identifier: String, in app: XCUIApplication) {
        let field = app.textFields.matching(identifier: identifier).firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 5), identifier)
        field.tap()
        field.typeText(text)
    }

    /// Desliza hasta que se ve, hacia abajo y después hacia arriba.
    @discardableResult
    private func reveal(_ identifier: String, in app: XCUIApplication) -> XCUIElement {
        let found = element(identifier, in: app)
        // Pudo pasarse de largo: en una pantalla baja, la vuelta va despacio.
        for step in 0..<30 {
            if found.exists, found.isHittable { return found }
            if step < 6 { app.swipeUp() } else { app.swipeDown(velocity: .slow) }
        }
        XCTAssertTrue(found.isHittable, identifier)
        return found
    }

    private func tap(_ identifier: String, in app: XCUIApplication) {
        reveal(identifier, in: app).tap()
    }

    private func capture(_ name: String) {
        let attachment = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    private func finishWelcome(in app: XCUIApplication) {
        type("Ana", into: "welcome.name", in: app)
        type("2000", into: "welcome.bank", in: app)
        tap("welcome.start", in: app)
        XCTAssertTrue(app.navigationBars["Hola, Ana"].waitForExistence(timeout: 5))
    }

    /// Bienvenida, un gasto, cerrar la app y encontrarlo todo al volver.
    func testEntriesSurviveARelaunch() throws {
        var app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        capture("01 bienvenida")
        finishWelcome(in: app)
        capture("02 inicio")

        tap("home.quick-expense", in: app)
        XCTAssertFalse(app.buttons["sheet.save"].isEnabled)
        type("12,50", into: "quick.amount", in: app)
        type("Pan y leche", into: "entry.description", in: app)
        capture("03 gasto")
        app.buttons["sheet.save"].tap()

        // El espacio antes del símbolo no es uno normal: se busca solo la cifra.
        let balance = app.staticTexts.matching(
            NSPredicate(format: "label BEGINSWITH '1987,50'")
        ).firstMatch
        XCTAssertTrue(balance.waitForExistence(timeout: 5))
        app.terminate()

        app = launch()
        XCTAssertTrue(app.navigationBars["Hola, Ana"].waitForExistence(timeout: 10))
        app.tabBars.buttons["Diario"].tap()
        let entry = app.buttons.containing(
            NSPredicate(format: "label CONTAINS 'Pan y leche' AND label CONTAINS '12,50'")
        ).firstMatch
        XCTAssertTrue(entry.waitForExistence(timeout: 5))
        capture("04 diario")

        // Editar: no se puede guardar descuadrado.
        entry.tap()
        XCTAssertTrue(app.navigationBars["Editar asiento"].waitForExistence(timeout: 5))
        capture("05 editor")
        type("1", into: "entry.amount", in: app)
        XCTAssertFalse(app.buttons["sheet.save"].isEnabled)
        XCTAssertTrue(element("issue", in: app).exists)
        app.buttons["Cancelar"].tap()

        // Borrar pide confirmación.
        XCTAssertTrue(entry.waitForExistence(timeout: 5))
        entry.swipeLeft()
        app.buttons["Eliminar"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["¿Eliminar este asiento?"].waitForExistence(timeout: 5))
        XCTAssertTrue(entry.exists)
        capture("06 borrar")
        app.buttons.matching(NSPredicate(format: "label == 'Eliminar'")).allElementsBoundByIndex
            .last?.tap()
        XCTAssertTrue(entry.waitForNonExistence(timeout: 5))
    }

    /// La búsqueda filtra mientras se escribe, también por nombre de cuenta.
    func testJournalSearch() throws {
        let app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        app.tabBars.buttons["Diario"].tap()
        let entry = app.buttons.containing(
            NSPredicate(format: "label CONTAINS 'Asiento de apertura'")
        ).firstMatch
        XCTAssertTrue(entry.waitForExistence(timeout: 5))
        let field = app.searchFields.firstMatch
        if !field.exists { app.swipeDown() }
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.tap()
        field.typeText("zzz")
        XCTAssertTrue(app.staticTexts["Sin resultados"].waitForExistence(timeout: 5))
        XCTAssertFalse(entry.exists)
        field.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: 3) + "CAPITAL")
        XCTAssertTrue(entry.waitForExistence(timeout: 5))
    }

    /// Presupuesto con aviso en Inicio, movimientos de una cuenta y recurrentes.
    func testAccountsBudgetsAndRecurring() throws {
        let app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        tap("home.quick-expense", in: app)
        type("90", into: "quick.amount", in: app)
        type("Compra", into: "entry.description", in: app)
        app.buttons["sheet.save"].tap()

        // Presupuesto de 100 para una cuenta con 90 gastados.
        app.tabBars.buttons["Cuentas"].tap()
        XCTAssertTrue(app.navigationBars["Cuentas"].waitForExistence(timeout: 5))
        capture("21 cuentas")
        tap("accounts.budgets", in: app)
        tap("budget.601", in: app)
        type("100", into: "budget.limit", in: app)
        app.buttons["sheet.save"].tap()
        let warning = app.buttons.matching(
            NSPredicate(format: "label CONTAINS '90' AND label CONTAINS 'usado'")
        ).firstMatch
        XCTAssertTrue(warning.waitForExistence(timeout: 5))
        capture("22 presupuestos")
        // El aviso tiene que abrir Presupuestos aunque Cuentas no lo muestre ya.
        app.navigationBars.buttons.firstMatch.tap()
        XCTAssertTrue(app.navigationBars["Cuentas"].waitForExistence(timeout: 5))
        app.tabBars.buttons["Inicio"].tap()
        XCTAssertTrue(app.staticTexts["Presupuestos al límite"].waitForExistence(timeout: 5))
        capture("23 aviso")
        let seeBudgets = app.buttons["Ver presupuestos"]
        for _ in 0..<6 where !seeBudgets.isHittable { app.swipeUp() }
        seeBudgets.tap()
        XCTAssertTrue(app.navigationBars["Presupuestos"].waitForExistence(timeout: 5))

        // Cuenta nueva: se crea y se elimina.
        app.navigationBars.buttons.firstMatch.tap()
        tap("accounts.add", in: app)
        XCTAssertFalse(app.buttons["sheet.save"].isEnabled)
        type("Cuenta nueva", into: "account.name", in: app)
        capture("24 cuenta nueva")
        app.buttons["sheet.save"].tap()
        let created = app.staticTexts["Cuenta nueva"]
        XCTAssertTrue(created.waitForExistence(timeout: 5))
        created.tap()
        tap("account.actions", in: app)
        app.buttons["Eliminar cuenta"].tap()
        app.buttons["Eliminar"].firstMatch.tap()
        XCTAssertTrue(app.navigationBars["Cuentas"].waitForExistence(timeout: 5))
        XCTAssertTrue(created.waitForNonExistence(timeout: 5))

        // Movimientos del banco, que al tener asientos se archiva.
        app.staticTexts["Banco cuenta principal"].tap()
        XCTAssertTrue(app.staticTexts["2 movimientos"].waitForExistence(timeout: 5))
        app.buttons["Por mes"].tap()
        XCTAssertTrue(app.staticTexts["Saldo inicial"].waitForExistence(timeout: 5))
        capture("25 movimientos")
        tap("account.actions", in: app)
        app.buttons["Archivar"].tap()
        XCTAssertTrue(app.staticTexts["Cuenta archivada"].waitForExistence(timeout: 5))

        // Recurrente: el mes del asiento ya cuenta como hecho.
        app.tabBars.buttons["Diario"].tap()
        let entry = app.buttons.containing(
            NSPredicate(format: "label CONTAINS 'Compra'")
        ).firstMatch
        XCTAssertTrue(entry.waitForExistence(timeout: 5))
        entry.press(forDuration: 1)
        app.buttons["Repetir cada mes"].firstMatch.tap()
        XCTAssertTrue(app.alerts["Se repetirá cada mes"].waitForExistence(timeout: 5))
        app.alerts.buttons["Aceptar"].tap()
        tap("journal.recurring", in: app)
        XCTAssertTrue(app.staticTexts["Nada pendiente este mes"].waitForExistence(timeout: 5))
        XCTAssertFalse(element("recurring.generate", in: app).exists)
        capture("26 recurrentes")
    }

    /// Gráfica de Inicio, resultados, balance, evolución y comprobación.
    func testReports() throws {
        let app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        XCTAssertFalse(element("home.chart", in: app).exists)
        tap("home.quick-expense", in: app)
        type("90", into: "quick.amount", in: app)
        type("Compra", into: "entry.description", in: app)
        app.buttons["sheet.save"].tap()
        let chart = element("home.chart", in: app)
        for _ in 0..<6 where !(chart.exists && chart.isHittable) { app.swipeUp() }
        XCTAssertTrue(chart.isHittable)
        app.swipeUp()
        capture("31 grafica")

        app.tabBars.buttons["Informes"].tap()
        XCTAssertTrue(app.navigationBars["Informes"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["Gastas más de lo que ingresas."].exists)
        capture("32 informes")
        app.buttons["Por mes"].tap()
        let monthly = app.staticTexts.matching(
            NSPredicate(format: "label BEGINSWITH[c] 'Balance a fin de'")
        ).firstMatch
        XCTAssertTrue(monthly.waitForExistence(timeout: 5))
        capture("33 informes del mes")

        tap("reports.evolution", in: app)
        XCTAssertTrue(element("evolution.chart", in: app).waitForExistence(timeout: 5))
        capture("34 evolucion")
        // VoiceOver dice las cifras del día elegido.
        let spoken = try XCTUnwrap(element("evolution.chart", in: app).value as? String)
        XCTAssertTrue(spoken.contains("Banco cuenta principal 1910,00"), spoken)
        XCTAssertTrue(spoken.contains("Patrimonio neto 1910,00"), spoken)
        // Tocar, o mantener pulsado y arrastrar, cambia el día que se ve.
        let shownDay = element("evolution.day", in: app)
        let today = shownDay.label
        let evolution = element("evolution.chart", in: app)
        evolution.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.5)).tap()
        let tapped = shownDay.label
        XCTAssertNotEqual(tapped, today)
        XCTAssertEqual((evolution.value as? String)?.hasPrefix(tapped), true)
        evolution.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.5)).press(
            forDuration: 0.6,
            thenDragTo: evolution.coordinate(withNormalizedOffset: CGVector(dx: 0.6, dy: 0.5)))
        XCTAssertFalse([today, tapped].contains(shownDay.label))
        capture("35 otro dia")
        app.buttons["Pasivos"].tap()
        XCTAssertTrue(app.staticTexts["Sin saldos en este periodo"].waitForExistence(timeout: 5))
        app.navigationBars.buttons.firstMatch.tap()

        tap("reports.trial", in: app)
        XCTAssertTrue(
            app.staticTexts["El debe y el haber suman lo mismo."].waitForExistence(timeout: 5))
        capture("36 comprobacion")
        app.buttons["Exportar para hoja de cálculo"].tap()
        let name = element("DOCPicker.filenameTextField", in: app)
        XCTAssertTrue(name.waitForExistence(timeout: 10))
        XCTAssertTrue((name.value as? String ?? "").hasPrefix("neverred-balance-20"))
        app.navigationBars["FullDocumentManagerViewControllerNavigationBar"].buttons["Cancelar"]
            .tap()
        app.buttons.matching(NSPredicate(format: "label CONTAINS 'Banco cuenta principal'"))
            .firstMatch.tap()
        XCTAssertTrue(app.staticTexts["2 movimientos"].waitForExistence(timeout: 5))
    }

    /// Los simuladores calculan al escribir y no tocan la contabilidad.
    func testSimulators() throws {
        let app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        app.tabBars.buttons["Herramientas"].tap()
        XCTAssertTrue(app.navigationBars["Herramientas"].waitForExistence(timeout: 5))
        capture("51 herramientas")

        tap("tools.loan", in: app)
        XCTAssertTrue(app.navigationBars["Simulador de préstamos"].waitForExistence(timeout: 5))
        XCTAssertTrue(figure("569,05", in: app).exists)
        capture("52 prestamo")
        replace("loan.rate", with: "0", in: app)
        XCTAssertTrue(figure("400,00", in: app).waitForExistence(timeout: 5))
        replace("loan.years", with: "51", in: app)
        XCTAssertTrue(element("issue", in: app).waitForExistence(timeout: 5))
        XCTAssertFalse(element("simulation.chart", in: app).exists)
        capture("53 plazo no valido")
        replace("loan.amount", with: "60000", in: app)
        replace("loan.years", with: "5", in: app)
        XCTAssertTrue(figure("1000,00", in: app).waitForExistence(timeout: 5))

        // Tocar la gráfica cambia el año que se ve.
        let chart = element("simulation.chart", in: app)
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.6)).press(
            forDuration: 0.1,
            thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.35)))
        let year = element("simulation.year", in: app)
        XCTAssertEqual(year.label, "Año 5")
        chart.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        XCTAssertNotEqual(year.label, "Año 5")
        capture("54 grafica del prestamo")

        // Lo escrito se conserva al salir y volver.
        app.navigationBars.buttons.firstMatch.tap()
        tap("tools.savings", in: app)
        XCTAssertTrue(figure("47.526,56", in: app).waitForExistence(timeout: 5))
        capture("55 rendimiento")
        app.swipeUp()
        capture("56 grafica del rendimiento")
        app.swipeUp()
        capture("57 tabla")
        app.navigationBars.buttons.firstMatch.tap()
        tap("tools.loan", in: app)
        XCTAssertTrue(figure("1000,00", in: app).waitForExistence(timeout: 5))

        app.tabBars.buttons["Diario"].tap()
        XCTAssertTrue(app.staticTexts["1 asiento"].waitForExistence(timeout: 5))
    }

    /// Cifra en pantalla. El espacio antes del símbolo no es uno normal.
    private func figure(_ amount: String, in app: XCUIApplication) -> XCUIElement {
        app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", amount)).firstMatch
    }

    /// En los simuladores, entrar en un campo y escribir sustituye lo que tenía.
    private func replace(_ identifier: String, with text: String, in app: XCUIApplication) {
        let field = app.textFields.matching(identifier: identifier).firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 5), identifier)
        field.tap()
        field.typeText(text)
        XCTAssertEqual(field.value as? String, text)
    }

    private func addQuote(_ symbol: String, in app: XCUIApplication) {
        // Después de un error, el campo conserva lo escrito.
        let clear = String(repeating: XCUIKeyboardKey.delete.rawValue, count: 12)
        type(clear + symbol, into: "market.symbol", in: app)
        tap("market.add", in: app)
    }

    private func saveKey(_ key: String, in app: XCUIApplication) {
        let field = app.secureTextFields.matching(identifier: "market.key").firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.tap()
        field.typeText(key)
        tap("market.key.save", in: app)
    }

    /// Mercado con un proveedor simulado: clave, valores, detalle y quitar.
    func testMarket() throws {
        var app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        app.tabBars.buttons["Herramientas"].tap()
        tap("tools.market", in: app)
        XCTAssertTrue(app.navigationBars["Mercado"].waitForExistence(timeout: 5))
        XCTAssertFalse(element("market.symbol", in: app).exists)
        capture("61 sin clave")
        saveKey("MALA1234", in: app)
        XCTAssertTrue(element("market.symbol", in: app).waitForExistence(timeout: 5))
        capture("62 sin valores")
        addQuote("AAPL", in: app)
        let issue = element("issue", in: app)
        XCTAssertTrue(issue.waitForExistence(timeout: 5))
        XCTAssertTrue(issue.label.contains("rechazado la clave"), issue.label)

        tap("market.key.remove", in: app)
        capture("62 quitar la clave")
        app.buttons.matching(
            NSPredicate(
                format: "label == 'Quitar la clave' AND identifier != 'market.key.remove'")
        ).firstMatch.tap()
        saveKey("BUENA1234", in: app)
        addQuote("AAPL", in: app)
        let apple = element("market.quote.AAPL", in: app)
        XCTAssertTrue(apple.waitForExistence(timeout: 5))
        addQuote("BBVA.MC", in: app)
        let bank = element("market.quote.BBVA.MC", in: app)
        XCTAssertTrue(bank.waitForExistence(timeout: 5))
        XCTAssertTrue(apple.label.contains("al alza"), apple.label)
        XCTAssertTrue(bank.label.contains("a la baja"), bank.label)
        addQuote("NADA", in: app)
        XCTAssertTrue(issue.waitForExistence(timeout: 5))
        capture("63 valores")

        // Ordenar sin arrastrar.
        bank.press(forDuration: 1)
        XCTAssertTrue(app.buttons["Subir"].waitForExistence(timeout: 5))
        capture("64 menu")
        app.buttons["Subir"].tap()
        expectation(
            for: NSPredicate { _, _ in bank.frame.minY < apple.frame.minY }, evaluatedWith: nil)
        waitForExpectations(timeout: 5)

        // Detalle, con otro día elegido en la gráfica.
        apple.tap()
        let chart = element("quote.chart", in: app)
        XCTAssertTrue(chart.waitForExistence(timeout: 5))
        let point = element("quote.point", in: app)
        let last = point.label
        chart.coordinate(withNormalizedOffset: CGVector(dx: 0.4, dy: 0.5)).tap()
        XCTAssertNotEqual(point.label, last)
        capture("65 detalle")
        app.swipeUp()
        capture("66 detalle, abajo")
        app.terminate()

        // La lista y la clave siguen al volver a abrir.
        app = launch()
        app.tabBars.buttons["Herramientas"].tap()
        tap("tools.market", in: app)
        XCTAssertTrue(element("market.quote.AAPL", in: app).waitForExistence(timeout: 5))
        element("market.quote.AAPL", in: app).tap()
        XCTAssertTrue(element("quote.chart", in: app).waitForExistence(timeout: 5))
        tap("quote.remove", in: app)
        XCTAssertTrue(element("market.quote.BBVA.MC", in: app).waitForExistence(timeout: 5))
        XCTAssertFalse(element("market.quote.AAPL", in: app).exists)
        XCTAssertTrue(element("market.symbol", in: app).exists)
    }

    private func enableLock(in app: XCUIApplication) {
        app.buttons["Ajustes"].tap()
        let toggle = app.switches.matching(identifier: "settings.lock").firstMatch
        for _ in 0..<8 where !(toggle.exists && toggle.isHittable) { app.swipeUp() }
        toggle.switches.firstMatch.tap()
        expectation(for: NSPredicate(format: "value == '1'"), evaluatedWith: toggle)
        waitForExpectations(timeout: 5)
        capture("71 ajuste")
        app.buttons["Cancelar"].tap()
    }

    /// Bloqueo: al volver tarde y al abrir, sin perder lo que se escribía.
    func testLock() throws {
        var app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        enableLock(in: app)
        app.terminate()

        // Al abrir: la identificación se cancela y no se ve nada.
        app = launch(lock: "00")
        let unlock = element("lock.unlock", in: app)
        XCTAssertTrue(unlock.waitForExistence(timeout: 10))
        capture("72 bloqueada")
        unlock.tap()
        XCTAssertTrue(unlock.waitForExistence(timeout: 5))
        XCTAssertFalse(app.tabBars.firstMatch.exists)
        XCTAssertFalse(app.navigationBars.firstMatch.exists)
        unlock.tap()
        XCTAssertTrue(app.navigationBars["Hola, Ana"].waitForExistence(timeout: 5))
        app.terminate()

        // Con una hoja a medias. En las pruebas, el margen es de 3 segundos.
        app = launch(lock: "10")
        XCTAssertTrue(app.navigationBars["Hola, Ana"].waitForExistence(timeout: 10))
        tap("home.quick-expense", in: app)
        type("12,50", into: "quick.amount", in: app)
        let amount = app.textFields.matching(identifier: "quick.amount").firstMatch
        XCUIDevice.shared.press(.home)
        app.activate()
        XCTAssertTrue(amount.waitForExistence(timeout: 5))
        XCTAssertFalse(unlock.exists)

        XCUIDevice.shared.press(.home)
        Thread.sleep(forTimeInterval: 5)
        app.activate()
        XCTAssertTrue(unlock.waitForExistence(timeout: 5))
        capture("73 bloqueada sobre una hoja")
        XCTAssertFalse(amount.exists)
        XCTAssertFalse(app.keyboards.firstMatch.exists)
        unlock.tap()
        XCTAssertTrue(amount.waitForExistence(timeout: 5))
        XCTAssertEqual(amount.value as? String, "12,50")
        capture("74 la hoja sigue igual")
    }

    /// La pantalla de bloqueo con la letra más grande y con la revisión de
    /// accesibilidad de Apple.
    func testLockAccessibility() throws {
        var app = launch(largeText: true)
        tap("welcome.skip", in: app)
        XCTAssertTrue(app.navigationBars["Hola"].waitForExistence(timeout: 5))
        enableLock(in: app)
        app.terminate()
        app = launch(largeText: true, lock: "00")
        let unlock = element("lock.unlock", in: app)
        XCTAssertTrue(unlock.waitForExistence(timeout: 10))
        XCTAssertTrue(unlock.isHittable)
        capture("76 bloqueada con letra grande")
        app.terminate()
        app = launch(lock: "00")
        XCTAssertTrue(unlock.waitForExistence(timeout: 10))
        try audit(app)
    }

    /// En el selector de apps no se ven los datos, aunque no esté bloqueada.
    func testAppSwitcher() throws {
        let app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        enableLock(in: app)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let bottom = springboard.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.999))
        bottom.press(
            forDuration: 0.1,
            thenDragTo: springboard.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.6)),
            withVelocity: .slow, thenHoldForDuration: 1.5)
        Thread.sleep(forTimeInterval: 1)
        capture("75 selector de apps")
        XCTAssertFalse(app.navigationBars.firstMatch.exists)
        XCTAssertFalse(app.tabBars.firstMatch.exists)
    }

    /// Pregunta una vez, al abrir la app por segunda vez, y Ajustes dice la verdad.
    func testTelemetry() throws {
        var app = launch(telemetry: true)
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        let question = app.alerts["¿Quieres enviar datos de uso?"]
        XCTAssertFalse(question.waitForExistence(timeout: 2))
        app.terminate()

        app = launch(telemetry: true)
        XCTAssertTrue(question.waitForExistence(timeout: 10))
        capture("80 pregunta")
        question.buttons["Sí, enviar"].tap()
        XCTAssertTrue(question.waitForNonExistence(timeout: 5))
        app.buttons["Ajustes"].tap()
        let state = element("telemetry.state", in: app)
        for _ in 0..<8 where !(state.exists && state.isHittable) { app.swipeUp() }
        XCTAssertEqual(state.label, "Pendiente de aprobación")
        capture("81 pendiente")
        // Al volver a la pantalla hay algo que contar.
        app.buttons["Cancelar"].tap()
        app.tabBars.buttons["Diario"].tap()
        app.tabBars.buttons["Inicio"].tap()
        app.buttons["Ajustes"].tap()
        tap("telemetry.send", in: app)
        expectation(
            for: NSPredicate(format: "label BEGINSWITH 'Último envío'"), evaluatedWith: state)
        waitForExpectations(timeout: 5)
        capture("82 enviada")
        try audit(app)

        let toggle = app.switches.matching(identifier: "settings.telemetry").firstMatch
        toggle.switches.firstMatch.tap()
        XCTAssertTrue(state.waitForNonExistence(timeout: 5))
        app.terminate()

        // Ya está respondida.
        app = launch(telemetry: true)
        XCTAssertTrue(app.navigationBars["Hola, Ana"].waitForExistence(timeout: 10))
        XCTAssertFalse(question.waitForExistence(timeout: 2))
    }

    /// Con la letra más grande y el bloqueo, la pregunta espera y se puede leer.
    func testTelemetryQuestionWithLargeTextAndLock() throws {
        var app = launch(largeText: true)
        tap("welcome.skip", in: app)
        XCTAssertTrue(app.navigationBars["Hola"].waitForExistence(timeout: 5))
        enableLock(in: app)
        app.terminate()

        app = launch(largeText: true, lock: "0", telemetry: true)
        let unlock = element("lock.unlock", in: app)
        XCTAssertTrue(unlock.waitForExistence(timeout: 10))
        let question = app.alerts["¿Quieres enviar datos de uso?"]
        XCTAssertFalse(question.waitForExistence(timeout: 2))
        unlock.tap()
        XCTAssertTrue(question.waitForExistence(timeout: 10))
        capture("83 pregunta con letra grande")
        let no = question.buttons["Ahora no"]
        for _ in 0..<6 where !no.isHittable { question.swipeUp() }
        no.tap()
        XCTAssertTrue(question.waitForNonExistence(timeout: 5))
        app.buttons["Ajustes"].tap()
        let toggle = app.switches.matching(identifier: "settings.telemetry").firstMatch
        for _ in 0..<12 where !(toggle.exists && toggle.isHittable) { app.swipeUp() }
        XCTAssertEqual(toggle.value as? String, "0")
        capture("84 ajuste con letra grande")
    }

    /// Exportar a Archivos, cambiar algo, importar, volver a la copia y borrar.
    func testBackupImportRestoreAndErase() throws {
        let app = launch()
        XCTAssertTrue(element("welcome.import", in: app).waitForExistence(timeout: 10))
        finishWelcome(in: app)
        tap("home.quick-expense", in: app)
        type("90", into: "quick.amount", in: app)
        type("Compra", into: "entry.description", in: app)
        app.buttons["sheet.save"].tap()
        XCTAssertTrue(
            app.staticTexts["Aún no has exportado tus datos."].waitForExistence(timeout: 5))
        capture("41 recordatorio")

        // Cancelar el panel no cuenta como exportar, y se puede volver a abrir.
        app.buttons["Ajustes"].tap()
        XCTAssertTrue(element("data.export", in: app).waitForExistence(timeout: 5))
        capture("42 ajustes")
        tap("data.export", in: app)
        let panel = app.navigationBars["FullDocumentManagerViewControllerNavigationBar"]
        XCTAssertTrue(panel.buttons["DOCPicker.actionButton"].waitForExistence(timeout: 10))
        panel.buttons["Cancelar"].tap()
        XCTAssertTrue(panel.waitForNonExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["Aún no has exportado tus datos."].exists)
        tap("data.export", in: app)
        let fileName = "prueba-\(store.prefix(8))"
        let field = element("DOCPicker.filenameTextField", in: app)
        XCTAssertTrue(field.waitForExistence(timeout: 10))
        XCTAssertTrue((field.value as? String ?? "").hasPrefix("neverred-20"))
        capture("43 exportar")
        field.tap()
        field.typeText(
            String(repeating: XCUIKeyboardKey.delete.rawValue, count: 30) + fileName)
        panel.buttons["DOCPicker.actionButton"].tap()
        let exported = app.staticTexts.matching(
            NSPredicate(format: "label BEGINSWITH 'Última exportación'")
        ).firstMatch
        XCTAssertTrue(exported.waitForExistence(timeout: 10))

        // Otro gasto, que no está en el archivo.
        app.buttons["Cancelar"].tap()
        XCTAssertFalse(element("home.export", in: app).exists)
        tap("home.quick-expense", in: app)
        type("500", into: "quick.amount", in: app)
        type("Posterior", into: "entry.description", in: app)
        app.buttons["sheet.save"].tap()
        let later = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH '1410,00'"))
            .firstMatch
        let before = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH '1910,00'"))
            .firstMatch
        XCTAssertTrue(later.waitForExistence(timeout: 5))

        app.buttons["Ajustes"].tap()
        tap("data.import", in: app)
        open(fileName, in: app)
        XCTAssertTrue(element("import.confirm", in: app).waitForExistence(timeout: 10))
        capture("44 importar")
        element("import.confirm", in: app).tap()
        XCTAssertTrue(element("import.done", in: app).waitForExistence(timeout: 5))
        capture("45 importado")
        element("import.done", in: app).tap()

        // La copia previa tiene el segundo gasto.
        tap("data.history", in: app)
        let snapshot = app.descendants(matching: .any).matching(
            NSPredicate(format: "label CONTAINS 'Antes de importar'")
        ).firstMatch
        XCTAssertTrue(snapshot.waitForExistence(timeout: 5))
        snapshot.tap()
        XCTAssertTrue(element("history.restore", in: app).waitForExistence(timeout: 5))
        capture("46 historial")
        tap("history.restore", in: app)
        let restore = app.buttons.matching(NSPredicate(format: "label == 'Restaurar esta copia'"))
        XCTAssertTrue(
            app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH '¿Volver a la copia'"))
                .firstMatch.waitForExistence(timeout: 5))
        capture("47 confirmar")
        restore.allElementsBoundByIndex.last?.tap()
        XCTAssertTrue(app.alerts["Copia restaurada"].waitForExistence(timeout: 5))
        app.alerts.buttons["Aceptar"].tap()
        app.navigationBars.buttons.firstMatch.tap()
        app.buttons["Cancelar"].tap()
        XCTAssertTrue(later.waitForExistence(timeout: 5))

        // Borrar pide dos confirmaciones y vuelve a la bienvenida.
        app.buttons["Ajustes"].tap()
        tap("data.erase", in: app)
        XCTAssertTrue(app.buttons["Exportar antes"].waitForExistence(timeout: 5))
        capture("48 borrar")
        app.buttons["Continuar"].tap()
        let final = app.alerts["Esto no se puede deshacer"]
        XCTAssertTrue(final.waitForExistence(timeout: 5))
        capture("49 borrar del todo")
        final.buttons["Borrar todo"].tap()
        XCTAssertTrue(element("welcome.import", in: app).waitForExistence(timeout: 5))

        // Y se recupera con el archivo.
        tap("welcome.import", in: app)
        open(fileName, in: app)
        XCTAssertTrue(element("import.confirm", in: app).waitForExistence(timeout: 10))
        element("import.confirm", in: app).tap()
        XCTAssertTrue(app.navigationBars["Hola, Ana"].waitForExistence(timeout: 5))
        XCTAssertTrue(before.waitForExistence(timeout: 5))
    }

    /// Elige un archivo en el panel del sistema.
    private func open(_ fileName: String, in app: XCUIApplication) {
        let file = app.cells.matching(NSPredicate(format: "label CONTAINS %@", fileName)).firstMatch
        XCTAssertTrue(file.waitForExistence(timeout: 10), fileName)
        // Quedan archivos de otras pasadas y la barra del panel puede taparlo.
        for _ in 0..<8 where file.frame.maxY > app.frame.maxY - 120 { app.swipeUp() }
        file.tap()
    }

    /// Las mismas pantallas en oscuro y con la letra más grande.
    func testDarkModeAndLargestText() throws {
        XCUIDevice.shared.appearance = .dark
        let app = launch(largeText: true)
        // Con esta letra, los campos quedan por debajo de la pantalla.
        XCTAssertTrue(
            app.staticTexts["Te damos la bienvenida a NeverRed"].waitForExistence(timeout: 10))
        capture("11 bienvenida")
        tap("welcome.skip", in: app)
        XCTAssertTrue(app.navigationBars["Hola"].waitForExistence(timeout: 5))
        capture("12 inicio")
        tap("home.quick-expense", in: app)
        XCTAssertTrue(app.buttons["sheet.save"].waitForExistence(timeout: 5))
        capture("13 gasto")
        app.buttons["Cancelar"].tap()
        app.tabBars.buttons["Diario"].tap()
        XCTAssertTrue(app.navigationBars["Diario"].waitForExistence(timeout: 5))
        capture("14 diario")
        app.tabBars.buttons["Cuentas"].tap()
        XCTAssertTrue(app.navigationBars["Cuentas"].waitForExistence(timeout: 5))
        capture("15 cuentas")
        tap("accounts.budgets", in: app)
        XCTAssertTrue(app.navigationBars["Presupuestos"].waitForExistence(timeout: 5))
        capture("16 presupuestos")
        app.tabBars.buttons["Informes"].tap()
        XCTAssertTrue(app.navigationBars["Informes"].waitForExistence(timeout: 5))
        capture("17 informes")
        app.tabBars.buttons["Inicio"].tap()
        tap("home.quick-expense", in: app)
        type("90", into: "quick.amount", in: app)
        type("Compra", into: "entry.description", in: app)
        app.buttons["sheet.save"].tap()
        app.tabBars.buttons["Informes"].tap()
        XCTAssertTrue(app.navigationBars["Informes"].waitForExistence(timeout: 5))
        tap("reports.evolution", in: app)
        XCTAssertTrue(app.navigationBars["Evolución"].waitForExistence(timeout: 5))
        capture("18 evolucion")
        app.tabBars.buttons["Herramientas"].tap()
        tap("tools.savings", in: app)
        XCTAssertTrue(element("savings.initial", in: app).waitForExistence(timeout: 5))
        capture("20 simulador")
        let simulation = element("simulation.chart", in: app)
        for _ in 0..<8 where !(simulation.exists && simulation.isHittable) { app.swipeUp() }
        XCTAssertTrue(simulation.isHittable)
        capture("20 grafica del simulador")
        for _ in 0..<8 where !app.navigationBars.buttons.firstMatch.isHittable { app.swipeDown() }
        app.navigationBars.buttons.firstMatch.tap()
        tap("tools.market", in: app)
        saveKey("BUENA1234", in: app)
        reveal("market.symbol", in: app)
        addQuote("AAPL", in: app)
        // La lista está arriba, quizá fuera de la pantalla.
        let quote = reveal("market.quote.AAPL", in: app)
        capture("21 mercado")
        quote.tap()
        XCTAssertTrue(element("quote.chart", in: app).waitForExistence(timeout: 5))
        capture("21 valor")
        app.tabBars.buttons["Inicio"].tap()
        for _ in 0..<8 where !app.buttons["Ajustes"].isHittable { app.swipeDown() }
        app.buttons["Ajustes"].tap()
        tap("data.history", in: app)
        XCTAssertTrue(app.navigationBars["Historial de copias"].waitForExistence(timeout: 5))
        capture("19 historial")
    }

    /// Las demás pantallas con la letra más grande: se puede llegar a todo.
    func testLargestText() throws {
        let app = launch(largeText: true)
        tap("welcome.skip", in: app)
        XCTAssertTrue(app.navigationBars["Hola"].waitForExistence(timeout: 5))
        tap("home.quick-expense", in: app)
        type("90", into: "quick.amount", in: app)
        type("Compra", into: "entry.description", in: app)
        app.buttons["sheet.save"].tap()
        tap("home.new", in: app)
        XCTAssertTrue(app.buttons["sheet.save"].waitForExistence(timeout: 5))
        capture("90 asiento completo")
        app.swipeUp()
        capture("91 lineas")
        app.buttons["Cancelar"].tap()
        for _ in 0..<8 where !app.buttons["Ajustes"].isHittable { app.swipeDown() }
        app.buttons["Ajustes"].tap()
        capture("92 ajustes")
        app.swipeUp()
        capture("93 ajustes abajo")
        app.buttons["Cancelar"].tap()

        app.tabBars.buttons["Diario"].tap()
        tap("journal.recurring", in: app)
        XCTAssertTrue(app.navigationBars["Asientos recurrentes"].waitForExistence(timeout: 5))
        capture("94 recurrentes")
        app.navigationBars.buttons.firstMatch.tap()
        app.swipeUp()
        capture("95 diario")

        app.tabBars.buttons["Cuentas"].tap()
        tap("accounts.add", in: app)
        XCTAssertTrue(app.buttons["sheet.save"].waitForExistence(timeout: 5))
        capture("96 cuenta nueva")
        app.buttons["Cancelar"].tap()
        tap("accounts.budgets", in: app)
        tap("budget.601", in: app)
        XCTAssertTrue(app.buttons["sheet.save"].waitForExistence(timeout: 5))
        capture("97 presupuesto")
        type("100", into: "budget.limit", in: app)
        app.buttons["sheet.save"].tap()
        XCTAssertTrue(element("budget.601", in: app).waitForExistence(timeout: 5))
        capture("98 presupuestos")
        app.navigationBars.buttons.firstMatch.tap()
        let cash = app.staticTexts["Caja · Efectivo"]
        for _ in 0..<8 where !(cash.exists && cash.isHittable) { app.swipeUp() }
        cash.tap()
        XCTAssertTrue(element("account.actions", in: app).waitForExistence(timeout: 5))
        capture("99 cuenta")

        app.tabBars.buttons["Informes"].tap()
        tap("reports.trial", in: app)
        XCTAssertTrue(
            app.navigationBars["Balance de comprobación"].waitForExistence(timeout: 5))
        capture("100 comprobacion")
        app.tabBars.buttons["Herramientas"].tap()
        tap("tools.loan", in: app)
        XCTAssertTrue(element("loan.amount", in: app).waitForExistence(timeout: 5))
        capture("101 prestamo")
    }

    /// Auditoría de accesibilidad de Xcode en cada pantalla.
    func testAccessibilityAudit() throws {
        continueAfterFailure = true
        let app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        try audit(app)
        finishWelcome(in: app)
        try audit(app)
        app.buttons["Ajustes"].tap()
        XCTAssertTrue(element("data.export", in: app).waitForExistence(timeout: 5))
        try audit(app)
        tap("data.history", in: app)
        XCTAssertTrue(app.navigationBars["Historial de copias"].waitForExistence(timeout: 5))
        try audit(app)
        app.navigationBars.buttons.firstMatch.tap()
        app.buttons["Cancelar"].tap()
        tap("home.new", in: app)
        XCTAssertTrue(app.buttons["sheet.save"].waitForExistence(timeout: 5))
        try audit(app)
        app.buttons["Cancelar"].tap()
        app.tabBars.buttons["Diario"].tap()
        XCTAssertTrue(app.navigationBars["Diario"].waitForExistence(timeout: 5))
        try audit(app)
        tap("journal.recurring", in: app)
        XCTAssertTrue(app.navigationBars["Asientos recurrentes"].waitForExistence(timeout: 5))
        try audit(app)
        app.tabBars.buttons["Cuentas"].tap()
        XCTAssertTrue(app.navigationBars["Cuentas"].waitForExistence(timeout: 5))
        try audit(app)
        tap("accounts.budgets", in: app)
        XCTAssertTrue(app.navigationBars["Presupuestos"].waitForExistence(timeout: 5))
        try audit(app)
        app.navigationBars.buttons.firstMatch.tap()
        app.staticTexts["Banco cuenta principal"].tap()
        XCTAssertTrue(element("account.actions", in: app).waitForExistence(timeout: 5))
        try audit(app)
        app.tabBars.buttons["Informes"].tap()
        XCTAssertTrue(app.navigationBars["Informes"].waitForExistence(timeout: 5))
        try audit(app)
        tap("reports.evolution", in: app)
        XCTAssertTrue(element("evolution.chart", in: app).waitForExistence(timeout: 5))
        try audit(app)
        app.navigationBars.buttons.firstMatch.tap()
        tap("reports.trial", in: app)
        XCTAssertTrue(
            app.navigationBars["Balance de comprobación"].waitForExistence(timeout: 5))
        try audit(app)
        app.tabBars.buttons["Herramientas"].tap()
        XCTAssertTrue(app.navigationBars["Herramientas"].waitForExistence(timeout: 5))
        try audit(app)
        tap("tools.loan", in: app)
        XCTAssertTrue(app.navigationBars["Simulador de préstamos"].waitForExistence(timeout: 5))
        try audit(app)
        app.navigationBars.buttons.firstMatch.tap()
        tap("tools.savings", in: app)
        XCTAssertTrue(app.navigationBars["Simulador de rendimientos"].waitForExistence(timeout: 5))
        try audit(app)
        app.navigationBars.buttons.firstMatch.tap()
        tap("tools.market", in: app)
        XCTAssertTrue(app.navigationBars["Mercado"].waitForExistence(timeout: 5))
        try audit(app)
        saveKey("BUENA1234", in: app)
        addQuote("AAPL", in: app)
        XCTAssertTrue(element("market.quote.AAPL", in: app).waitForExistence(timeout: 5))
        try audit(app)
        element("market.quote.AAPL", in: app).tap()
        XCTAssertTrue(element("quote.chart", in: app).waitForExistence(timeout: 5))
        try audit(app)
    }
}
