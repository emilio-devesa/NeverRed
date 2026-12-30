"""Eventos de telemetría que añade el servidor (2.13.0): modo, sistema,
tamaño del libro, cuentas activas, hitos y aplicación web instalada.

Ejecutar: python3 backend/tests/test_telemetry_events.py
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["NEVERRED_DB"] = _tmp.name
os.environ.pop("NEVERRED_TELEMETRY_SINK", None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import schema  # noqa: E402
import telemetry  # noqa: E402
import telemetry_common as tc  # noqa: E402

DAY = 86400 * 20000  # un día cualquiera, a las 00:00 UTC


class SistemaTest(unittest.TestCase):
    def test_version_principal_y_nada_mas(self):
        self.assertEqual(telemetry.os_event("darwin", "15.3.1"), "so_macos_15")
        self.assertEqual(telemetry.os_event("darwin", "26.0"), "so_macos_26")
        self.assertEqual(telemetry.os_event("darwin", "10.15.7"), "so_macos_otra")
        self.assertEqual(telemetry.os_event("darwin", ""), "so_macos_otra")
        self.assertEqual(telemetry.os_event("win32", win_build=22631), "so_windows_11")
        self.assertEqual(telemetry.os_event("win32", win_build=19045), "so_windows_10")
        self.assertEqual(telemetry.os_event("win32", win_build=9600), "so_windows_otra")
        self.assertEqual(telemetry.os_event("linux"), "so_linux")
        self.assertIsNone(telemetry.os_event("freebsd13"))
        for plat, ver, build in (("darwin", "15.1", None), ("win32", None, 22000),
                                 ("linux", None, None)):
            self.assertIn(telemetry.os_event(plat, ver, build), tc.TELEMETRY_EVENTS)

    def test_modo(self):
        none = os.path.join(os.path.dirname(__file__), "no-existe")
        self.assertEqual(telemetry.install_mode({"NEVERRED_QUIT_WHEN_IDLE": "1"}, (none,)),
                         "modo_escritorio")
        self.assertEqual(telemetry.install_mode({}, (none,)), "modo_servidor")
        self.assertEqual(telemetry.install_mode({}, (none, __file__)), "modo_docker")

    def test_tramos_del_libro(self):
        doc = lambda n: json.dumps({"entries": [{}] * n})  # noqa: E731
        self.assertEqual([telemetry.book_event(doc(n)) for n in (0, 100, 101, 1000, 1001)],
                         ["libro_hasta_100", "libro_hasta_100", "libro_hasta_1000",
                          "libro_hasta_1000", "libro_mas_1000"])
        self.assertIsNone(telemetry.book_event("{roto"))
        self.assertIsNone(telemetry.book_event("[]"))

    def test_los_eventos_del_servidor_estan_en_el_catalogo(self):
        self.assertTrue(telemetry.SERVER_EVENTS <= set(tc.TELEMETRY_EVENTS_2_13))
        self.assertIn("cuenta_activa_dia", telemetry.SERVER_EVENTS)
        self.assertNotIn("pwa_instalada", telemetry.SERVER_EVENTS)


class EnriquecerTest(unittest.TestCase):
    def setUp(self):
        schema.init_db()
        self.con = schema.db()
        self.con.execute("DELETE FROM telemetry_events")
        self.con.execute("DELETE FROM telemetry_milestones")
        self.con.execute("DELETE FROM user_data")
        for uid, email in ((901, "a@t.local"), (902, "b@t.local"),
                           (903, "demo@neverred.local")):
            self.con.execute("INSERT OR IGNORE INTO users (id, name, email, password_hash,"
                             " created_at) VALUES (?,?,?,?,1)", (uid, "x", email, "x"))
        self.con.commit()

    def tearDown(self):
        self.con.close()

    def run_batch(self, uid, email, names, now=DAY + 3600, mode="modo_servidor",
                  system="so_linux"):
        out = telemetry.enrich_events(self.con, {"id": uid, "email": email},
                                      [{"event": n, "props": {}} for n in names],
                                      now, mode, system)
        self.con.executemany("INSERT INTO telemetry_events (ts, user_id, event, props)"
                             " VALUES (?,?,?,'{}')", [(now, uid, e["event"]) for e in out])
        self.con.commit()
        return [e["event"] for e in out]

    def test_modo_y_sistema_una_vez_al_dia_por_instalacion(self):
        self.assertEqual(self.run_batch(901, "a@t.local", ["app_opened"]),
                         ["app_opened", "modo_servidor", "so_linux", "cuenta_activa_dia"])
        # Otra cuenta, mismo día: cuenta activa sí; modo y sistema, no.
        self.assertEqual(self.run_batch(902, "b@t.local", ["app_opened"]),
                         ["app_opened", "cuenta_activa_dia"])
        # Otro día, otra vez.
        self.assertIn("modo_servidor", self.run_batch(901, "a@t.local", ["app_opened"],
                                                       now=DAY + 86400 + 60))

    def test_sin_apertura_no_hay_eventos_del_servidor(self):
        self.assertEqual(self.run_batch(901, "a@t.local", ["vista_diario"]), ["vista_diario"])

    def test_demo_sin_cuenta_activa_ni_libro(self):
        self.con.execute("INSERT OR REPLACE INTO user_data (user_id, data, updated_at) VALUES (903, ?, 1)",
                         (json.dumps({"entries": [{}] * 5}),))
        self.con.commit()
        self.assertEqual(self.run_batch(903, "demo@neverred.local", ["app_opened"]),
                         ["app_opened", "modo_servidor", "so_linux"])

    def test_libro_con_datos_y_docker_sin_sistema(self):
        self.con.execute("INSERT OR REPLACE INTO user_data (user_id, data, updated_at) VALUES (901, ?, 1)",
                         (json.dumps({"entries": [{}] * 250}),))
        self.con.commit()
        self.assertEqual(self.run_batch(901, "a@t.local", ["app_opened"], mode="modo_docker"),
                         ["app_opened", "modo_docker", "cuenta_activa_dia", "libro_hasta_1000"])

    def test_hitos_solo_la_primera_vez_de_cada_cuenta(self):
        self.assertEqual(self.run_batch(901, "a@t.local", ["hito_primer_asiento"] * 2),
                         ["hito_primer_asiento"])
        self.assertEqual(self.run_batch(901, "a@t.local", ["hito_primer_asiento"],
                                        now=DAY + 90 * 86400), [])
        self.assertEqual(self.run_batch(902, "b@t.local", ["hito_primer_asiento"]),
                         ["hito_primer_asiento"])

    def test_pwa_una_vez_al_dia_y_nunca_en_escritorio(self):
        self.assertEqual(self.run_batch(901, "a@t.local", ["pwa_instalada"] * 2),
                         ["pwa_instalada"])
        self.assertEqual(self.run_batch(902, "b@t.local", ["pwa_instalada"]), [])
        self.assertEqual(self.run_batch(901, "a@t.local", ["pwa_instalada"],
                                        now=DAY + 86400 + 5, mode="modo_escritorio"), [])

    def test_idioma_uno_al_dia_por_cuenta(self):
        """2.15.0: el primero del día de cada cuenta, también la demo."""
        self.assertEqual(self.run_batch(901, "a@t.local", ["idioma_de", "idioma_de"]),
                         ["idioma_de"])
        # Cambiar de idioma el mismo día no suma otro.
        self.assertEqual(self.run_batch(901, "a@t.local", ["idioma_ja"]), [])
        self.assertEqual(self.run_batch(902, "b@t.local", ["idioma_ja"]), ["idioma_ja"])
        self.assertEqual(self.run_batch(903, "demo@neverred.local", ["idioma_es"]),
                         ["idioma_es"])
        self.assertEqual(self.run_batch(901, "a@t.local", ["idioma_ja"],
                                        now=DAY + 86400 + 5), ["idioma_ja"])
        self.assertNotIn("idioma_de", telemetry.SERVER_EVENTS)


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(_tmp.name + suffix)
            except OSError:
                pass
