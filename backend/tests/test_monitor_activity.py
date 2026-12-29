#!/usr/bin/env python3
"""Uso por día del mes y por hora (UTC) en el panel del monitor.

BD en memoria o temporal y monitor local: nada sale del equipo.
"""
import datetime
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

_sink_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_sink_db.close()
os.environ["NEVERRED_SINK_DB"] = _sink_db.name

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import telemetry_sink as sink  # noqa: E402


def memdb(rows):
    """sink_batches en memoria con filas (install_id, day, hour, event, count)."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE sink_batches (install_id TEXT, day TEXT, hour TEXT,"
                " event TEXT, count INTEGER)")
    con.executemany("INSERT INTO sink_batches VALUES (?,?,?,?,?)", rows)
    return con


class NivelesTest(unittest.TestCase):
    def test_sin_actividad_es_gris_y_none_se_conserva(self):
        self.assertEqual(sink.heat_levels([0, 0, None]), [0, 0, None])

    def test_un_solo_dia_activo_lleva_el_verde_mas_intenso(self):
        self.assertEqual(sink.heat_levels([0, 3, 0]), [0, 4, 0])

    def test_cuartiles_de_los_valores_no_nulos(self):
        levels = sink.heat_levels([0, 1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(levels, [0, 1, 1, 2, 2, 3, 3, 4, 4])

    def test_empates_en_el_maximo(self):
        self.assertEqual(sink.heat_levels([5, 5, 5]), [4, 4, 4])

    def test_decimales(self):
        self.assertEqual(sink.heat_levels([0.5, 1.5, 0]), [1, 4, 0])


class DiasDelMesTest(unittest.TestCase):
    def test_los_dias_29_a_31_se_promedian_por_los_meses_en_que_existen(self):
        # De enero a marzo de 2026 (no bisiesto): el 28 existe 3 veces y el
        # 29, el 30 y el 31, solo 2.
        con = memdb([("a" * 16, "2026-01-01", "10", "app_opened", 1),
                     ("a" * 16, "2026-01-31", "10", "app_opened", 1),
                     ("a" * 16, "2026-02-28", "10", "app_opened", 1),
                     ("a" * 16, "2026-03-31", "10", "app_opened", 1)])
        days = sink.month_day_activity(con)
        months = {c["day"]: c["months"] for c in days}
        self.assertEqual((months[1], months[28], months[29], months[30], months[31]),
                         (3, 3, 2, 2, 2))
        self.assertEqual(days[30]["installs"], 2)  # día 31: 2 de 2 meses
        # El 31 queda por encima del 28, que existió más veces.
        self.assertEqual(days[30]["installs"] / days[30]["months"], 1)
        self.assertAlmostEqual(days[27]["installs"] / days[27]["months"], 1 / 3)

    def test_bisiesto(self):
        con = memdb([("a" * 16, "2024-02-01", "00", "app_opened", 1),
                     ("a" * 16, "2024-02-29", "00", "app_opened", 1)])
        days = sink.month_day_activity(con)
        self.assertEqual([c["months"] for c in days[27:]], [1, 1, 0, 0])

    def test_periodo_parcial(self):
        # Del 15 al 20 de un mes: el resto de días no existió en el periodo.
        con = memdb([("a" * 16, "2026-12-15", "09", "app_opened", 1),
                     ("a" * 16, "2026-12-20", "09", "app_opened", 1)])
        days = sink.month_day_activity(con)
        self.assertEqual([c["day"] for c in days if c["months"]],
                         [15, 16, 17, 18, 19, 20])

    def test_instalaciones_y_eventos_miden_cosas_distintas(self):
        # Una instalación muy activa el día 5; tres poco activas el 30.
        con = memdb([("a" * 16, "2026-11-05", "10", "vista_diario", 100)]
                    + [(c * 16, "2026-11-30", "21", "app_opened", 1) for c in "bcd"])
        days = sink.month_day_activity(con)
        self.assertEqual((days[4]["installs"], days[4]["events"]), (1, 100))
        self.assertEqual((days[29]["installs"], days[29]["events"]), (3, 3))

    def test_una_instalacion_cuenta_una_vez_por_dia(self):
        con = memdb([("a" * 16, "2026-11-05", h, e, 2)
                     for h in ("08", "09") for e in ("app_opened", "vista_diario")])
        days = sink.month_day_activity(con)
        self.assertEqual((days[4]["installs"], days[4]["events"]), (1, 8))

    def test_sin_datos(self):
        days = sink.month_day_activity(memdb([]))
        self.assertEqual(len(days), 31)
        self.assertFalse(any(c["months"] or c["installs"] for c in days))


class HorasTest(unittest.TestCase):
    def test_instalaciones_por_dia_y_hora(self):
        con = memdb([("a" * 16, "2026-11-05", "21", "app_opened", 1),
                     ("a" * 16, "2026-11-05", "21", "vista_diario", 4),
                     ("a" * 16, "2026-11-06", "21", "app_opened", 1),
                     ("b" * 16, "2026-11-06", "21", "app_opened", 1),
                     ("b" * 16, "2026-11-06", "00", "app_opened", 1)])
        hours = sink.hour_activity(con)
        self.assertEqual(len(hours), 24)
        # a el 5 y el 6, b el 6: tres instalaciones-día activas a las 21 h.
        self.assertEqual((hours[21]["installs"], hours[21]["events"]), (3, 7))
        self.assertEqual((hours[0]["installs"], hours[0]["events"]), (1, 1))
        self.assertEqual(hours[12]["installs"], 0)


class FichaTest(unittest.TestCase):
    def body(self, rows):
        con = memdb(rows)
        return sink.activity_section_body(sink.month_day_activity(con),
                                          sink.hour_activity(con),
                                          sink.weekday_activity(con))

    def test_cuatro_graficos_con_sus_cuadros(self):
        html = self.body([("a" * 16, "2026-10-01", "10", "app_opened", 1),
                          ("b" * 16, "2026-11-30", "21", "app_opened", 3)])
        self.assertEqual(html.count("<svg class=heatmap"), 6)
        self.assertEqual(html.count("<rect"), 31 * 2 + 7 * 2 + 24 * 2)
        for title in ("Día del mes · instalaciones activas", "Día del mes · eventos",
                      "Día de la semana · instalaciones activas", "Día de la semana · eventos",
                      "Hora del día (UTC) · instalaciones activas",
                      "Hora del día (UTC) · eventos"):
            self.assertIn(title, html)
        self.assertIn("Menos", html)
        self.assertIn("Más", html)
        self.assertIn("Ver los valores", html)

    def test_cuadriculas_compactas_agrupadas_por_medida(self):
        html = self.body([("a" * 16, "2026-10-01", "10", "app_opened", 1)])
        groups = html.split("<section class=heatgroup>")[1:]
        self.assertEqual([g[:g.index("</h3>")] for g in groups],
                         ["<h3>Instalaciones activas", "<h3>Eventos"])
        for group in groups:
            svgs = re.findall(r"<svg.*?</svg>", group)
            self.assertEqual(len(svgs), 3)  # el mes, la semana y las horas
            month, week, hours = svgs
            # Semana: una fila de lunes a domingo.
            self.assertEqual(week.count("<rect"), 7)
            self.assertEqual(re.findall(r">([^<]+)</text>", week), ["lun"])
            # Mes: dos filas, del 1 al 15 y del 16 al 31.
            pos = [(int(float(x)), int(float(y))) for x, y in
                   re.findall(r"<rect x=([\d.]+) y=([\d.]+)", month)]
            xs, ys = [p[0] for p in pos], [p[1] for p in pos]
            self.assertEqual(len(xs), 31)
            self.assertEqual(len(set(xs)), 16)
            self.assertEqual(len(set(ys)), 2)
            self.assertEqual(len(set(ys[:15])), 1)  # del 1 al 15, en la primera
            self.assertEqual(xs[15:30], xs[:15])  # del 16 al 30, bajo el 1–15
            self.assertGreater(xs[30], max(xs[:15]))  # el 31, solo al final
            self.assertEqual(re.findall(r">(\d+)</text>", month), ["1", "16"])
            # Horas: 12 columnas × 2 filas.
            pos = [(int(float(x)), int(float(y))) for x, y in
                   re.findall(r"<rect x=([\d.]+) y=([\d.]+)", hours)]
            xs, ys = [p[0] for p in pos], [p[1] for p in pos]
            self.assertEqual((len(xs), len(set(xs)), len(set(ys))), (24, 12, 2))
            self.assertEqual(re.findall(r">([^<]+)</text>", hours), ["0 h", "12 h"])

    def test_el_uso_de_fin_de_mes_se_concentra_al_final(self):
        rows = [(c * 16, "2026-%02d-%02d" % (m, d), "21", "app_opened", 1)
                for m, d in ((9, 30), (10, 31), (11, 30)) for c in "abc"]
        rows.append(("d" * 16, "2026-10-01", "09", "app_opened", 1))
        html = self.body(rows)
        day_svg = html[html.index("<svg"):html.index("</svg>")]
        levels = [int(x) for x in re.findall(r"data-level=(\d)", day_svg)]
        # El 31 solo existió en octubre (media 3); el 30, tres veces con
        # actividad en dos (media 2); el 1, dos veces con una (media 0,5).
        self.assertEqual(levels[30], 4)
        self.assertEqual((levels[0], levels[29]), (1, 2))  # cuartiles de 0,5 · 2 · 3
        self.assertEqual(max(levels[:29]), levels[0])
        self.assertLess(levels[0], levels[29])
        self.assertIn("Más uso: día 31, con 3 de media", html)
        self.assertIn("Más uso: de 21:00 a 21:59 UTC", html)

    def test_dia_que_no_existio_se_distingue_de_cero(self):
        html = self.body([("a" * 16, "2026-02-01", "10", "app_opened", 1),
                          ("a" * 16, "2026-02-28", "10", "app_opened", 1)])
        self.assertEqual(html.count("class=vacio"), 3 * 2)  # 29, 30 y 31
        self.assertIn("no hubo ningún día 31 en el periodo", html)
        self.assertIn("ese día no existió en el periodo", html)

    def test_titulos_con_el_valor_exacto(self):
        html = self.body([("a" * 16, "2026-10-31", "10", "app_opened", 1),
                          ("b" * 16, "2026-10-31", "10", "app_opened", 2)])
        self.assertIn("<title>Día 31: 2 instalaciones activas de media (2 en 1 mes)</title>",
                      html)
        self.assertIn("<title>10:00–10:59 UTC: 3 eventos</title>", html)

    def test_media_con_decimales_en_espanol(self):
        html = self.body([("a" * 16, "2026-10-01", "10", "app_opened", 1),
                          ("a" * 16, "2026-11-01", "10", "app_opened", 2),
                          ("a" * 16, "2026-11-02", "10", "app_opened", 0)])
        self.assertIn("Día 1: 1,5 eventos de media (3 en 2 meses)", html)

    def test_sin_datos(self):
        self.assertIn("Sin datos todavía.", self.body([]))


class TartaTest(unittest.TestCase):
    def test_hasta_ocho_categorias_una_porcion_cada_una(self):
        pairs = [("e%d" % i, 10 - i) for i in range(8)]
        self.assertEqual([c for _, _, c in sink.pie_slices(pairs)],
                         ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8"])

    def test_con_mas_de_ocho_el_resto_va_a_otros(self):
        pairs = [("e%d" % i, 20 - i) for i in range(15)]
        slices = sink.pie_slices(pairs)
        self.assertEqual(len(slices), 8)
        self.assertEqual(slices[-1], ("Otros (8)", sum(20 - i for i in range(7, 15)), "so"))
        # Ningún color se repite: cada porción es una categoría distinta.
        self.assertEqual(len({c for _, _, c in slices}), 8)

    def test_tarta_decorativa_y_leyenda_con_texto(self):
        svg = sink.pie_svg([("a", 3), ("b", 1)])
        self.assertIn("aria-hidden=true", svg[:svg.index(">")])
        self.assertIn("a: <strong>3</strong> (75.0%)", svg)
        self.assertNotIn("fill=", svg)  # el color sale del tema (CSS)

    def test_porciones_leyenda_y_filas_enlazadas(self):
        """La misma clave data-s une porción, leyenda y filas (resaltado CSS)."""
        pairs = [("e%d" % i, 20 - i) for i in range(10)]
        svg = sink.pie_svg(pairs)
        for cls in ["s%d" % n for n in range(1, 8)] + ["so"]:
            self.assertEqual(svg.count("class=%s data-s=%s>" % (cls, cls)), 1, cls)
            self.assertEqual(svg.count("<li data-s=%s>" % cls), 1, cls)
        css = sink.PIE_HOVER_CSS
        # Sobre una porción o la leyenda: se oscurecen las demás porciones.
        self.assertIn(".cols:has([data-s=s3]:hover) svg.pie [data-s]:not([data-s=s3]),"
                      ".cols:has(.row[data-s=s3]:focus) svg.pie [data-s]:not([data-s=s3])"
                      "{opacity:.25}", css)
        # Con el teclado (filas enfocables) se resalta igual que con el ratón.
        self.assertIn(".cols:has(.row:focus) .row:not(:focus){opacity:.4}", css)
        # Las filas solo se resaltan desde la tarta o la leyenda; la fila bajo el
        # ratón se resalta por sí misma (.row:hover), no sus compañeras de «Otros».
        self.assertIn(".cols:has(svg.pie [data-s=so]:hover,li[data-s=so]:hover)"
                      " .row[data-s=so]", css)
        self.assertNotIn(".row[data-s=so]:hover", css)
        # Lo no resaltado de la lista y la leyenda también se oscurece: desde
        # una porción, las filas de otras porciones; desde una fila, todas las
        # demás filas (también las de «Otros»).
        self.assertIn(".cols:has([data-s=s3]:hover) li[data-s]:not([data-s=s3]),"
                      ".cols:has(.row[data-s=s3]:focus) li[data-s]:not([data-s=s3]),"
                      ".cols:has(svg.pie [data-s=s3]:hover,li[data-s=s3]:hover)"
                      " .row:not([data-s=s3]){opacity:.4}", css)
        self.assertIn(".cols:has(.row:hover) .row:not(:hover){opacity:.4}", css)

    def test_paletas_de_ocho_mas_otros(self):
        self.assertEqual(len(sink.PIE_COLORS), sink.PIE_SLOTS + 1)
        self.assertEqual(len(sink.PIE_COLORS_LIGHT), sink.PIE_SLOTS + 1)
        for theme in (sink.THEME_DARK, sink.THEME_LIGHT):
            for var in ["--s%d:" % n for n in range(1, 9)] + ["--so:", "--control:"]:
                self.assertEqual(theme.count(var), 1, var)


class ContrasteTest(unittest.TestCase):
    """WCAG: texto ≥ 4,5:1 y bordes de controles ≥ 3:1, en los dos temas."""

    @staticmethod
    def ratio(a, b):
        def lum(h):
            def lin(c):
                c /= 255
                return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
            r, g, bl = (lin(int(h[i:i + 2], 16)) for i in (1, 3, 5))
            return 0.2126 * r + 0.7152 * g + 0.0722 * bl
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    def test_contrastes(self):
        for theme in (sink.THEME_DARK, sink.THEME_LIGHT):
            v = dict(re.findall(r"--([a-z0-9]+):(#[0-9a-f]{6});", theme))
            for bg in ("bg", "panel", "panel2"):
                for fg in ("text", "muted", "accent", "green"):
                    self.assertGreaterEqual(self.ratio(v[fg], v[bg]), 4.5, (fg, bg))
                self.assertGreaterEqual(self.ratio(v["control"], v[bg]), 3, bg)
            # El ámbar del aviso de actualización es un punto con texto al lado.
            self.assertGreaterEqual(self.ratio(v["amber"], v["panel"]), 3)
            # El rojo solo se usa en números grandes (≥ 3:1 basta).
            self.assertGreaterEqual(self.ratio(v["red"], v["panel"]), 4.5)


class ActualizadorTest(unittest.TestCase):
    """Píldora del pie con el estado del actualizador automático."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = sink.UPDATE_DIR
        sink.UPDATE_DIR = self.dir
        self.now = __import__("datetime").datetime(2026, 12, 22, 23, 0, 0)

    def tearDown(self):
        sink.UPDATE_DIR = self.old
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, name, data):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))

    def version(self):
        self.write("monitor-version.json", {"tag": "monitor-v1.0.0", "commit": "c" * 40,
                                            "installed_at": "2026-12-22T21:02:51"})

    def check(self, at, result):
        self.write("monitor-update-state.json", {"last_check": {"at": at, "result": result}})

    def test_sin_actualizador(self):
        html = sink.update_badge(self.now)
        self.assertIn("badge upd upd-off", html)
        self.assertIn(">Actualización automática no instalada</p>", html)
        self.assertIsNone(sink.monitor_version())

    def test_al_dia_en_verde(self):
        self.version()
        self.check("2026-12-22T22:30:00", "up-to-date")
        html = sink.update_badge(self.now)
        self.assertIn("badge upd upd-ok", html)
        self.assertEqual(sink.monitor_version(), "1.0.0")
        self.assertIn("Monitor v1.0.0 · comprobado 22/12/2026 22:30"
                      " · instalado 22/12/2026 21:02", html)

    def test_fallo_en_ambar_con_motivo(self):
        self.version()
        self.check("2026-12-22T22:30:00", "fetch-failed")
        html = sink.update_badge(self.now)
        self.assertIn("badge upd upd-warn", html)
        self.assertIn("(sin conexión con GitHub)", html)

    def test_comprobacion_antigua_en_ambar(self):
        self.version()
        self.check("2026-12-22T09:00:00", "up-to-date")
        html = sink.update_badge(self.now)
        self.assertIn("badge upd upd-warn", html)
        self.assertIn("(hace más de 13 h)", html)

    def test_sin_comprobacion_y_ficheros_rotos(self):
        self.version()
        self.write("monitor-update-state.json", "{no es json")
        self.assertIn("sin comprobar aún", sink.update_badge(self.now))
        self.write("monitor-version.json", {"tag": "<b>", "installed_at": "x"})
        self.check("2026-12-22T22:30:00", "<script>")
        html = sink.update_badge(self.now)
        self.assertIn("Monitor sin versión", html)
        self.assertIn("(con error)", html)
        self.assertNotIn("<b>", html)
        self.assertNotIn("<script>", html)


class PanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        sink.init_db()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.port = cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def get(self, path, cookie=None):
        import http.client
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        con.request("GET", path, headers={"Cookie": cookie} if cookie else {})
        res = con.getresponse()
        body = res.read().decode()
        con.close()
        return res.status, res.headers, body

    def test_cabecera_con_icono_y_enlaces(self):
        _, _, html = self.get("/")
        head = html[html.index("<header class=topbar>"):html.index("</header>")]
        self.assertIn("<img src='data:image/svg+xml;base64,", head)
        self.assertIn("<link rel=icon type='image/svg+xml' href='data:image/svg+xml;base64,",
                      html)
        self.assertIn("<a class=chip href='https://github.com/emilio-devesa/NeverRed'"
                      " target=_blank rel='noopener noreferrer'>GitHub", head)
        self.assertIn("<a class=chip href='https://emilio-devesa.github.io/NeverRed/'"
                      " target=_blank rel='noopener noreferrer'>Documentación", head)
        # Solo el script de navegación del panel (la cabecera funciona sin él).
        self.assertNotIn("<script", html.replace(sink.PANEL_SCRIPT, ""))
        self.assertEqual(head.count("(se abre en otra pestaña)"), 2)
        # Los números de las tarjetas no son encabezados (h1 → h2 sin saltos).
        levels = [int(n) for n in re.findall(r"<h([1-6])[ >]", html)]
        self.assertEqual(levels[:2], [1, 2])
        self.assertIn(sink.PIE_HOVER_CSS, html)
        import base64
        icon = base64.b64decode(head.split("base64,")[1].split("'")[0]).decode()
        self.assertTrue(icon.startswith("<svg") and icon.endswith("</svg>"))

    def test_dos_bandas_y_fichas_con_icono(self):
        _, _, html = self.get("/")
        # Barra, franja con el título y las fichas, y después el contenido.
        self.assertLess(html.index("<header class=topbar>"), html.index("<section class=hero>"))
        hero = html[html.index("<section class=hero>"):html.index("</section>")]
        self.assertIn("<h1>Telemetría beta</h1>", hero)
        self.assertIn("<p class=badge><i aria-hidden=true></i>Solo agregados · actualizado", hero)
        self.assertLess(html.index("</section>"), html.index("<main class=wrap>"))
        self.assertNotIn("@@I_", html)
        cards = re.findall(r"<div class=card><span class=ico>(<svg [^>]*>)", hero)
        self.assertEqual(cards, ["<svg viewBox='0 0 24 24' aria-hidden=true focusable=false>"] * 4)
        for name in ("users", "userplus", "repeat", "pulse"):
            self.assertIn(sink.icon(name), hero)
        # Selector de periodo: 30 días por defecto, como enlaces GET.
        self.assertIn("<a class=chip href='/?periodo=30' aria-current=true>30 días</a>", hero)
        self.assertIn("<a class=chip href='/?periodo=todo'>Todo</a>", hero)

    def test_tema_oscuro_por_defecto_y_boton_al_claro(self):
        _, _, html = self.get("/?sort_event=name:asc")
        self.assertIn("<html lang=es data-tema=oscuro>", html)
        self.assertIn("<a class='chip icon' href='/?sort_event=name%3Aasc&amp;tema=claro'"
                      " aria-label='Cambiar a tema claro' title='Cambiar a tema claro'>"
                      + sink.icon("moon") + "</a>", html)

    def test_el_boton_guarda_el_tema_y_vuelve_al_panel(self):
        status, headers, _ = self.get("/?sort_event=name:asc&tema=claro")
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/?sort_event=name%3Aasc")
        cookie = headers["Set-Cookie"]
        self.assertTrue(cookie.startswith("nr_monitor_tema=claro;"))
        for attr in ("Path=/", "HttpOnly", "SameSite=Strict"):
            self.assertIn(attr, cookie)
        _, _, html = self.get("/", cookie="otra=1; nr_monitor_tema=claro")
        self.assertIn("<html lang=es data-tema=claro>", html)
        self.assertIn("<meta name=color-scheme content='light'>", html)
        self.assertIn(" aria-label='Cambiar a tema oscuro' title='Cambiar a tema oscuro'>%s</a>"
                      % sink.icon("sun"), html)
        # Los dos temas definen los cinco tonos del gráfico de uso.
        for n in range(5):
            self.assertEqual(html.count("--h%d:" % n), 2)

    def test_aviso_de_pendientes_enlaza_a_la_tabla(self):
        con = sink.db()
        con.execute("INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
                    " first_seen, updated_at) VALUES (?,?,?,?,?)",
                    ("aviso-pend-0001", "ssh-ed25519 " + "A" * 68, "pending", 1, 5))
        con.commit()
        try:
            _, _, html = self.get("/")
            head = html[html.index("<header class=topbar>"):html.index("</header>")]
            self.assertRegex(head, r"<a class='chip warn' href='#instalaciones'><svg[^>]*>.*?"
                                   r"</svg> \d+ pendientes?</a>")
            self.assertIn("<details class=block open id=instalaciones>", html)
        finally:
            con.execute("DELETE FROM sink_identities WHERE install_id = 'aviso-pend-0001'")
            con.commit()
            con.close()

    def test_periodo_en_los_enlaces_y_valor_invalido(self):
        con = sink.db()
        con.execute("INSERT OR REPLACE INTO sink_batches (install_id, day, hour, event, count,"
                    " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                    ("periodo-000001", sink._today().isoformat(), "10", "app_opened", 1,
                     "2.12.0", "macOS", 1))
        con.commit()
        self.addCleanup(con.close)
        self.addCleanup(con.commit)
        self.addCleanup(con.execute, "DELETE FROM sink_batches WHERE install_id = 'periodo-000001'")
        _, _, html = self.get("/?sort_event=name:asc&periodo=7")
        self.assertIn("<a class=chip href='/?sort_event=name%3Aasc&amp;periodo=7'"
                      " aria-current=true>7 días</a>", html)
        # El orden de las listas conserva el periodo.
        self.assertIn("/?sort_event=count%3Adesc&amp;periodo=7", html)
        _, _, html = self.get("/?periodo=365")
        self.assertIn("aria-current=true>30 días</a>", html)
        self.assertNotIn("365", html[html.index("<section class=hero>"):
                                     html.index("</section>")])

    def test_navegacion_sin_recarga_es_una_mejora(self):
        _, _, html = self.get("/")
        # Un solo script, al final, y los enlaces siguen siendo enlaces normales.
        self.assertEqual(html.count("<script>"), 1)
        self.assertTrue(html.endswith(sink.PANEL_SCRIPT + "</body></html>"))
        self.assertIn("<p class=sr id=nr-live aria-live=polite></p>", html)
        self.assertIn("<a class=chip href='/?periodo=7'>7 días</a>", html)
        # Solo enlaces del panel: ni descargas ni otras pestañas ni formularios.
        self.assertIn("u.pathname !== '/'", sink.PANEL_SCRIPT)
        self.assertIn("a.target", sink.PANEL_SCRIPT)
        self.assertNotIn("submit", sink.PANEL_SCRIPT)

    def test_descarga_csv(self):
        con = sink.db()
        today = sink._today().isoformat()
        con.execute("INSERT OR REPLACE INTO sink_batches (install_id, day, hour, event, count,"
                    " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                    ("csv-0000000001", today, "10", "app_opened", 2, "=1+1", "macOS", 1))
        con.commit()
        try:
            import http.client
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.request("GET", "/api/sink-csv?tabla=versiones&periodo=7")
            res = c.getresponse()
            body = res.read().decode("utf-8")
            self.assertEqual(res.status, 200)
            self.assertTrue(res.getheader("Content-Type").startswith("text/csv"))
            self.assertIn("attachment;", res.getheader("Content-Disposition"))
            self.assertTrue(body.startswith("\ufeffversion,eventos,instalaciones\r\n"))
            # Una versión con aspecto de fórmula no se ejecuta en la hoja.
            self.assertIn("'=1+1,2,1", body)
            c.request("GET", "/api/sink-csv?tabla=otra")
            res = c.getresponse()
            res.read()
            self.assertEqual(res.status, 400)
            # Desde otra web: rechazado, como la copia de seguridad.
            c.request("GET", "/api/sink-csv?tabla=actividad",
                      headers={"Origin": "https://evil.example"})
            res = c.getresponse()
            res.read()
            self.assertEqual(res.status, 403)
            c.close()
        finally:
            con.execute("DELETE FROM sink_batches WHERE install_id = 'csv-0000000001'")
            con.commit()
            con.close()

    def installs_row(self, html, iid):
        table = html[html.index("<table class=installs>"):]
        table = table[:table.index("</table>")]
        # Desde la celda del ID (excluida) hasta el final de la fila.
        row = table[table.index("<code>%s</code></td>" % iid) + len("<code>%s</code></td>" % iid):]
        return row[:row.index("</tr>")]

    def test_tabla_de_instalaciones(self):
        approved, pending, rejected = "a1b2c3d4e5f60718", "f1e2d3c4b5a69788", "0badc0de0badc0de"
        accepted_at, sent_at = 1765000000, 1766000000
        con = sink.db()
        con.executemany(
            "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
            " first_seen, updated_at) VALUES (?,?,?,?,?)",
            [(approved, "ssh-ed25519 " + "A" * 68, "approved", 1, accepted_at),
             (pending, "ssh-ed25519 " + "B" * 68, "pending", 1, 2),
             (rejected, "ssh-ed25519 " + "C" * 68, "rejected", 1, 3)])
        # La plataforma es la del lote más reciente, y el último envío, el de
        # sink_stats (se actualiza con cada lote recibido).
        con.executemany(
            "INSERT OR REPLACE INTO sink_batches (install_id, day, hour, event, count,"
            " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            [(approved, "2026-11-01", "10", "app_opened", 1, "2.11.0", "Linux", 10),
             (approved, "2026-12-01", "10", "app_opened", 1, "2.12.0", "macOS", 20)])
        con.execute("INSERT OR REPLACE INTO sink_stats (install_id, total_sends,"
                    " total_fails, version, updated_at) VALUES (?,?,?,?,?)",
                    (approved, 5, 0, "2.12.0", sent_at))
        con.commit()
        con.close()
        _, _, html = self.get("/")
        self.assertIn("<th scope=col>ID</th><th scope=col>Estado</th>"
                      "<th scope=col>Aceptada</th><th scope=col>Plataforma</th>"
                      "<th scope=col>Último envío</th>", html)

        def stamp(ts):
            # Fecha relativa, con la exacta (hora local) al pasar el ratón. El
            # texto relativo se quita para no depender del reloj al comparar.
            return re.sub(r">[^<]*</time>", "></time>", sink._ago(ts, time.time()))

        row = self.installs_row(html, approved)
        cells = [re.sub(r">[^<]*</time>", "></time>", c)
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", row)[:4]]
        self.assertEqual(cells, ["aceptada", stamp(accepted_at), "macOS", stamp(sent_at)])
        self.assertIn("<button aria-label='Expulsar la instalación %s'>Expulsar</button>"
                      % approved, row)

        row = self.installs_row(html, pending)
        self.assertEqual(re.findall(r"<td[^>]*>(.*?)</td>", row)[:4],
                         ["pendiente", "—", "—", "—"])
        self.assertIn("<button aria-label='Aceptar la instalación %s'>Aceptar</button>"
                      % pending, row)
        self.assertIn("<button aria-label='Rechazar la instalación %s'>Rechazar</button>"
                      % pending, row)

        row = self.installs_row(html, rejected)
        self.assertEqual(re.findall(r"<td[^>]*>(.*?)</td>", row),
                         ["rechazada", "—", "—", "—", "—"])
        self.assertNotIn("<button", row)
        # La tabla se puede desplazar con el teclado en pantallas estrechas.
        self.assertIn("<div class=tablewrap role=region tabindex=0"
                      " aria-label='Instalaciones'>", html)

    def test_un_tema_desconocido_no_se_guarda(self):
        status, headers, _ = self.get("/?tema=<b>")
        self.assertEqual(status, 303)
        self.assertIsNone(headers.get("Set-Cookie"))
        self.assertEqual(headers["Location"], "/")
        _, _, html = self.get("/", cookie="nr_monitor_tema=<b>")
        self.assertIn("data-tema=oscuro>", html)

    def test_el_panel_muestra_la_ficha(self):
        con = sink.db()
        con.execute("INSERT OR IGNORE INTO sink_batches (install_id, day, hour, event,"
                    " count, updated_at) VALUES (?,?,?,?,?,?)",
                    ("e" * 16, "2026-12-31", "23", "app_opened", 1, 0))
        con.execute("INSERT OR IGNORE INTO sink_batches (install_id, day, hour, event,"
                    " count, updated_at, version) VALUES (?,?,?,?,?,?,?)",
                    ("f" * 16, datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
                     "00", "idioma_es", 1, 0, "2.15.0"))
        con.commit()
        con.close()
        with urllib.request.urlopen("http://127.0.0.1:%d/" % self.port) as r:
            html = r.read().decode()
        self.assertIn("<h2>Cuándo se usa (UTC)</h2>", html)
        # D-144: dice por qué no hay países, en vez de «Sin datos».
        self.assertRegex(html, r"Sin país todavía: \d+\.")
        self.assertIn("El relay no tiene la tabla de países", html)
        self.assertEqual(html.count("<svg class=heatmap"), 6)
        self.assertIn("Más uso: día 31", html)
        hero = html[html.index("<section class=hero>"):html.index("</section>")]
        self.assertIn("<div class=badges><p class=badge>", hero)
        self.assertIn("<p class='badge upd", hero)
        self.assertNotIn("panel v", hero.lower())
        self.assertNotIn("<footer", html)
        # Orden por utilidad: evolución, retención, qué se usa, cuándo,
        # versiones, salud y, al final, la gestión.
        titles = re.findall(r"<h2>([^<(]+)", html)
        # (Sin identidades en esta base, la ficha de instalaciones no sale.)
        self.assertEqual([t.strip() for t in titles],
                         ["Actividad", "Retención", "Funciones más empleadas",
                          "Fiabilidad y rendimiento", "Entorno de las instalaciones",
                          "Idioma y país", "Cuándo se usa", "Adopción de versiones", "Versiones",
                          "Plataformas", "Salud", "Copia de seguridad"])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(_sink_db.name + suffix)
            except OSError:
                pass
