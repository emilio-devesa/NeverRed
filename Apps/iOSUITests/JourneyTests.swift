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

    private func launch(largeText: Bool = false) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchEnvironment["NEVERRED_TEST_STORE"] = store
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

    private func element(_ identifier: String, in app: XCUIApplication) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: identifier).firstMatch
    }

    private func type(_ text: String, into identifier: String, in app: XCUIApplication) {
        let field = app.textFields.matching(identifier: identifier).firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 5), identifier)
        field.tap()
        field.typeText(text)
    }

    private func tap(_ identifier: String, in app: XCUIApplication) {
        let button = element(identifier, in: app)
        for _ in 0..<6 where !(button.exists && button.isHittable) { app.swipeUp() }
        XCTAssertTrue(button.isHittable, identifier)
        button.tap()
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
        // Tocar, o mantener pulsado y arrastrar, cambia el día que se ve.
        let shownDay = element("evolution.day", in: app)
        let today = shownDay.label
        let evolution = element("evolution.chart", in: app)
        evolution.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.5)).tap()
        let tapped = shownDay.label
        XCTAssertNotEqual(tapped, today)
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
        app.buttons.matching(NSPredicate(format: "label CONTAINS 'Banco cuenta principal'"))
            .firstMatch.tap()
        XCTAssertTrue(app.staticTexts["2 movimientos"].waitForExistence(timeout: 5))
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
    }

    /// Auditoría de accesibilidad de Xcode en cada pantalla.
    ///
    /// No incluye el contraste ni el texto cortado: avisa de los colores y
    /// controles estándar del sistema. Se revisan a mano en la fase F6.
    func testAccessibilityAudit() throws {
        continueAfterFailure = true
        let app = launch()
        XCTAssertTrue(element("welcome.start", in: app).waitForExistence(timeout: 10))
        try app.performAccessibilityAudit(for: Self.audits)
        finishWelcome(in: app)
        try app.performAccessibilityAudit(for: Self.audits)
        tap("home.new", in: app)
        XCTAssertTrue(app.buttons["sheet.save"].waitForExistence(timeout: 5))
        try app.performAccessibilityAudit(for: Self.audits)
        app.buttons["Cancelar"].tap()
        app.tabBars.buttons["Diario"].tap()
        XCTAssertTrue(app.navigationBars["Diario"].waitForExistence(timeout: 5))
        try app.performAccessibilityAudit(for: Self.audits)
        app.tabBars.buttons["Cuentas"].tap()
        XCTAssertTrue(app.navigationBars["Cuentas"].waitForExistence(timeout: 5))
        try app.performAccessibilityAudit(for: Self.audits)
        app.staticTexts["Banco cuenta principal"].tap()
        XCTAssertTrue(element("account.actions", in: app).waitForExistence(timeout: 5))
        try app.performAccessibilityAudit(for: Self.audits)
        app.tabBars.buttons["Informes"].tap()
        XCTAssertTrue(app.navigationBars["Informes"].waitForExistence(timeout: 5))
        try app.performAccessibilityAudit(for: Self.audits)
        tap("reports.evolution", in: app)
        XCTAssertTrue(element("evolution.chart", in: app).waitForExistence(timeout: 5))
        try app.performAccessibilityAudit(for: Self.audits)
    }
}
