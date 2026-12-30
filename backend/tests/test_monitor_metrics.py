"""Métricas del panel del monitor que salen de los datos que ya llegan.

Ejecutar: python3 backend/tests/test_monitor_metrics.py
"""
import datetime
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

_tmpdir = tempfile.mkdtemp()
os.environ.setdefault("NEVERRED_SINK_DB", os.path.join(_tmpdir, "sink.db"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import telemetry_sink as sink  # noqa: E402

D = datetime.date


def tearDownModule():
    shutil.rmtree(_tmpdir, ignore_errors=True)


def db(rows, stats=()):
    """Base en memoria: filas (install, día, hora, evento, recuento[, versión,
    plataforma, recibido])."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE sink_batches (install_id TEXT, day TEXT, hour TEXT,"
                " event TEXT, count INTEGER, version TEXT DEFAULT '',"
                " platform TEXT DEFAULT 'macOS', updated_at INTEGER DEFAULT 0)")
    con.execute("CREATE TABLE sink_stats (install_id TEXT, total_sends INTEGER,"
                " total_fails INTEGER, version TEXT, updated_at INTEGER)")
    for r in rows:
        r = tuple(r) + ("2.12.0", "macOS", 0)[len(r) - 5:]
        con.execute("INSERT INTO sink_batches VALUES (?,?,?,?,?,?,?,?)", r)
    con.executemany("INSERT INTO sink_stats VALUES (?,?,?,?,?)", stats)
    return con


def days(start, n):
    return [(start + datetime.timedelta(days=i)).isoformat() for i in range(n)]


class PeriodoTest(unittest.TestCase):
    def test_limites_y_periodo_anterior(self):
        con = db([("a", "2026-01-05", "10", "app_opened", 1)])
        start, end, prev = sink.period_bounds(con, "30", D(2026, 12, 18))
        self.assertEqual((start, end), (D(2026, 11, 19), D(2026, 12, 18)))
        self.assertEqual(prev, (D(2026, 10, 20), D(2026, 11, 18)))
        start, end, prev = sink.period_bounds(con, "todo", D(2026, 12, 18))
        self.assertEqual((start, end, prev), (D(2026, 1, 5), D(2026, 12, 18), None))

    def test_valor_desconocido_cae_al_defecto(self):
        self.assertEqual(sink.period_of({"periodo": ["365"]}), "30")
        self.assertEqual(sink.period_of({}), "30")
        self.assertEqual(sink.period_of({"periodo": ["todo"]}), "todo")


class CifrasTest(unittest.TestCase):
    def test_activas_nuevas_fidelidad_y_eventos(self):
        # a, todos los días (desde antes del periodo); b, un día y nueva.
        rows = [("a", d, "10", "app_opened", 2) for d in days(D(2026, 12, 1), 18)]
        rows.append(("b", "2026-12-15", "10", "app_opened", 4))
        k = sink.summary_kpis(db(rows), D(2026, 12, 9), D(2026, 12, 18))
        self.assertEqual((k["active"], k["new"], k["events"]), (2, 1, 24))
        # (10 + 1) instalaciones-día / 10 días / 2 activas.
        self.assertAlmostEqual(k["fidelity"], 0.55)
        self.assertAlmostEqual(k["per_active"], 12)

    def test_periodo_vacio(self):
        k = sink.summary_kpis(db([]), D(2026, 12, 1), D(2026, 12, 7))
        self.assertEqual((k["active"], k["fidelity"], k["per_active"]), (0, None, None))


class SeriesTest(unittest.TestCase):
    def test_serie_diaria_con_ceros_y_altas(self):
        con = db([("a", "2026-12-01", "10", "app_opened", 1),
                  ("a", "2026-12-03", "10", "app_opened", 1),
                  ("b", "2026-12-03", "11", "app_opened", 2)])
        s = sink.daily_series(con, D(2026, 12, 1), D(2026, 12, 4))
        self.assertEqual([(a, e, n) for _d, a, e, n in s],
                         [(1, 1, 1), (0, 0, 0), (2, 3, 1), (0, 0, 0)])
        # 1/12 es martes: su semana empieza el lunes 30/11.
        self.assertEqual(sink.weekly_new(s), [(D(2026, 11, 30), 2)])


class RetencionTest(unittest.TestCase):
    def test_cohortes_por_semana_de_alta(self):
        # Semana del 30/11: a solo esa semana; b esa y la siguiente.
        con = db([("a", "2026-12-01", "10", "app_opened", 1),
                  ("b", "2026-12-02", "10", "app_opened", 1),
                  ("b", "2026-12-08", "10", "app_opened", 1)])
        (monday, size, row), = sink.cohorts(con, D(2026, 12, 10))
        self.assertEqual((monday, size), (D(2026, 11, 30), 2))
        self.assertEqual(row[:2], [1.0, 0.5])
        self.assertTrue(all(v is None for v in row[2:]))  # semanas que no han llegado

    def test_embudo_y_mediana_hasta_el_primer_asiento(self):
        con = db([("a", "2026-12-01", "10", "app_opened", 1),
                  ("a", "2026-12-01", "10", "vista_diario", 1),
                  ("a", "2026-12-04", "10", "asiento_creado", 1),
                  ("a", "2026-12-05", "10", "asiento_creado", 1),
                  ("a", "2026-12-05", "10", "export_json", 1),
                  ("b", "2026-12-01", "10", "app_opened", 1),
                  ("b", "2026-12-02", "10", "asiento_creado", 1),
                  ("c", "2026-12-01", "10", "app_opened", 1)])
        steps, median = sink.funnel(con)
        self.assertEqual([n for _s, n in steps], [3, 1, 2, 1, 1])
        self.assertEqual(median, 3)  # b tardó 1 día y a, 3: la mediana de [1, 3]


class FuncionesTest(unittest.TestCase):
    def test_alcance_y_calidad(self):
        con = db([("a", "2026-12-01", "10", "app_opened", 2),
                  ("a", "2026-12-01", "10", "vista_diario", 4),
                  ("a", "2026-12-01", "10", "asiento_creado", 10),
                  ("a", "2026-12-01", "10", "asiento_eliminado", 1),
                  ("b", "2026-12-02", "10", "app_opened", 2),
                  ("b", "2026-12-02", "10", "export_json", 1)])
        reach, active = sink.feature_reach(con, D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual(active, 2)
        by = {e: (n, base) for e, n, base in reach}
        self.assertEqual(by["app_opened"], (2, 2))
        self.assertEqual(by["vista_diario"], (1, 2))
        q = sink.usage_quality(con, D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual(q["opens_per_day"], 2)       # 4 aperturas en 2 días-instalación
        self.assertEqual(q["views_per_open"], 1)      # 4 vistas / 4 aperturas
        self.assertEqual(q["deleted_per_100"], 10)
        self.assertEqual(q["exporters"], 0.5)

    def test_dia_de_la_semana(self):
        # Del lunes 30/11 al domingo 13/12: cada día de la semana, dos veces.
        con = db([("a", "2026-11-30", "10", "app_opened", 1),
                  ("a", "2026-12-07", "10", "app_opened", 3),
                  ("b", "2026-12-13", "10", "app_opened", 1)])
        wd = sink.weekday_activity(con)
        self.assertEqual([c["times"] for c in wd], [2] * 7)
        self.assertEqual((wd[0]["installs"], wd[0]["events"]), (2, 4))
        self.assertEqual(wd[6]["installs"], 1)


class VersionesTest(unittest.TestCase):
    def test_orden_de_versiones(self):
        self.assertGreater(sink.version_key("2.10.0"), sink.version_key("2.9.2"))
        self.assertLess(sink.version_key(""), sink.version_key("0.0.1"))
        self.assertLess(sink.version_key("beta"), sink.version_key("1.0"))

    def test_reparto_diario_cuenta_cada_instalacion_una_vez(self):
        # a se actualiza el día 2: ese día cuenta solo con la más nueva.
        con = db([("a", "2026-12-01", "10", "app_opened", 1, "2.11.0"),
                  ("a", "2026-12-02", "09", "app_opened", 1, "2.11.0"),
                  ("a", "2026-12-02", "20", "app_opened", 1, "2.12.0"),
                  ("b", "2026-12-02", "10", "app_opened", 1, "2.11.0")])
        dias, series = sink.version_adoption(con, D(2026, 12, 1), D(2026, 12, 3))
        shares = {name: s for name, _c, s in series}
        self.assertEqual([name for name, _c, _s in series], ["2.12.0", "2.11.0"])
        self.assertEqual(shares["2.12.0"], [0.0, 0.5, None])
        self.assertEqual(shares["2.11.0"], [1.0, 0.5, None])

    def test_mas_de_ocho_versiones_se_agrupan(self):
        rows = [("i%d" % n, "2026-12-01", "10", "app_opened", 1, "2.%d.0" % n)
                for n in range(10)]
        _d, series = sink.version_adoption(db(rows), D(2026, 12, 1), D(2026, 12, 1))
        self.assertEqual(len(series), 8)
        self.assertEqual(series[0][0], "2.9.0")
        self.assertEqual(series[-1][:2], ("Otras (3)", "so"))

    def test_versiones_agrupadas_en_otras(self):
        rows = [("i%d" % n, "2026-12-01", "10", "app_opened", 1, "2.%d.0" % n)
                for n in range(10)]
        folded = []
        sink.version_adoption(db(rows), D(2026, 12, 1), D(2026, 12, 1), folded)
        self.assertEqual(folded, ["2.2.0", "2.1.0", "2.0.0"])

    def test_tramos_del_grafico_enlazados_a_su_version(self):
        days = ["2026-12-01", "2026-12-02"]
        svg = sink.stack_chart(days, [("2.12.0", "s1", [0.25, None]),
                                      ("2.11.0", "s2", [0.75, None])], "Reparto")
        self.assertIn("<polygon class='band s1' data-s=s1 ", svg)
        self.assertIn("<title>01/12/2026: 2.12.0 25 % (2.12.0 25 %, 2.11.0 75 %)</title>", svg)
        self.assertEqual(svg.count("<rect class=hit data-s="), 2)
        self.assertIn("<title>02/12/2026: sin datos</title>", svg)
        # Cada color, su franja, su leyenda y sus filas; «Otras» incluida.
        for cls in ("s1", "s7", "so"):
            self.assertIn("svg.chart [data-s=%s]:hover" % cls, sink.ADOPT_HOVER_CSS)
            self.assertIn("tr.v[data-s=%s]:focus" % cls, sink.ADOPT_HOVER_CSS)

    def test_velocidad_de_adopcion(self):
        rows = []
        for d in days(D(2026, 12, 1), 6):
            rows += [("a", d, "10", "app_opened", 1, "2.11.0" if d < "2026-12-02" else "2.12.0"),
                     ("b", d, "10", "app_opened", 1, "2.11.0" if d < "2026-12-04" else "2.12.0")]
        speed = {v: (first, d50, d90) for v, first, d50, d90 in sink.adoption_speed(db(rows))}
        # 2.12.0 llega el 2/12 con la mitad; el 4/12 la tienen todas.
        self.assertEqual(speed["2.12.0"], ("2026-12-02", 0, 2))
        self.assertEqual(speed["2.11.0"][1:], (0, 0))

    def test_atrasadas_y_bajadas(self):
        rows = [("a", "2026-12-10", "10", "app_opened", 1, "2.12.0"),
                ("b", "2026-12-10", "10", "app_opened", 1, "2.11.0"),
                ("c", "2026-12-01", "10", "app_opened", 1, "2.12.0"),
                ("c", "2026-12-05", "10", "app_opened", 1, "2.11.0"),
                ("d", "2026-10-01", "10", "app_opened", 1, "2.9.0")]   # inactiva
        newest, stuck, down = sink.version_problems(db(rows), D(2026, 12, 12))
        self.assertEqual(newest, "2.12.0")
        # b y c estuvieron activas en los últimos 14 días con la 2.11.0; d no.
        self.assertEqual([(i, v) for i, v, _d in stuck], [("b", "2.11.0"), ("c", "2.11.0")])
        self.assertEqual(down, [("c", "2.12.0", "2.11.0", "2026-12-05")])


class V213Test(unittest.TestCase):
    """Métricas de los eventos de 2.13.0 y su convivencia con las anteriores."""

    def rows(self):
        # a: 2.13.0 desde el principio; b: 2.12.0 (no envía nada nuevo).
        r = [("a", "2026-12-01", "10", "app_opened", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "guardado_rapido", 40, "2.13.0"),
             ("a", "2026-12-01", "10", "guardado_lento", 8, "2.13.0"),
             ("a", "2026-12-01", "10", "guardado_error_red", 2, "2.13.0"),
             ("a", "2026-12-01", "10", "carga_media", 3, "2.13.0"),
             ("a", "2026-12-01", "10", "modo_servidor", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "so_linux", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "libro_hasta_100", 1, "2.13.0"),
             ("a", "2026-12-02", "10", "libro_hasta_1000", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "cuenta_activa_dia", 3, "2.13.0"),
             ("a", "2026-12-01", "10", "pwa_instalada", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "demo_entrada", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "asiento_creado", 10, "2.13.0"),
             ("a", "2026-12-01", "10", "demo_asiento_creado", 4, "2.13.0"),
             ("a", "2026-12-01", "10", "hito_primer_asiento", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "simulador_prestamo", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "import_json", 1, "2.13.0"),
             ("a", "2026-12-01", "10", "import_rechazado", 1, "2.13.0"),
             ("b", "2026-12-01", "10", "app_opened", 1, "2.12.0"),
             ("b", "2026-12-01", "10", "asiento_creado", 5, "2.12.0")]
        return db(r)

    def test_los_eventos_de_sistema_no_suman_como_uso(self):
        k = sink.summary_kpis(self.rows(), D(2026, 12, 1), D(2026, 12, 2))
        # Solo los de uso: a, 1 apertura + 1 demo + 10 asientos + 1 simulador +
        # 1 importación; b, 1 + 5. Guardados, modo, hitos… no suman.
        self.assertEqual(k["events"], 20)
        reach, active = sink.feature_reach(self.rows(), D(2026, 12, 1), D(2026, 12, 2))
        by = {e: (n, base) for e, n, base in reach}
        self.assertNotIn("guardado_rapido", by)
        self.assertNotIn("modo_servidor", by)
        # Función nueva: su base son las activas que ya tienen la 2.13.0.
        self.assertEqual(by["simulador_prestamo"], (1, 1))
        self.assertEqual(by["app_opened"], (2, 2))

    def test_fiabilidad_y_tiempos(self):
        r = sink.reliability(self.rows(), D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual(r["versions"], [("2.13.0", 50, [2, 0, 0])])
        self.assertEqual((r["base"], r["imports"]), (1, (1, 1)))
        load, save = sink.timing(self.rows(), D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual([n for _l, n in load], [0, 3, 0])
        self.assertEqual([n for _l, n in save], [40, 0, 8])

    def test_entorno_cuenta_cada_instalacion_una_vez(self):
        env = sink.environment(self.rows(), D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual(dict(env["modes"])["Servidor (Python)"], 1)
        self.assertEqual(env["systems"], [("Linux", 1)])
        # El último tramo del periodo: de 101 a 1000.
        self.assertEqual([n for _l, n in env["books"]], [0, 1, 0])
        self.assertEqual(env["pwa"], (1, 1))
        self.assertEqual([n for _l, n in env["accounts"]], [0, 1, 0])
        self.assertEqual(env["accounts_mean"], 3)

    def test_hitos_solo_de_las_nuevas_y_demo(self):
        steps, (tried, converted) = sink.milestones(self.rows())
        self.assertEqual(steps[0], ("Empezaron con la 2.13.0", 1))
        self.assertEqual(dict(steps)["Primer asiento"], 1)
        self.assertEqual((tried, converted), (1, 1))
        # Solo versiones 2.13.0+: la 2.12.0 no separa la demo.
        self.assertEqual(sink.demo_share(self.rows(), D(2026, 12, 1), D(2026, 12, 2)), (10, 4))

    def test_csv_de_fiabilidad_y_entorno(self):
        rows = sink.csv_rows(self.rows(), "fiabilidad", D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual(rows[1], ("2.13.0", 50, 2, 0, 0))
        rows = sink.csv_rows(self.rows(), "entorno", D(2026, 12, 1), D(2026, 12, 2))
        self.assertIn(("sistema", "Linux", 1), rows)

    def test_nombre_del_sistema(self):
        self.assertEqual(sink.os_label("so_macos_15"), "macOS 15")
        self.assertEqual(sink.os_label("so_windows_otra"), "Windows (otra)")
        self.assertEqual(sink.os_label("so_linux"), "Linux")


class V215Test(unittest.TestCase):
    """Idioma de la interfaz y país aproximado (2.15.0)."""

    def rows(self):
        # a y b: 2.15.0; c: 2.14.3, sin idioma; d: 2.15.0 sin actividad en el periodo.
        con = db([("a", "2026-12-01", "10", "app_opened", 1, "2.15.0"),
                  ("a", "2026-12-01", "10", "idioma_de", 1, "2.15.0"),
                  ("a", "2026-12-02", "10", "idioma_de", 2, "2.15.0"),
                  ("b", "2026-12-01", "10", "idioma_ja", 1, "2.15.0"),
                  ("b", "2026-12-01", "10", "asiento_creado", 3, "2.15.0"),
                  ("c", "2026-12-01", "10", "app_opened", 1, "2.14.3"),
                  ("d", "2026-11-01", "10", "idioma_ru", 1, "2.15.0")])
        con.execute("CREATE TABLE sink_countries (install_id TEXT PRIMARY KEY,"
                    " country TEXT NOT NULL, updated_at INTEGER NOT NULL)")
        con.executemany("INSERT INTO sink_countries VALUES (?,?,0)",
                        [("a", "DE"), ("b", "ZZ"), ("c", "DE"), ("d", "RU")])
        return con

    def test_idioma_y_pais(self):
        lc = sink.languages_countries(self.rows(), D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual(lc["base"], 2)
        self.assertEqual(lc["languages"], [("Deutsch", 3), ("日本語", 1)])
        # Solo las activas del periodo; ZZ (reservada) es «Desconocido».
        self.assertEqual(lc["countries"], [("DE", 2), ("Desconocido", 1)])
        self.assertEqual(lc["unknown"], 0)

    def test_instalaciones_sin_pais(self):
        """D-144: las que aún no lo tienen se cuentan aparte, no desaparecen."""
        con = self.rows()
        con.execute("DELETE FROM sink_countries WHERE install_id IN ('a', 'd')")
        lc = sink.languages_countries(con, D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual((lc["countries"], lc["unknown"]), ([("DE", 1), ("Desconocido", 1)], 1))

    def test_el_idioma_no_es_una_funcion(self):
        k = sink.summary_kpis(self.rows(), D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual(k["events"], 5)  # 2 aperturas + 3 asientos
        reach, _active = sink.feature_reach(self.rows(), D(2026, 12, 1), D(2026, 12, 2))
        self.assertFalse(any(e.startswith("idioma_") for e, _n, _b in reach))

    def test_csv_de_idioma(self):
        rows = sink.csv_rows(self.rows(), "idioma", D(2026, 12, 1), D(2026, 12, 2))
        self.assertEqual(rows[0], ("grupo", "valor", "recuento"))
        self.assertIn(("idioma", "Deutsch", 3), rows)
        self.assertIn(("pais", "DE", 2), rows)


class SaludTest(unittest.TestCase):
    def test_conflictos_fallos_y_retraso(self):
        end_of_hour = datetime.datetime(2026, 12, 1, 11, tzinfo=datetime.timezone.utc).timestamp()
        rows = [("a", "2026-12-01", "10", "asiento_creado", 50, "2.12.0", "macOS",
                 int(end_of_hour + 600)),
                ("a", "2026-12-01", "10", "conflicto_409", 2, "2.12.0", "macOS",
                 int(end_of_hour + 2 * 86400)),
                ("b", "2026-12-01", "10", "app_opened", 1, "2.11.0", "Windows", 0)]
        stats = [("a", 10, 1, "2.12.0", 0), ("b", 4, 2, "2.11.0", 0)]
        h = sink.health(db(rows, stats), D(2026, 12, 1), D(2026, 12, 1))
        self.assertEqual(h["conflicts"], [("2.12.0", 50, 2)])
        self.assertEqual(h["fails_version"], [("2.12.0", 10, 1), ("2.11.0", 4, 2)])
        self.assertEqual(dict((p, (s, f)) for p, s, f in h["fails_platform"]),
                         {"macOS": (10, 1), "Windows": (4, 2)})
        # Los lotes sin hora de recepción (0, p. ej. importados) no cuentan.
        self.assertEqual(h["lag_n"], 2)
        self.assertEqual([n for _l, n in h["lag_buckets"]], [1, 0, 0, 1, 0])


class FormatoTest(unittest.TestCase):
    def test_ejes_redondos_y_sin_fracciones(self):
        self.assertEqual([sink.nice_max(v) for v in (0, 1, 3, 7, 12, 260)],
                         [1, 1, 5, 10, 20, 500])
        self.assertEqual(sink._ticks(1), (0, 1))
        self.assertEqual(sink._ticks(20), (0, 10, 20))

    def test_csv_sin_formulas(self):
        self.assertEqual(sink.csv_safe("=SUMA(A1)"), "'=SUMA(A1)")
        self.assertEqual(sink.csv_safe("-1"), "'-1")
        self.assertEqual(sink.csv_safe("2.12.0"), "2.12.0")
        self.assertEqual(sink.csv_safe(5), "5")

    def test_fechas_relativas(self):
        self.assertIn(">hace 5 min</time>", sink._ago(1000, 1000 + 300))
        self.assertIn(">hace 1 día</time>", sink._ago(1000, 1000 + 86400))
        self.assertIn(">hace 3 días</time>", sink._ago(1000, 1000 + 3 * 86400 + 5))
        self.assertEqual(sink._ago(0, 5), "—")

    def test_graficos_con_titulo_por_dia(self):
        svg = sink.line_chart([(D(2026, 12, 1), 3), (D(2026, 12, 2), 0)], "Activas", "activas")
        self.assertIn("role=img aria-label='Activas'", svg)
        self.assertEqual(svg.count("<rect class=hit"), 2)
        self.assertIn("<title>01/12/2026: 3 activas</title>", svg)


if __name__ == "__main__":
    unittest.main()
