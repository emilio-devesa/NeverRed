#!/usr/bin/env python3
"""Uso por día del mes y por hora (UTC) en el panel del monitor.

BD en memoria o temporal y monitor local: nada sale del equipo.
"""
import os
import re
import sqlite3
import sys
import tempfile
import threading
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
                                          sink.hour_activity(con))

    def test_cuatro_graficos_con_sus_cuadros(self):
        html = self.body([("a" * 16, "2026-10-01", "10", "app_opened", 1),
                          ("b" * 16, "2026-11-30", "21", "app_opened", 3)])
        self.assertEqual(html.count("<svg class=heatmap"), 4)
        self.assertEqual(html.count("<rect"), 31 * 2 + 24 * 2)
        for title in ("Día del mes · instalaciones activas", "Día del mes · eventos",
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
            self.assertEqual(len(svgs), 2)  # el mes y, debajo, las horas
            month, hours = svgs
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
        self.assertEqual(html.count("stroke-dasharray"), 3 * 2)  # 29, 30 y 31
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


class PanelTest(unittest.TestCase):
    def test_el_panel_muestra_la_ficha(self):
        from http.server import ThreadingHTTPServer
        sink.init_db()
        con = sink.db()
        con.execute("INSERT INTO sink_batches (install_id, day, hour, event, count,"
                    " updated_at) VALUES (?,?,?,?,?,?)",
                    ("e" * 16, "2026-12-31", "23", "app_opened", 1, 0))
        con.commit()
        con.close()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/" % srv.server_address[1]) as r:
                html = r.read().decode()
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertIn("<h2>Uso por día del mes y por hora (UTC)</h2>", html)
        self.assertEqual(html.count("<svg class=heatmap"), 4)
        self.assertIn("Más uso: día 31", html)
        self.assertIn("panel v2.12.0", html)
        # La ficha va justo después de «Funciones más empleadas».
        titles = re.findall(r"<h2>([^<]+)</h2>", html)
        self.assertEqual(titles[:2], ["Funciones más empleadas",
                                      "Uso por día del mes y por hora (UTC)"])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(_sink_db.name + suffix)
            except OSError:
                pass
