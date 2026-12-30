#!/usr/bin/env python3
"""Snapshots de datos (P-F2): disparadores, retención, restauración y borrado.

Uso desde la raíz del repo:
    python3 backend/tests/test_snapshots.py
"""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
import urllib.request

# BD temporal ANTES de importar el servidor (lee el entorno al importar)
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["NEVERRED_DB"] = _tmp.name

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import accounts  # noqa: E402
import config  # noqa: E402
import routes_data  # noqa: E402
import server  # noqa: E402
import ratelimit  # noqa: E402


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(_tmp.name + suffix)
        except OSError:
            pass


def call(port, path, method="GET", payload=None, token=None, headers=None):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path), method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", "Bearer " + token)
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, dict(r.headers), json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
        except Exception:
            body = {}
        return e.code, dict(e.headers), body


def mkuser(port, tag):
    st, _, data = call(port, "/api/register", "POST",
                       {"name": tag, "email": "%s@t.local" % tag,
                        "password": "secreta123"})
    assert st == 201, (st, data)
    return data["token"]


def data_with(desc):
    return {
        "accounts": [{"id": "a1", "code": "572", "name": "Banco", "type": "Activo"}],
        "entries": [{"id": "e1", "date": "2026-01-15", "desc": desc,
                     "lines": [{"accountId": "a1", "debit": 100, "credit": 0},
                               {"accountId": "a1", "debit": 0, "credit": 100}]}],
        "seq": 2, "currency": "EUR",
    }


def db_rows(sql, args=()):
    con = sqlite3.connect(os.environ["NEVERRED_DB"])
    con.row_factory = sqlite3.Row
    rows = con.execute(sql, args).fetchall()
    con.close()
    return rows


class SnapshotsCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.srv = server.Server(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()
        time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        ratelimit._rate.clear()

    # -- utilidades --
    def put(self, token, data, etag=None):
        headers = {}
        if etag:
            headers["If-Match"] = etag
        return call(self.port, "/api/data", "PUT", data, token, headers)

    def snapshots(self, token):
        st, _, body = call(self.port, "/api/data/snapshots", token=token)
        self.assertEqual(st, 200)
        return body["snapshots"]

    def etag(self, token):
        st, headers, _ = call(self.port, "/api/data", "GET", token=token)
        self.assertEqual(st, 200)
        return headers.get("ETag")

    # -- esquema --
    def test_esquema_aditivo_e_idempotente(self):
        server.init_db()  # segunda ejecución: no falla ni duplica
        tables = {r[0] for r in db_rows(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("data_snapshots", tables)
        indexes = {r[0] for r in db_rows(
            "SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertIn("idx_snapshots_user", indexes)

    def test_estado_vacio_no_genera_copia(self):
        token = mkuser(self.port, "vacio")
        st, _, _ = self.put(token, {"accounts": [], "entries": [], "seq": 1})
        self.assertEqual(st, 200)
        self.assertEqual(self.snapshots(token), [])

    # -- disparadores --
    def test_copia_automatica_y_cadencia(self):
        token = mkuser(self.port, "auto")
        self.assertEqual(self.put(token, data_with("uno"))[0], 200)
        self.assertEqual(self.put(token, data_with("dos"))[0], 200)
        snaps = self.snapshots(token)
        self.assertEqual(len(snaps), 1)
        self.assertEqual(snaps[0]["reason"], "auto")

        # Dentro de la hora no se crea otra copia.
        self.assertEqual(self.put(token, data_with("tres"))[0], 200)
        self.assertEqual(len(self.snapshots(token)), 1)

        # Pasada la hora sí, y guarda el estado inmediatamente anterior.
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        con.execute("UPDATE data_snapshots SET created_at = created_at - ?",
                    (server.SNAPSHOT_INTERVAL + 60,))
        con.commit()
        con.close()
        self.assertEqual(self.put(token, data_with("cuatro"))[0], 200)
        snaps = self.snapshots(token)
        self.assertEqual(len(snaps), 2)
        newest_id = snaps[0]["id"]
        st, _, old = call(self.port,
                          "/api/data/snapshots/%d/download" % newest_id,
                          token=token)
        self.assertEqual(st, 200)
        self.assertEqual(old["entries"][0]["desc"], "tres")

    def test_importacion_copia_antes_del_put(self):
        token = mkuser(self.port, "importa")
        self.put(token, data_with("base"))
        self.put(token, data_with("dentro"))
        self.assertEqual(len(self.snapshots(token)), 1)  # reciente: no hay otra

        # Así importa la app: primero la copia explícita y después el PUT.
        st, _, body = call(self.port, "/api/data/snapshots", "POST",
                           {"reason": "import"}, token=token)
        self.assertEqual(st, 200, body)
        self.assertTrue(body["created"])
        self.assertEqual(self.put(token, data_with("importado"))[0], 200)
        snaps = self.snapshots(token)
        self.assertEqual(len(snaps), 2)
        self.assertEqual(snaps[0]["reason"], "import")
        st, _, old = call(self.port,
                          "/api/data/snapshots/%d/download" % snaps[0]["id"],
                          token=token)
        self.assertEqual(st, 200)
        self.assertEqual(old["entries"][0]["desc"], "dentro")

    def test_put_en_conflicto_no_deja_copia(self):
        token = mkuser(self.port, "conflicto")
        self.put(token, data_with("uno"))
        st, _, _ = self.put(token, data_with("dos"), etag="etag-que-no-existe")
        self.assertEqual(st, 409)
        self.assertEqual(self.snapshots(token), [])
        st, _, body = call(self.port, "/api/data", token=token)
        self.assertEqual(st, 200)
        self.assertEqual(body["data"]["entries"][0]["desc"], "uno")

    # -- restauración --
    def test_restaurar_con_etag_nuevo(self):
        token = mkuser(self.port, "restaura")
        self.put(token, data_with("uno"))
        self.put(token, data_with("dos"))          # snapshot de "uno"
        snaps = self.snapshots(token)
        self.assertEqual(len(snaps), 1)
        snap_id = snaps[0]["id"]
        old_etag = self.etag(token)
        st, headers, body = call(
            self.port, "/api/data/snapshots/%d/restore" % snap_id, "POST",
            token=token, headers={"If-Match": old_etag})
        self.assertEqual(st, 200, body)
        new_etag = body["etag"]
        self.assertNotEqual(new_etag, old_etag)
        self.assertEqual(headers.get("ETag"), new_etag)

        st, headers2, current = call(self.port, "/api/data", token=token)
        self.assertEqual(headers2.get("ETag"), new_etag)
        self.assertEqual(current["data"]["entries"][0]["desc"], "uno")
        # Restaurar guarda el estado anterior como copia de seguridad.
        self.assertEqual(self.snapshots(token)[0]["reason"], "restore")
        audit = db_rows("SELECT action FROM audit_log WHERE action = 'snapshot_restore'")
        self.assertTrue(audit)

        # Un If-Match viejo ya no puede restaurar ni deja copias a medias.
        before = len(self.snapshots(token))
        st, _, body = call(
            self.port, "/api/data/snapshots/%d/restore" % snap_id, "POST",
            token=token, headers={"If-Match": old_etag})
        self.assertEqual(st, 409)
        self.assertEqual(body["etag"], new_etag)
        self.assertEqual(len(self.snapshots(token)), before)

    def test_restaurar_exige_if_match(self):
        token = mkuser(self.port, "sinmatch")
        self.put(token, data_with("uno"))
        self.put(token, data_with("dos"))
        snap_id = self.snapshots(token)[0]["id"]
        st, _, _ = call(self.port, "/api/data/snapshots/%d/restore" % snap_id,
                        "POST", token=token)
        self.assertEqual(st, 428)

    def test_restaurar_repara_lo_que_antes_se_aceptaba(self):
        """Una copia de la 2.9.2 que hoy no pasaría la validación (D-63)."""
        token = mkuser(self.port, "antigua")
        self.put(token, data_with("uno"))
        self.put(token, data_with("dos"))
        snap_id = self.snapshots(token)[0]["id"]
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        blob = json.loads(con.execute(
            "SELECT data FROM data_snapshots WHERE id = ?", (snap_id,)).fetchone()[0])
        del blob["entries"][0]["desc"]
        blob["recurring"] = [{"desc": "Alquiler", "day": True,
                              "lines": blob["entries"][0]["lines"]}]
        blob["budgets"] = {"no-existe": 500}
        con.execute("UPDATE data_snapshots SET data = ? WHERE id = ?",
                    (json.dumps(blob), snap_id))
        con.commit()
        uid = con.execute("SELECT user_id FROM data_snapshots WHERE id = ?",
                          (snap_id,)).fetchone()[0]
        con.row_factory = sqlite3.Row
        self.assertEqual(server._last_valid_snapshot(con, uid)["id"], snap_id)
        con.close()
        st, _, body = call(
            self.port, "/api/data/snapshots/%d/restore" % snap_id, "POST",
            token=token, headers={"If-Match": self.etag(token)})
        self.assertEqual(st, 200, body)
        _, _, current = call(self.port, "/api/data", token=token)
        data = current["data"]
        self.assertEqual(data["entries"][0]["desc"], "Sin descripción")
        self.assertEqual(data["recurring"][0]["id"], "plantilla-1")
        self.assertIs(type(data["recurring"][0]["day"]), int)
        self.assertEqual(data["budgets"], {})
        self.assertEqual(self.put(token, data)[0], 200)

    def test_restaurar_no_escribe_si_la_copia_es_invalida(self):
        token = mkuser(self.port, "corrupta")
        self.put(token, data_with("buena"))
        self.put(token, data_with("actual"))
        snap_id = self.snapshots(token)[0]["id"]
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        con.execute("UPDATE data_snapshots SET data = ? WHERE id = ?",
                    ('{"accounts": [], "entries": [], "schema_version": 2}', snap_id))
        con.commit()
        con.close()
        st, _, _ = call(self.port, "/api/data/snapshots/%d/restore" % snap_id,
                        "POST", token=token, headers={"If-Match": self.etag(token)})
        self.assertEqual(st, 500)
        st, _, body = call(self.port, "/api/data", token=token)
        self.assertEqual(body["data"]["entries"][0]["desc"], "actual")

    def test_restaurar_copia_ilegible_no_cambia_nada(self):
        token = mkuser(self.port, "ilegible")
        self.put(token, data_with("uno"))
        self.put(token, data_with("dos"))
        snap_id = self.snapshots(token)[0]["id"]
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        con.execute("UPDATE data_snapshots SET data = 'no-json' WHERE id = ?", (snap_id,))
        con.commit()
        con.close()
        st, _, _ = call(self.port, "/api/data/snapshots/%d/restore" % snap_id,
                        "POST", token=token, headers={"If-Match": self.etag(token)})
        self.assertEqual(st, 500)
        st, _, body = call(self.port, "/api/data", token=token)
        self.assertEqual(body["data"]["entries"][0]["desc"], "dos")

    # -- aislamiento y descarga --
    def test_aislamiento_entre_usuarios(self):
        a = mkuser(self.port, "aisla_a")
        b = mkuser(self.port, "aisla_b")
        self.put(a, data_with("uno"))
        self.put(a, data_with("dos"))
        snap_a = self.snapshots(a)[0]["id"]
        self.assertEqual(self.snapshots(b), [])
        st, _, _ = call(self.port, "/api/data/snapshots/%d/restore" % snap_a,
                        "POST", token=b, headers={"If-Match": self.etag(b)})
        self.assertEqual(st, 404)
        st, _, _ = call(self.port, "/api/data/snapshots/%d/download" % snap_a,
                        token=b)
        self.assertEqual(st, 404)

    def test_descarga_en_decimales(self):
        token = mkuser(self.port, "descarga")
        self.put(token, data_with("uno"))
        self.put(token, data_with("dos"))
        snap_id = self.snapshots(token)[0]["id"]
        st, headers, body = call(
            self.port, "/api/data/snapshots/%d/download" % snap_id, token=token)
        self.assertEqual(st, 200)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        self.assertEqual(body["schema_version"], 2)
        self.assertEqual(body["amount_unit"], "decimal")
        self.assertEqual(body["entries"][0]["lines"][0]["debit"], 100)

    def test_metadatos_sin_blob(self):
        token = mkuser(self.port, "metadatos")
        self.put(token, data_with("uno"))
        self.put(token, data_with("dos"))
        snaps = self.snapshots(token)
        self.assertEqual(len(snaps), 1)
        self.assertEqual(set(snaps[0]), {"id", "created_at", "reason", "size"})
        self.assertGreater(snaps[0]["size"], 0)

    def test_copia_explicita(self):
        token = mkuser(self.port, "explicita")
        self.put(token, data_with("base"))
        st, _, body = call(self.port, "/api/data/snapshots", "POST",
                           {"reason": "import"}, token=token)
        self.assertEqual(st, 200, body)
        self.assertTrue(body["created"])
        self.assertEqual(len(self.snapshots(token)), 1)
        st, _, _ = call(self.port, "/api/data/snapshots", "POST",
                        {"reason": "otro"}, token=token)
        self.assertEqual(st, 400)

    # -- retención --
    def sweep(self):
        con = server.db()
        try:
            return accounts.sweep_snapshots(con)
        finally:
            con.close()

    def test_retencion_por_usuario(self):
        token = mkuser(self.port, "retencion")
        self.put(token, data_with("base"))
        with unittest.mock.patch.object(routes_data, "SNAPSHOT_KEEP", 3):
            for i in range(6):
                st, _, _ = call(self.port, "/api/data/snapshots", "POST",
                                {"reason": "import"}, token=token)
                self.assertEqual(st, 200)
            snaps = self.snapshots(token)
            self.assertEqual(len(snaps), 3)

    def test_tope_de_bytes_por_usuario(self):
        token = mkuser(self.port, "bytes")
        self.put(token, data_with("base"))
        with unittest.mock.patch.object(routes_data, "SNAPSHOT_BYTES", 600):
            for _ in range(6):
                call(self.port, "/api/data/snapshots", "POST",
                     {"reason": "import"}, token=token)
            snaps = self.snapshots(token)
            self.assertTrue(snaps, "el snapshot más reciente se conserva")
            total = sum(s["size"] for s in snaps)
            # O cabe todo en el tope o queda solo la copia más reciente.
            self.assertTrue(total <= 600 or total == snaps[0]["size"])

    def test_tope_global(self):
        a = mkuser(self.port, "global_a")
        b = mkuser(self.port, "global_b")
        self.put(a, data_with("uno"))
        self.put(b, data_with("uno"))
        with unittest.mock.patch.object(config, "SNAPSHOT_TOTAL_BYTES", 600):
            for _ in range(3):
                call(self.port, "/api/data/snapshots", "POST",
                     {"reason": "import"}, token=a)
                call(self.port, "/api/data/snapshots", "POST",
                     {"reason": "import"}, token=b)
            # Guardar no mide el historial de los demás: espera a la limpieza (D-102).
            self.assertEqual((len(self.snapshots(a)), len(self.snapshots(b))), (3, 3))
            self.sweep()
            total = db_rows(
                "SELECT COALESCE(SUM(length(data)), 0) FROM data_snapshots")[0][0]
            per_user = db_rows(
                "SELECT COUNT(*) FROM data_snapshots GROUP BY user_id")
            # O se respeta el tope global o queda solo la copia más reciente
            # de cada usuario (S-41).
            self.assertTrue(total <= 600 or all(n == 1 for (n,) in per_user))
            self.assertTrue(self.snapshots(a) and self.snapshots(b))

    def test_tope_global_no_borra_a_los_demas(self):
        """S-41: una cuenta que llenaba el tope borraba el historial ajeno."""
        a = mkuser(self.port, "global_grande")
        b = mkuser(self.port, "global_pequeno")
        self.put(b, data_with("uno"))
        call(self.port, "/api/data/snapshots", "POST", {"reason": "import"}, token=b)
        self.put(a, data_with("x" * 400))
        for _ in range(6):
            call(self.port, "/api/data/snapshots", "POST",
                 {"reason": "import"}, token=a)
        call(self.port, "/api/data/snapshots", "POST", {"reason": "import"}, token=b)
        newest = [s["id"] for s in self.snapshots(a)]
        total = db_rows("SELECT SUM(length(CAST(data AS BLOB))) FROM data_snapshots")[0][0]
        for limit in (0, total):  # sin tope, y con sitio de sobra
            with unittest.mock.patch.object(config, "SNAPSHOT_TOTAL_BYTES", limit):
                self.assertEqual(self.sweep(), 0)
        with unittest.mock.patch.object(config, "SNAPSHOT_TOTAL_BYTES", total - 1):
            self.assertEqual(self.sweep(), 1)
        # Recorta primero a quien más ocupa, por su copia más antigua.
        self.assertEqual(len(self.snapshots(b)), 2)
        self.assertEqual([s["id"] for s in self.snapshots(a)], newest[:-1])

    # -- borrado --
    def test_borrado_total_purga_snapshots(self):
        token = mkuser(self.port, "wipe")
        self.put(token, data_with("uno"))
        self.put(token, data_with("dos"))
        self.assertTrue(self.snapshots(token))
        uid = db_rows("SELECT id FROM users WHERE email = ?", ("wipe@t.local",))[0][0]
        # D-85: sin la contraseña no se borra nada.
        for bad in (None, {"current": "otra-clave"}):
            st, _, _ = call(self.port, "/api/data", "DELETE", bad, token=token)
            self.assertIn(st, (400, 403))
        self.assertEqual(call(self.port, "/api/data", token=token)[2]["data"]["entries"][0]["desc"], "dos")
        st, _, body = call(self.port, "/api/data", "DELETE",
                           {"current": "secreta123"}, token=token)
        self.assertEqual(st, 200)
        self.assertEqual(body["etag"], server.etag_of({}))
        st, _, data = call(self.port, "/api/data", token=token)
        self.assertEqual(data["data"], {})
        self.assertEqual(db_rows(
            "SELECT COUNT(*) FROM user_data WHERE user_id = ?", (uid,))[0][0], 0)
        # Queda una sola versión, con lo borrado, y se puede restaurar.
        snaps = self.snapshots(token)
        self.assertEqual([s["reason"] for s in snaps], ["wipe"])
        self.assertEqual(db_rows(
            "SELECT COUNT(*) FROM data_snapshots WHERE user_id = ?", (uid,))[0][0], 1)
        st, _, _ = call(self.port, "/api/data/snapshots/%d/restore" % snaps[0]["id"],
                        "POST", token=token, headers={"If-Match": self.etag(token)})
        self.assertEqual(st, 200)
        self.assertEqual(call(self.port, "/api/data", token=token)[2]["data"]["entries"][0]["desc"], "dos")
        self.assertTrue(db_rows(
            "SELECT 1 FROM audit_log WHERE action = 'wipe'"))

    def test_lo_borrado_no_vuelve_desde_otro_equipo(self):
        """D-97: un equipo que aún tiene la versión anterior a «Borrar todo»
        recibe un conflicto; antes su guardado volvía a crear el libro."""
        token = mkuser(self.port, "resucita")
        old = self.put(token, data_with("uno"))[1]["ETag"]
        st, _, _ = call(self.port, "/api/data", "DELETE",
                        {"current": "secreta123"}, token=token)
        self.assertEqual(st, 200)
        st, headers, body = self.put(token, data_with("uno"), etag=old)
        self.assertEqual(st, 409)
        self.assertEqual((body["server"], body["etag"]), ({}, server.etag_of({})))
        self.assertEqual(headers["ETag"], server.etag_of({}))
        self.assertEqual(call(self.port, "/api/data", token=token)[2]["data"], {})
        # Quien parte del libro vacío sí puede empezar otro.
        self.assertEqual(self.put(token, data_with("nuevo"), etag=body["etag"])[0], 200)

    def test_copia_antes_de_resolver_un_conflicto(self):
        """D-98: se guarda lo que se va a pisar aunque ya haya copia esa hora."""
        token = mkuser(self.port, "conserva")
        for text in ("uno", "dos", "tres"):
            self.put(token, data_with(text))
        st, _, body = call(self.port, "/api/data/snapshots", "POST",
                           {"reason": "conflict"}, token=token)
        self.assertEqual(st, 200)
        self.assertIn("snapshot", body)
        snaps = self.snapshots(token)
        self.assertEqual([s["reason"] for s in snaps], ["conflict", "auto"])
        _, _, kept = call(self.port, "/api/data/snapshots/%d/download" % snaps[0]["id"],
                          token=token)
        self.assertEqual(kept["entries"][0]["desc"], "tres")

    def test_lo_que_se_descarta_tambien_va_al_historial(self):
        """D-103: al recargar, la copia que se pierde solo está en el navegador."""
        token = mkuser(self.port, "descarta")
        self.put(token, data_with("servidor"))
        before = call(self.port, "/api/data", token=token)[2]

        def keep(data, **extra):
            return call(self.port, "/api/data/snapshots", "POST",
                        dict({"reason": "conflict", "data": data}, **extra), token=token)
        self.assertEqual(keep(data_with("navegador"))[0], 200)
        snaps = self.snapshots(token)
        self.assertEqual([s["reason"] for s in snaps], ["conflict"])
        kept = call(self.port, "/api/data/snapshots/%d/download" % snaps[0]["id"], token=token)[2]
        self.assertEqual(kept["entries"][0]["desc"], "navegador")
        self.assertEqual(call(self.port, "/api/data", token=token)[2], before)
        # Se restaura como cualquier otra versión.
        st, _, _ = call(self.port, "/api/data/snapshots/%d/restore" % snaps[0]["id"],
                        "POST", token=token, headers={"If-Match": self.etag(token)})
        self.assertEqual(st, 200)
        self.assertEqual(call(self.port, "/api/data", token=token)[2]["data"]["entries"][0]["desc"], "navegador")
        # Las mismas reglas que al guardar; lo rechazado no deja copia.
        total = len(self.snapshots(token))
        wrong = data_with("descuadrado")
        wrong["entries"][0]["lines"][0]["debit"] = 1.999
        for bad in (wrong, [], None, "x", {"accounts": 3}):
            st, _, body = keep(bad)
            self.assertEqual((st, bool(body.get("error"))), (400, True), bad)
        with unittest.mock.patch.object(routes_data.config, "USER_MAX_BYTES", 300):
            st, _, body = keep(data_with("x" * 900))
            self.assertEqual((st, body["code"]), (413, "quota"))
        self.assertEqual(len(self.snapshots(token)), total)
        # Un libro vacío no merece copia.
        self.assertIs(keep({"accounts": [], "entries": []})[2]["created"], False)

    def test_borrado_de_cuenta_purga_snapshots(self):
        token = mkuser(self.port, "cuenta")
        self.put(token, data_with("uno"))
        self.put(token, data_with("dos"))
        self.assertTrue(self.snapshots(token))
        uid = db_rows("SELECT id FROM users WHERE email = ?", ("cuenta@t.local",))[0][0]
        st, _, _ = call(self.port, "/api/account", "DELETE",
                        {"current": "secreta123"}, token=token)
        self.assertEqual(st, 200)
        self.assertEqual(db_rows(
            "SELECT COUNT(*) FROM data_snapshots WHERE user_id = ?", (uid,))[0][0], 0)
        self.assertEqual(db_rows(
            "SELECT COUNT(*) FROM user_data WHERE user_id = ?", (uid,))[0][0], 0)

    # -- datos ilegibles (D-37): nunca se presentan como una cuenta vacía --
    def _damage(self, tag, snapshots=1):
        token = mkuser(self.port, tag)
        for i in range(snapshots + 1):
            st, headers, _ = call(self.port, "/api/data", "PUT",
                                  data_with("v%d" % i), token)
            self.assertEqual(st, 200)
            if i < snapshots:
                call(self.port, "/api/data/snapshots", "POST",
                     {"reason": "import"}, token)
        uid = db_rows("SELECT id FROM users WHERE email = ?",
                      ("%s@t.local" % tag,))[0]["id"]
        raw = db_rows("SELECT data FROM user_data WHERE user_id = ?", (uid,))[0]["data"]
        self._write(uid, raw[:40])
        return token, uid, raw[:40]

    def _write(self, uid, raw):
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        con.execute("UPDATE user_data SET data = ? WHERE user_id = ?", (raw, uid))
        con.commit()
        con.close()

    def _stored(self, uid):
        return db_rows("SELECT data FROM user_data WHERE user_id = ?", (uid,))[0]["data"]

    def test_ilegible_se_explica_y_no_se_sobrescribe(self):
        token, uid, raw = self._damage("dan1")
        for broken in (raw, "", "[]", "null", '{"schema_version": 9}'):
            self._write(uid, broken)
            st, headers, body = call(self.port, "/api/data", token=token)
            self.assertEqual((st, body["code"]), (500, "data_unreadable"), broken)
            self.assertNotIn("data", body)
            self.assertTrue(body["snapshot"]["id"])
            for extra in ({}, {"If-Match": headers["ETag"]}):
                st, _, body = call(self.port, "/api/data", "PUT",
                                   data_with("pisar"), token, extra)
                self.assertEqual((st, body["code"]), (500, "data_unreadable"))
            self.assertEqual(self._stored(uid), broken)

    def test_restaurar_conserva_el_original(self):
        token, uid, raw = self._damage("dan2")
        st, headers, body = call(self.port, "/api/data", token=token)
        path = "/api/data/snapshots/%d/restore" % body["snapshot"]["id"]
        st, _, _ = call(self.port, path, "POST", {}, token, {"If-Match": "otro"})
        self.assertEqual(st, 409)
        st, _, _ = call(self.port, path, "POST", {}, token,
                        {"If-Match": headers["ETag"]})
        self.assertEqual(st, 200)
        st, _, body = call(self.port, "/api/data", token=token)
        self.assertEqual(body["data"]["entries"][0]["desc"], "v0")
        kept = db_rows("SELECT data FROM data_snapshots WHERE user_id = ?"
                       " AND reason = 'damaged'", (uid,))
        self.assertEqual([r["data"] for r in kept], [raw])

    def test_sin_version_valida_no_se_ofrece_ninguna(self):
        token, uid, raw = self._damage("dan3", snapshots=0)
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        con.execute("DELETE FROM data_snapshots WHERE user_id = ?", (uid,))
        con.commit()
        con.close()
        st, _, body = call(self.port, "/api/data", token=token)
        self.assertEqual(st, 500)
        self.assertIsNone(body["snapshot"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
