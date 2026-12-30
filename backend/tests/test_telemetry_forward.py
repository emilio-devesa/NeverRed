#!/usr/bin/env python3
"""Tests del forward de telemetría (solo stdlib).

Uso desde la raíz del repo:
    python3 backend/tests/test_telemetry_forward.py
"""
import http.client
import io
import itertools
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
import unittest.mock
import urllib.request
import urllib.error
import uuid

_tmpdir = tempfile.mkdtemp()
_sink = tempfile.NamedTemporaryFile(suffix=".db", delete=False, dir=_tmpdir)
_sink.close()
os.environ["NEVERRED_SINK_DB"] = _sink.name
os.environ["NEVERRED_SINK_TOKEN"] = "tok-secreto-test"
os.environ["NEVERRED_RATE_MAX"] = "1000"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import telemetry_common as _tc  # noqa: E402
import telemetry_forward  # noqa: E402
import telemetry_relay as relay  # noqa: E402
import telemetry_sink as sink  # noqa: E402


def tearDownModule():
    shutil.rmtree(_tmpdir, ignore_errors=True)


def sink_call(port, path, payload=None, token="tok-secreto-test"):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path), method="POST" if payload is not None else "GET",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
        except Exception:
            body = {}
        return e.code, body


def form_body(fields, boundary="----neverredtest"):
    """(cuerpo, tipo) de un formulario multipart como el del panel."""
    body = b"".join(b"--%s\r\nContent-Disposition: form-data; name=\"%s\"%s\r\n\r\n%s\r\n" % (
        boundary.encode(), name.encode(),
        b"; filename=\"copia.json\"\r\nContent-Type: application/json" if name == "backup" else b"",
        value if isinstance(value, bytes) else value.encode()) for name, value in fields)
    return body + b"--%s--\r\n" % boundary.encode(), "multipart/form-data; boundary=" + boundary


def non_loopback_ip():
    """IP local no loopback, o None si el entorno no tiene una."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # TEST-NET-1; no envía tráfico
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return None if ip.startswith("127.") else ip


class ForwardCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sink.init_db()
        from http.server import ThreadingHTTPServer
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        time.sleep(0.3)

    def test_forward_loop_pasa_key_dir(self):
        calls = []

        class Cfg:
            sink = "http://127.0.0.1:1"

        class Con:
            def close(self):
                pass

        def fake_forward(con, iid, version, cfg, key_dir, force=False):
            calls.append(key_dir)
            raise KeyboardInterrupt  # corta el bucle infinito sin simular un fallo

        orig_sleep, orig_forward = telemetry_forward.time.sleep, telemetry_forward.forward_once
        telemetry_forward.time.sleep = lambda _: None
        telemetry_forward.forward_once = fake_forward
        try:
            with self.assertRaises(KeyboardInterrupt):
                telemetry_forward.forward_loop(
                    lambda: Con(), lambda: "iid", "2.6.8", lambda: Cfg(),
                    lambda: "/tmp/keydir")
        finally:
            telemetry_forward.time.sleep = orig_sleep
            telemetry_forward.forward_once = orig_forward
        self.assertEqual(calls, ["/tmp/keydir"])

    def test_sink_auth_y_allowlist(self):
        st, _ = sink_call(self.port, "/api/telemetry-ingest",
                          {"install_id": "x" * 16, "aggregates": []}, token="malo")
        self.assertEqual(st, 401)
        # Fuera del catálogo con nombre bien formado (app más nueva): el lote
        # se acepta pero no se guarda nada; mal formado, se rechaza.
        st, body = sink_call(self.port, "/api/telemetry-ingest",
                             {"install_id": "x" * 16,
                              "aggregates": [{"event": "euros", "date": "2026-01-01",
                                              "hour": "10", "count": 1}]})
        self.assertEqual((st, body.get("stored")), (200, 0))
        con = sink.db()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM sink_batches WHERE event = 'euros'")
                         .fetchone()[0], 0)
        con.close()
        st, _ = sink_call(self.port, "/api/telemetry-ingest",
                          {"install_id": "x" * 16,
                           "aggregates": [{"event": "1.234,56 €", "date": "2026-01-01",
                                           "hour": "10", "count": 1}]})
        self.assertEqual(st, 400)
        st, _ = sink_call(self.port, "/api/telemetry-ingest",
                          {"install_id": "x" * 16,
                           "aggregates": [{"event": "vista_diario",
                                           "date": "2026-01-01",
                                           "hour": "99", "count": 1}]})
        self.assertEqual(st, 400)

    def test_plataformas_del_monitor(self):
        """D-65: la app nativa envía `iOS` y `macOS`."""
        for name in ("iOS", "macOS", "Linux", "Windows"):
            self.assertEqual(sink._norm_platform(name), name)
        for name in ("ios", "Android", "", None):
            self.assertEqual(sink._norm_platform(name), "desconocida")

    def test_install_id_lista_blanca(self):
        """S-03: el install_id solo admite el alfabeto que genera la App."""
        base = {"aggregates": [{"event": "vista_diario", "date": "2026-12-01",
                                "hour": "10", "count": 1}]}
        for bad in ("corto", "con espacio", "linea\nnueva", "nulo\x00x",
                    "a1b2c3d4e5f60718\n", "a1b2c3d4e5f60718\r\n",
                    "<script>alert(1)</script>", "á" * 16):
            self.assertIsNotNone(
                _tc.validate_payload(dict(base, install_id=bad)), repr(bad))
            self.assertIsNotNone(
                _tc.validate_enroll({"install_id": bad,
                                     "pubkey": "ssh-ed25519 " + "A" * 40}), repr(bad))
        good = "a1b2c3d4e5f60718"
        self.assertIsNone(_tc.validate_payload(dict(base, install_id=good)))
        self.assertIsNone(_tc.validate_enroll(
            {"install_id": good, "pubkey": "ssh-ed25519 " + "A" * 40}))

    def test_dashboard(self):
        sink_call(self.port, "/api/telemetry-ingest",
                  {"install_id": "d" * 16, "version": "t", "platform": "macOS",
                   "aggregates": [{"event": "vista_diario", "date": "2026-09-29",
                                   "hour": "10", "count": 3}]})
        import urllib.request
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/" % self.port) as r:
            html = r.read().decode()
        for needle in ("instalaciones activas", "pico en un día", "pico en una hora",
                       "fallos medios por envío", "Funciones más empleadas",
                       "Versiones", "Plataformas", "<svg"):
            self.assertIn(needle, html)

    def test_dashboard_fichas_colapsables_y_version(self):
        """Fase 1 de 2.9.1: fichas nativas abiertas y versión del monitor en la cabecera."""
        import urllib.request
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/" % self.port) as r:
            html = r.read().decode()
        for title in ("Funciones más empleadas", "Versiones", "Plataformas"):
            self.assertIn("<summary><span class=chev aria-hidden=true>▸</span>"
                          "<h2>%s</h2>" % title, html)
        self.assertGreaterEqual(html.count("<details class=block open>"), 3)
        hero = html[html.index("<section class=hero>"):html.index("</section>")]
        self.assertIn("<p class='badge upd", hero)
        # Un único campo oculto por formulario (el token va una sola vez).
        form = html[html.index("<form class=importform"):]
        form = form[:form.index("</form>")]
        self.assertEqual(form.count("name=csrf"), 1)
        self.assertNotIn("value='<input", html)

    def test_orden_pares_y_parametros(self):
        pairs = [("b", 2), ("a", 5), ("c", 1)]
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "name", "asc")],
                         ["a", "b", "c"])
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "name", "desc")],
                         ["c", "b", "a"])
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "count", "desc")],
                         ["a", "b", "c"])
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "count", "asc")],
                         ["c", "b", "a"])
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "pct", "desc")],
                         ["a", "b", "c"])
        default = ("count", "desc")
        self.assertEqual(sink._sort_state({}, "sort_x", sink._RANK_SORTS, default),
                         default)
        self.assertEqual(
            sink._sort_state({"sort_x": ["otro:desc"]}, "sort_x",
                             sink._RANK_SORTS, default), default)
        self.assertEqual(
            sink._sort_state({"sort_x": ["name:desc"]}, "sort_x",
                             sink._RANK_SORTS, default), ("name", "desc"))
        self.assertEqual(
            sink._sort_state({"sort_x": ["count"]}, "sort_x",
                             sink._RANK_SORTS, default), ("count", "desc"))

    def test_dashboard_ordena_versiones(self):
        """Orden por nombre/total y barras relativas al máximo real."""
        import re
        import urllib.request
        iid = "sortvers-0001"
        con = sink.db()
        try:
            con.execute(
                "INSERT OR REPLACE INTO sink_batches (install_id, day, hour,"
                " event, count, version, platform, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (iid, "2099-01-01", "00", "vista_inicio", 1, "sort-aaa",
                 "macOS", 1))
            con.execute(
                "INSERT OR REPLACE INTO sink_batches (install_id, day, hour,"
                " event, count, version, platform, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (iid, "2099-01-01", "00", "vista_diario", 9, "sort-zzz",
                 "macOS", 1))
            con.commit()

            def rows_for(query):
                # Las fechas de prueba (2099) quedan fuera de los 30 días por
                # defecto: el orden se comprueba con todo el historial.
                sep = "&" if query else "?"
                with urllib.request.urlopen(
                        "http://127.0.0.1:%d/%s%speriodo=todo" % (self.port, query, sep)) as r:
                    html = r.read().decode()
                block = html[html.index("<h2>Versiones</h2>"):]
                block = block[:block.index("</details>")]
                return html, block[block.index("<div class=ranking>"):]

            _, rows_default = rows_for("")
            color_default = re.search(
                r"<span class=name>sort-aaa</span><span class=bar>"
                r"<i class=(s[1-8]|so) style='width:[0-9.]+%'",
                rows_default).group(1)

            html, rows = rows_for("?sort_version=name:asc")
            self.assertLess(rows.index("sort-aaa"), rows.index("sort-zzz"))
            match = re.search(
                r"<span class=name>sort-aaa</span><span class=bar>"
                r"<i class=(s[1-8]|so) style='width:([0-9.]+)%'", rows)
            self.assertIsNotNone(match)
            self.assertEqual(match.group(2), "11.1")
            # La fila reordenada conserva el color que tenía por defecto.
            self.assertEqual(match.group(1), color_default)
            self.assertIn("aria-current=true", html)
            self.assertIn("sort_version=count%3Adesc", html)

            _, rows = rows_for("?sort_version=count:desc")
            self.assertLess(rows.index("sort-zzz"), rows.index("sort-aaa"))

            # Un valor inválido no rompe ni se refleja: cae al orden por total.
            html, rows = rows_for("?sort_version=otro:desc")
            self.assertLess(rows.index("sort-zzz"), rows.index("sort-aaa"))
            self.assertNotIn("otro:desc", html)
        finally:
            con.execute("DELETE FROM sink_batches WHERE install_id = ?", (iid,))
            con.commit()
            con.close()

    @staticmethod
    def _backup(iid, status="approved"):
        """Copia mínima y válida con un lote, una identidad y unas stats."""
        return {
            "format": sink.EXPORT_FORMAT,
            "format_version": sink.EXPORT_FORMAT_VERSION,
            "monitor_version": "1.1.2",
            "exported_at": "2026-12-14T00:00:00Z",
            "counts": {"batches": 1, "identities": 1, "stats": 1},
            "batches": [{"install_id": iid, "day": "2099-03-01", "hour": "09",
                         "event": "vista_inicio", "count": 4,
                         "version": "2.9.0", "platform": "macOS",
                         "updated_at": 10}],
            "identities": [{"install_id": iid, "pubkey": "", "status": status,
                            "first_seen": 5, "updated_at": 10}],
            "stats": [{"install_id": iid, "total_sends": 4, "total_fails": 0,
                       "version": "2.9.0", "updated_at": 10}],
        }

    def _post_raw(self, path, body, ctype, headers=None):
        """POST sin seguir redirecciones: devuelve (estado, cabeceras, cuerpo)."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("POST", path, body=body,
                     headers=dict({"Content-Type": ctype}, **(headers or {})))
        r = conn.getresponse()
        data = r.read()
        result = (r.status, dict(r.getheaders()), data)
        conn.close()
        return result

    @staticmethod
    def _stage(raw, size=None):
        """Lo que lee el monitor de una copia: {lista: filas}. No la aplica."""
        raw = raw if isinstance(raw, bytes) else json.dumps(raw).encode()
        size = size or len(raw) or 1
        con = sink.db()
        try:
            sink.stage_import(con, [raw[i:i + size] for i in range(0, len(raw), size)])
            return {key: [tuple(r) for r in con.execute("SELECT * FROM new_" + key)]
                    for key in sink.BACKUP}
        finally:
            con.close()

    def test_clean_import_valida(self):
        """El fichero se valida entero antes de escribir una sola fila."""
        ok = self._backup("validacion-0001")

        def falla(payload, needle):
            with self.assertRaises(ValueError) as ctx:
                self._stage(payload)
            self.assertIn(needle, str(ctx.exception))

        falla([], "objeto JSON")
        falla({"format": "otro", "format_version": 1}, "Formato")
        bad = dict(ok, format_version=99)
        falla(bad, "Versión de formato")
        bad = dict(ok, format_version=True)
        falla(bad, "Versión de formato")
        bad = dict(ok, batches=None)
        falla(bad, "Falta la lista batches")
        bad = dict(ok, counts={"batches": 2, "identities": 1, "stats": 1})
        falla(bad, "contadores")

        for field, value, needle in (
                ("install_id", "corto", "install_id inválido"),
                ("count", True, "count"),
                ("count", -1, "count"),
                ("count", 10 ** 7, "count"),
                ("event", "evento_inventado", "Evento no catalogado"),
                ("day", "2099-3-1", "Fecha inválida"),
                ("hour", "24", "Hora inválida"),
                ("updated_at", 10 ** 12, "updated_at")):
            row = dict(ok["batches"][0])
            row[field] = value
            falla(dict(ok, batches=[row]), needle)

        row = dict(ok["identities"][0], status="banneado")
        falla(dict(ok, identities=[row]), "Estado inválido")
        row = dict(ok["identities"][0], install_id="mal id")
        falla(dict(ok, identities=[row]), "install_id inválido")
        row = dict(ok["stats"][0], total_sends=-1)
        falla(dict(ok, stats=[row]), "total_sends")
        for name in ("format", "format_version", "batches", "identities", "stats"):
            falla({k: v for k, v in ok.items() if k != name},
                  {"format": "Formato", "format_version": "Versión de formato"}.get(
                      name, "Falta la lista " + name))
        # El orden de los campos no importa: se comprueba igual si va al final.
        falla(dict(sorted(dict(ok, format="otro").items(), reverse=True)), "Formato")

        # Una identidad aprobada en el fichero entra igualmente pendiente.
        data = self._stage(dict(ok, identities=[
            dict(ok["identities"][0], status="approved")]))
        self.assertEqual(data["identities"][0][2], "pending")

    def test_import_lee_igual_por_trozos_de_cualquier_tamano(self):
        ok = self._backup("trozos-0001")
        ok["batches"][0]["version"] = "2.9.0 ñ€🙂"
        ok["batches"].append(dict(ok["batches"][0], hour="10", count=123456))
        ok["counts"]["batches"] = 2
        ok["campo_futuro"] = 12345  # fuera de las listas también se puede cortar un número
        for raw in (json.dumps(ok, ensure_ascii=False, indent=1).encode(),
                    b"\xef\xbb\xbf" + json.dumps(ok, separators=(",", ":")).encode(),
                    b" \n" + json.dumps(dict(sorted(ok.items(), reverse=True))).encode() + b"\n\t "):
            whole = self._stage(raw)
            self.assertEqual([r[4] for r in whole["batches"]], [4, 123456])
            self.assertEqual(whole["batches"][0][5], "2.9.0 ñ€🙂")
            for size in (1, 2, 3, 7, 64, 1000):
                self.assertEqual(self._stage(raw, size), whole, size)

    def test_import_rechaza_lo_que_no_es_una_copia_entera(self):
        ok = json.dumps(self._backup("cortada-0001")).encode()
        for end in range(len(ok)):  # cortada por cualquier sitio
            with self.assertRaises(ValueError, msg=end):
                self._stage(ok[:end], 50)
        for raw in (ok + b"{}", ok + b"x", b"[" * 100000, b'{"batches":' + b"[" * 100000,
                    b'{"format":"' + b"a" * 100000 + b'"}', b"\xff\xfe" + ok,
                    ok[:-1] + b',"stats":[]}', ok[:-1] + b',"format":"neverred-sink"}',
                    ok[:-1] + b",}", ok.replace(b'"stats": [{', b'"stats": [,{'),
                    ok.replace(b'"counts": {', b'"counts": 5, "otro": {')):
            with self.assertRaises(ValueError, msg=raw[:40]):
                self._stage(raw, 5000)
        # Una fila que no acaba se rechaza sin leer todo lo que falta.
        used = []
        endless = (used.append(1) or b"a" * 1000 for _ in range(5000))
        con = sink.db()
        try:
            with self.assertRaises(ValueError):
                sink.stage_import(con, itertools.chain([b'{"batches":[{"version":"'], endless))
        finally:
            con.close()
        self.assertLess(len(used), 100)

    def test_import_json_anade_y_no_sobrescribe(self):
        iid = "importado-0001"
        prev = "importado-prev-0002"
        token = sink.csrf_issue()
        con = sink.db()
        try:
            con.execute(
                "INSERT OR REPLACE INTO sink_identities (install_id, pubkey,"
                " status, first_seen, updated_at) VALUES (?,?,?,?,?)",
                (prev, "", "approved", 1, 1))
            con.commit()
        finally:
            con.close()
        try:
            payload = self._backup(iid)
            payload["identities"].append(
                dict(payload["identities"][0], install_id=prev,
                     status="approved"))
            payload["counts"]["identities"] = 2
            body = json.dumps(payload).encode()
            st, headers, raw = self._post_raw(
                "/api/sink-import", body, "application/json",
                {"X-CSRF-Token": token})
            self.assertEqual(st, 200)
            out = json.loads(raw.decode())
            self.assertTrue(out["ok"])
            self.assertEqual(out["inserted"],
                             {"batches": 1, "identities": 1, "stats": 1})
            self.assertEqual(out["skipped"],
                             {"batches": 0, "identities": 1, "stats": 0})
            self.assertEqual(headers.get("Cache-Control"), "no-store")

            con = sink.db()
            try:
                status = con.execute(
                    "SELECT status FROM sink_identities WHERE install_id = ?",
                    (iid,)).fetchone()[0]
                self.assertEqual(status, "pending")
                self.assertEqual(con.execute(
                    "SELECT status FROM sink_identities WHERE install_id = ?",
                    (prev,)).fetchone()[0], "approved")
                self.assertEqual(con.execute(
                    "SELECT count FROM sink_batches WHERE install_id = ?",
                    (iid,)).fetchone()[0], 4)
            finally:
                con.close()

            # Repetir la misma copia no duplica nada ni cambia estados.
            st, _, raw = self._post_raw("/api/sink-import", body,
                                        "application/json",
                                        {"X-CSRF-Token": token})
            self.assertEqual(st, 200)
            out = json.loads(raw.decode())
            self.assertEqual(out["inserted"],
                             {"batches": 0, "identities": 0, "stats": 0})
            self.assertEqual(out["skipped"],
                             {"batches": 1, "identities": 2, "stats": 1})
            con = sink.db()
            try:
                self.assertEqual(con.execute(
                    "SELECT status FROM sink_identities WHERE install_id = ?",
                    (prev,)).fetchone()[0], "approved")
            finally:
                con.close()
        finally:
            con = sink.db()
            try:
                for table in ("sink_batches", "sink_identities", "sink_stats"):
                    con.execute("DELETE FROM %s WHERE install_id IN (?,?)"
                                % table, (iid, prev))
                con.commit()
            finally:
                con.close()

    def test_import_atomico_revierte(self):
        """Si una fila falla a mitad, la transacción entera se deshace."""
        iid = "importado-atom-0006"
        con = sink.db()
        try:
            sink.stage_import(con, [json.dumps(self._backup(iid)).encode()])
            con.execute("INSERT INTO new_stats VALUES ('mala', NULL, 0, '', 1)")  # la última tabla
            con.commit()
            with self.assertRaises(sqlite3.IntegrityError):
                sink.apply_import(con)
            for table in ("sink_batches", "sink_identities", "sink_stats"):
                self.assertIsNone(con.execute(
                    "SELECT 1 FROM %s WHERE install_id = ?" % table,
                    (iid,)).fetchone(), table)
            self.assertFalse(con.in_transaction)
        finally:
            con.close()

    def test_panel_escapa_version_importada(self):
        """Una versión con etiquetas entra como dato y sale escapada."""
        iid = "importado-xss-0007"
        token = sink.csrf_issue()
        payload = {
            "format": sink.EXPORT_FORMAT,
            "format_version": sink.EXPORT_FORMAT_VERSION,
            "counts": {"batches": 1, "identities": 0, "stats": 0},
            "batches": [{"install_id": iid, "day": "2099-05-01", "hour": "08",
                         "event": "vista_inicio", "count": 1,
                         "version": "<img src=x>", "platform": "macOS",
                         "updated_at": 1}],
            "identities": [],
            "stats": [],
        }
        try:
            st, _, _ = self._post_raw("/api/sink-import",
                                      json.dumps(payload).encode(),
                                      "application/json",
                                      {"X-CSRF-Token": token})
            self.assertEqual(st, 200)
            import urllib.request
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % self.port) as r:
                html = r.read().decode()
            self.assertNotIn("<img src=x>", html)
            self.assertIn("&lt;img src=x&gt;", html)
        finally:
            con = sink.db()
            try:
                con.execute("DELETE FROM sink_batches WHERE install_id = ?",
                            (iid,))
                con.commit()
            finally:
                con.close()

    def test_import_formulario_multipart_y_textarea(self):
        """La ficha acepta fichero o pegado y redirige con el resumen."""
        iid = "importado-form-0003"
        token = sink.csrf_issue()
        boundary = "----neverredtest"
        payload = json.dumps(self._backup(iid)).encode()
        body = (
            ("--%s\r\nContent-Disposition: form-data; name=\"csrf\"\r\n\r\n"
             "%s\r\n" % (boundary, token)).encode()
            + ("--%s\r\nContent-Disposition: form-data; name=\"backup\";"
               " filename=\"copia.json\"\r\nContent-Type: application/json"
               "\r\n\r\n" % boundary).encode()
            + payload + ("\r\n--%s--\r\n" % boundary).encode())
        try:
            st, headers, _ = self._post_raw(
                "/api/sink-import", body,
                "multipart/form-data; boundary=" + boundary)
            self.assertEqual(st, 303)
            location = headers.get("Location") or ""
            self.assertIn("imported=1", location)
            self.assertIn("bi=1", location)
            self.assertIn("ii=1", location)

            import urllib.parse
            import urllib.request
            with urllib.request.urlopen("http://127.0.0.1:%d%s"
                                        % (self.port, location)) as r:
                html = r.read().decode()
            self.assertIn("Importación completada: 1 lotes nuevos", html)
            self.assertIn("pendientes", html)

            # El pegado usa un formulario urlencoded con el campo payload.
            iid2 = "importado-form-0004"
            body = ("csrf=%s&payload=%s"
                    % (token, urllib.parse.quote(
                        json.dumps(self._backup(iid2))))).encode()
            st, headers, _ = self._post_raw(
                "/api/sink-import", body,
                "application/x-www-form-urlencoded")
            self.assertEqual(st, 303)
            self.assertIn("bi=1", headers.get("Location") or "")
        finally:
            con = sink.db()
            try:
                for table in ("sink_batches", "sink_identities", "sink_stats"):
                    con.execute("DELETE FROM %s WHERE install_id IN (?,?)"
                                % table, (iid, "importado-form-0004"))
                con.commit()
            finally:
                con.close()

    def test_import_defensas(self):
        body = json.dumps(self._backup("importado-def-0005")).encode()
        token = sink.csrf_issue()

        st, _, _ = self._post_raw("/api/sink-import", body,
                                  "application/json")
        self.assertEqual(st, 403)
        st, _, raw = self._post_raw("/api/sink-import", body,
                                    "application/json",
                                    {"X-CSRF-Token": "inventado"})
        self.assertEqual(st, 403)
        self.assertIn("CSRF", json.loads(raw.decode())["error"])

        st, _, _ = self._post_raw("/api/sink-import", body,
                                  "application/json",
                                  {"X-CSRF-Token": token,
                                   "Host": "pagina-del-atacante.example"})
        self.assertEqual(st, 403)
        st, _, _ = self._post_raw("/api/sink-import", body,
                                  "application/json",
                                  {"X-CSRF-Token": token,
                                   "Origin": "http://evil.example"})
        self.assertEqual(st, 403)

        st, _, _ = self._post_raw("/api/sink-import", b"basura",
                                  "multipart/form-data; boundary=x",
                                  {"X-CSRF-Token": token})
        self.assertEqual(st, 400)
        for ctype in ("multipart/form-data\r\nX: y", "multipart/form-data; boundary=otro",
                      "multipart/form-data; boundary=ñ"):
            with self.assertRaises(ValueError):
                list(sink.multipart_fields(io.BytesIO(b"x"), ctype))
        st, _, _ = self._post_raw("/api/sink-import", b"{no json",
                                  "application/json",
                                  {"X-CSRF-Token": token})
        self.assertEqual(st, 400)
        st, _, _ = self._post_raw("/api/sink-import", body, "text/plain",
                                  {"X-CSRF-Token": token})
        self.assertEqual(st, 415)
        # Lo que se pega va en memoria: sigue teniendo tope.
        with unittest.mock.patch.object(sink, "IMPORT_PASTE_MAX", 100):
            st, _, raw = self._post_raw(
                "/api/sink-import", b"payload=" + b"a" * 200,
                "application/x-www-form-urlencoded", {"X-CSRF-Token": token})
        self.assertEqual(st, 400)
        self.assertIn("envía el fichero", raw.decode())

        # Una fila inválida no deja nada escrito (validación antes del commit).
        bad = self._backup("importado-def-0005")
        bad["batches"][0]["day"] = "ayer"
        st, _, raw = self._post_raw("/api/sink-import",
                                    json.dumps(bad).encode(),
                                    "application/json",
                                    {"X-CSRF-Token": token})
        self.assertEqual(st, 400)
        self.assertIn("Fecha inválida", json.loads(raw.decode())["error"])
        con = sink.db()
        try:
            self.assertIsNone(con.execute(
                "SELECT 1 FROM sink_batches WHERE install_id = ?",
                ("importado-def-0005",)).fetchone())
        finally:
            con.close()

    def test_import_del_formulario_explica_lo_que_falla(self):
        """Quien usa el panel ve una página con el motivo, no un JSON ni la conexión cortada."""
        token = sink.csrf_issue()
        good = json.dumps(self._backup("importado-aviso-0008")).encode()
        for fields, status, text in (
                ([("csrf", token), ("backup", b"{}")], 400, "Formato de copia no reconocido."),
                ([("csrf", token), ("backup", good[:-9])], 400, "o está incompleto."),
                ([("csrf", token), ("backup", b""), ("payload", b"")], 400, "Falta el fichero"),
                ([("csrf", "caducado"), ("backup", good)], 403, "Token CSRF inválido o caducado"),
                ([("backup", good)], 403, "Token CSRF inválido o caducado")):
            st, headers, raw = self._post_raw("/api/sink-import", *form_body(fields))
            self.assertEqual((st, headers["Content-Type"]), (status, "text/html; charset=utf-8"))
            self.assertIn(text, raw.decode())
            self.assertIn("<a href='/'>Volver al panel</a>", raw.decode())
        with unittest.mock.patch.object(sink.shutil, "disk_usage",
                                        return_value=unittest.mock.Mock(free=0)):
            st, _, raw = self._post_raw("/api/sink-import",
                                        *form_body([("csrf", token), ("backup", good * 2000)]))
        self.assertEqual(st, 507)
        self.assertIn("No queda sitio en el disco", raw.decode())

    def test_multipart_por_trozos_y_en_cualquier_orden(self):
        """El separador puede caer entre dos lecturas, y `curl -F` manda los campos en su orden."""
        value = b"{\r\n--otro\r\n\r\n------neverred\r\n}"
        body, ctype = form_body([("backup", value), ("payload", b""), ("csrf", "abc")])
        for size in (1, 2, 5, 7, 64, 4096):
            with unittest.mock.patch.object(sink, "CHUNK", size):
                f = io.BytesIO(body)
                found = {name: body[a:b] for name, a, b in sink.multipart_fields(f, ctype)}
                self.assertEqual(found, {"backup": value, "payload": b"", "csrf": b"abc"}, size)
                token, chunks = sink.open_import(f, "multipart/form-data", ctype)
                self.assertEqual((token, b"".join(chunks)), ("abc", value))
        # Cortado, el token se encuentra si ya ha llegado; el formulario, no vale.
        body, ctype = form_body([("csrf", "abc"), ("backup", value)])
        self.assertEqual(sink.form_token(io.BytesIO(body[:-60]), ctype), "abc")
        with self.assertRaises(ValueError):
            sink.open_import(io.BytesIO(body[:-60]), "multipart/form-data", ctype)

    def test_tarta_conserva_orden_y_colores(self):
        """La tarta y la leyenda mantienen el orden descendente original."""
        pairs = [("b", 2), ("a", 5)]
        svg = sink.pie_svg(pairs)
        self.assertLess(svg.index("b: 2"), svg.index("a: 5"))
        self.assertLess(svg.index("class=s1"), svg.index("class=s2"))
        # Ordenar las filas no reconstruye la tarta ni cambia sus colores.
        ordenado = sink._sorted_pairs(pairs, "name", "asc")
        self.assertEqual([p[0] for p in ordenado], ["a", "b"])

    def test_export_vacio(self):
        """El formato también es válido sin ninguna fila."""
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        try:
            con.execute(
                "CREATE TABLE sink_batches (install_id TEXT, day TEXT, hour TEXT,"
                " event TEXT, count INTEGER, version TEXT, platform TEXT,"
                " updated_at INTEGER)")
            con.execute(
                "CREATE TABLE sink_identities (install_id TEXT, pubkey TEXT,"
                " status TEXT, first_seen INTEGER, updated_at INTEGER)")
            con.execute(
                "CREATE TABLE sink_stats (install_id TEXT, total_sends INTEGER,"
                " total_fails INTEGER, version TEXT, updated_at INTEGER)")
            out = io.BytesIO()
            sink.write_backup(con, out)
            payload = json.loads(out.getvalue())
        finally:
            con.close()
        self.assertEqual(payload["format"], sink.EXPORT_FORMAT)
        self.assertEqual(payload["format_version"], 1)
        # Sin actualizador instalado junto al módulo, la versión va a null.
        self.assertIn("monitor_version", payload)
        self.assertIsNone(payload["monitor_version"])
        self.assertNotIn("panel_version", payload)
        self.assertEqual(payload["counts"],
                         {"batches": 0, "identities": 0, "stats": 0})
        self.assertEqual((payload["batches"], payload["identities"],
                          payload["stats"]), ([], [], []))

    def test_export_json_y_defensas(self):
        import re
        import urllib.request
        iid = "export-0001"
        con = sink.db()
        try:
            con.execute(
                "INSERT OR REPLACE INTO sink_batches (install_id, day, hour,"
                " event, count, version, platform, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (iid, "2099-02-01", "10", "vista_inicio", 2, "2.9.0",
                 "macOS", 1))
            con.execute(
                "INSERT OR REPLACE INTO sink_identities (install_id, pubkey,"
                " status, first_seen, updated_at) VALUES (?,?,?,?,?)",
                (iid, "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest", "approved",
                 1, 1))
            con.execute(
                "INSERT OR REPLACE INTO sink_stats (install_id, total_sends,"
                " total_fails, version, updated_at) VALUES (?,?,?,?,?)",
                (iid, 7, 1, "2.9.0", 1))
            con.commit()

            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/sink-export" % self.port) as r:
                raw = r.read()
                headers = r.headers
            payload = json.loads(raw.decode())
            self.assertEqual(headers.get("Content-Type"),
                             "application/json; charset=utf-8")
            self.assertRegex(headers.get("Content-Disposition", ""),
                             r'attachment; filename="neverred-sink-'
                             r'\d{8}-\d{6}\.json"')
            self.assertEqual(headers.get("Cache-Control"), "no-store")
            self.assertEqual(payload["counts"]["batches"],
                             len(payload["batches"]))
            self.assertEqual(payload["counts"]["identities"],
                             len(payload["identities"]))
            self.assertEqual(payload["counts"]["stats"], len(payload["stats"]))
            self.assertTrue(any(b["install_id"] == iid
                                for b in payload["batches"]))
            self.assertTrue(any(i["install_id"] == iid
                                for i in payload["identities"]))
            self.assertNotIn(b"tok-secreto-test", raw)
            keys = [(b["install_id"], b["day"], b["hour"], b["event"])
                    for b in payload["batches"]]
            self.assertEqual(keys, sorted(keys))

            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % self.port) as r:
                html = r.read().decode()
                self.assertEqual(r.headers.get("Cache-Control"), "no-store")
            self.assertIn("/api/sink-export", html)
            self.assertIn("Descargar copia (JSON)", html)

            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/sink-export" % self.port,
                headers={"Origin": "http://127.0.0.1:%d" % self.port})
            with urllib.request.urlopen(req) as r:
                self.assertEqual(r.status, 200)

            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/sink-export" % self.port,
                headers={"Origin": "http://evil.example"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code, 403)

            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            conn.request("GET", "/api/sink-export",
                         headers={"Host": "pagina-del-atacante.example"})
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 403)
            conn.close()
        finally:
            con.execute("DELETE FROM sink_batches WHERE install_id = ?", (iid,))
            con.execute("DELETE FROM sink_identities WHERE install_id = ?", (iid,))
            con.execute("DELETE FROM sink_stats WHERE install_id = ?", (iid,))
            con.commit()
            con.close()

    def test_dashboard_ordena_instalaciones(self):
        import urllib.request
        con = sink.db()
        ids = ("sortinst-a-0001", "sortinst-z-0002")
        try:
            for i, iid in enumerate(ids):
                con.execute(
                    "INSERT OR REPLACE INTO sink_identities (install_id, pubkey,"
                    " status, first_seen, updated_at) VALUES (?,?,?,?,?)",
                    (iid, "", "approved", 1, 100 + i))
            con.commit()
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/?sort_install=name:asc" % self.port) as r:
                html = r.read().decode()
            block = html[html.index("<h2>Instalaciones"):]
            block = block[:block.index("</details>")]
            rows = block[block.index("<table class=installs>"):]
            self.assertLess(rows.index(ids[0][:12]), rows.index(ids[1][:12]))
            # Las cuatro fichas de datos (funciones, versiones, plataformas e
            # instalaciones) van en <details> abiertos.
            self.assertGreaterEqual(html.count("<details class=block open>"), 4)
            self.assertIn("<summary><span class=chev aria-hidden=true>▸</span>"
                          "<h2>Instalaciones (", html)
        finally:
            con.executemany("DELETE FROM sink_identities WHERE install_id = ?",
                            [(iid,) for iid in ids])
            con.commit()
            con.close()

    def test_dashboard_limita_instalaciones(self):
        """R-02: el panel no carga un número ilimitado de instalaciones."""
        iid_old = "dashcap-oldest-0001"
        iid_new = "dashcap-newest-0105"
        con = sink.db()
        before = con.execute("SELECT COUNT(*) FROM sink_identities").fetchone()[0]
        try:
            con.execute(
                "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
                " first_seen, updated_at) VALUES (?,?,?,?,?)",
                (iid_old, "", "approved", 1, 1))
            for i in range(104):
                con.execute(
                    "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
                    " first_seen, updated_at) VALUES (?,?,?,?,?)",
                    ("dashcap-%04d" % i, "", "approved", 1, 100 + i))
            con.execute(
                "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
                " first_seen, updated_at) VALUES (?,?,?,?,?)",
                (iid_new, "", "approved", 1, int(time.time()) + 100000))
            con.commit()
            import urllib.request
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % self.port) as r:
                html = r.read().decode()
            self.assertIn("Instalaciones (%d)" % (before + 106), html)
            self.assertIn("Mostrando las 100 más recientes.", html)
            self.assertIn(iid_new[:12], html)
            self.assertNotIn(iid_old[:12], html)
        finally:
            con.execute("DELETE FROM sink_identities WHERE install_id LIKE 'dashcap-%'")
            con.commit()
            con.close()

    def test_dashboard_escapa_html_y_atributos(self):
        self.assertEqual(sink._esc("a'b\"c<&"),
                         "a&#x27;b&quot;c&lt;&amp;")
        iid = "x' onmouseover='alert(1)"
        version = '<img src=x onerror=alert(1)>'
        con = sink.db()
        con.execute(
            "INSERT OR REPLACE INTO sink_batches (install_id, day, hour, event, count,"
            " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (iid, "2026-10-20", "10", "vista_diario", 1, version, "macOS",
             int(time.time())))
        con.execute(
            "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
            " first_seen, updated_at) VALUES (?,?,?,?,?)",
            (iid, "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest", "pending",
             int(time.time()), int(time.time())))
        con.commit()
        con.close()
        import urllib.request
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/" % self.port) as r:
            html = r.read().decode()
        self.assertNotIn(version, html)
        self.assertNotIn(iid, html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertIn("x&#x27; onmouseover=&#x27;alert(1)", html)

    def test_init_db_conserva_horas(self):
        """D-02: un segundo init_db no debe colapsar el detalle horario."""
        iid = "d02-" + uuid.uuid4().hex
        con = sink.db()
        con.execute(
            "INSERT INTO sink_batches (install_id, day, hour, event, count,"
            " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (iid, "2026-12-01", "09", "app_opened", 5, "2.7.0", "macOS", 1))
        con.execute(
            "INSERT INTO sink_batches (install_id, day, hour, event, count,"
            " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (iid, "2026-12-01", "10", "app_opened", 7, "2.7.0", "macOS", 1))
        con.commit()
        con.close()
        sink.init_db()  # segundo arranque: no debe re-migrar
        con = sink.db()
        try:
            rows = con.execute(
                "SELECT hour, count FROM sink_batches WHERE install_id = ?"
                " ORDER BY hour", (iid,)).fetchall()
        finally:
            con.execute("DELETE FROM sink_batches WHERE install_id = ?", (iid,))
            con.commit()
            con.close()
        self.assertEqual([(r["hour"], r["count"]) for r in rows],
                         [("09", 5), ("10", 7)])

    def test_loopback_addr(self):
        self.assertTrue(sink._tc.is_loopback_addr("127.0.0.1"))
        self.assertTrue(sink._tc.is_loopback_addr("127.0.0.2"))
        self.assertTrue(sink._tc.is_loopback_addr("::1"))
        self.assertTrue(sink._tc.is_loopback_addr("::ffff:127.0.0.1"))
        self.assertFalse(sink._tc.is_loopback_addr("10.0.0.1"))
        self.assertFalse(sink._tc.is_loopback_addr("172.20.10.13"))
        self.assertFalse(sink._tc.is_loopback_addr(""))
        self.assertFalse(sink._tc.is_loopback_addr("no-es-ip"))

    def test_get_rechaza_cliente_de_red(self):
        """S-01: con Host loopback, un cliente de red tampoco puede leer."""
        ip = non_loopback_ip()
        if not ip:
            self.skipTest("sin IP no loopback disponible")
        from http.server import ThreadingHTTPServer
        srv = ThreadingHTTPServer(("0.0.0.0", 0), sink.Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        time.sleep(0.2)
        try:
            # Loopback: el dashboard responde.
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/", headers={"Host": "127.0.0.1:%d" % port})
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 200)
            conn.close()
            # Cliente de red con Host loopback: se rechaza.
            conn = http.client.HTTPConnection(ip, port, timeout=5)
            conn.request("GET", "/", headers={"Host": "127.0.0.1:%d" % port})
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 403)
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()


class CopiaGrandeCase(unittest.TestCase):
    """D-154: la copia no tiene tope (había uno de 8 MB) ni se carga en memoria."""
    ROWS = 50_000

    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        cls.first, cls.other = (os.path.join(_tmpdir, n) for n in ("primero.db", "otro.db"))
        with unittest.mock.patch.object(sink, "DB_PATH", cls.first):
            sink.init_db()
            con = sink.db()
            con.executemany("INSERT INTO sink_batches VALUES (?,'2099-06-01','10','vista_inicio',"
                            "?,'2.22.0','macOS',?)",
                            (("grande-%09d" % i, i % 9 + 1, i) for i in range(cls.ROWS)))
            con.commit()
            con.close()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.use(self.first)

    def use(self, path):
        patch = unittest.mock.patch.object(sink, "DB_PATH", path)
        patch.start()
        self.addCleanup(patch.stop)

    def request(self, method, path, body=None, ctype="application/json", **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=30)
        try:
            conn.request(method, path, body, dict({"Content-Type": ctype}, **headers))
            r = conn.getresponse()
            return r.status, r.read()
        finally:
            conn.close()

    def totals(self):
        con = sink.db()
        try:
            return tuple(con.execute("SELECT COUNT(*), SUM(count), SUM(updated_at),"
                                     " COUNT(DISTINCT install_id) FROM sink_batches").fetchone())
        finally:
            con.close()

    def test_exportada_e_importada_en_un_monitor_vacio(self):
        st, copy = self.request("GET", "/api/sink-export")
        self.assertEqual((st, json.loads(copy)["counts"]["batches"]), (200, self.ROWS))
        self.assertGreater(len(copy), 8 * 1024 * 1024)
        before = self.totals()
        self.use(self.other)
        sink.init_db()
        token = json.loads(self.request("GET", "/api/sink-csrf")[1])["csrf"]
        # Sin un token válido se responde igual, pero no se guarda en el disco.
        kept = []
        receive = sink.Handler._receive

        def spy(handler, length, out):
            kept.append(length if out else 0)
            return receive(handler, length, out)
        with unittest.mock.patch.object(sink.Handler, "_receive", spy):
            st, page = self.request("POST", "/api/sink-import",
                                    *form_body([("csrf", "caducado"), ("backup", copy)]))
        self.assertEqual((st, sum(kept)), (403, sink.CHUNK))
        self.assertIn("caducado", page.decode())
        self.assertEqual(self.totals()[0], 0)
        st, _ = self.request("POST", "/api/sink-import",
                             *form_body([("csrf", token), ("backup", copy)]))
        self.assertEqual((st, self.totals()), (303, before))
        st, raw = self.request("POST", "/api/sink-import", copy, **{"X-CSRF-Token": token})
        self.assertEqual((st, json.loads(raw)["skipped"]["batches"]), (200, self.ROWS))
        self.assertEqual(self.totals(), before)

    def test_no_se_carga_en_memoria(self):
        con = sink.db()
        with tempfile.TemporaryFile() as f:
            tracemalloc.start()
            try:
                sink.write_backup(con, f)
                sink.stage_import(con, sink._chunks(f, 0, f.tell()))
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
                con.close()
            self.assertGreater(f.seek(0, os.SEEK_END), 8 * 1024 * 1024)
        self.assertLess(peak, 4 * 1024 * 1024)


class RelayCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sink.init_db()
        from http.server import ThreadingHTTPServer
        cls.sink_srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        threading.Thread(target=cls.sink_srv.serve_forever, daemon=True).start()
        cls.relay_srv = relay.RelayServer(("127.0.0.1", 0), relay.RelayHandler,
                                          "http://127.0.0.1:%d" % cls.sink_srv.server_address[1])
        threading.Thread(target=cls.relay_srv.serve_forever, daemon=True).start()
        time.sleep(0.3)

    def _relay(self, payload, token="tok-secreto-test"):
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/telemetry-ingest" % self.relay_srv.server_address[1],
            data=json.dumps(payload).encode(), method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read().decode() or "{}")
            except Exception:
                body = {}
            return e.code, body

    def test_relay_ok_y_auth(self):
        st, body = self._relay({"install_id": "r" * 16, "version": "t",
                                "aggregates": [{"event": "vista_diario",
                                                "date": "2026-09-29", "count": 2}]})
        self.assertEqual(st, 200)
        self.assertEqual(body.get("stored"), 1)
        st, _ = self._relay({"install_id": "r" * 16, "version": "t",
                             "aggregates": [{"event": "vista_diario",
                                             "date": "2026-09-29", "count": 2}]},
                            token="malo")
        self.assertEqual(st, 401)  # el sink manda; el relay no abre nada
        st, _ = self._relay({"install_id": "r" * 16, "version": "t",
                             "aggregates": [{"event": "Euros €",
                                             "date": "2026-09-29", "count": 1}]})
        self.assertEqual(st, 400)

    def test_relay_sink_caido(self):
        sink_local = self.relay_srv.sink_local
        self.relay_srv.sink_local = "http://127.0.0.1:1"  # ahí no escucha nadie
        try:
            st, body = self._relay({"install_id": "r" * 16, "version": "t",
                                    "aggregates": [{"event": "vista_diario",
                                                    "date": "2026-09-29",
                                                    "count": 1}]})
            self.assertEqual(st, 502)  # la beta reintentará con backoff
        finally:
            self.relay_srv.sink_local = sink_local


class RelayIpCase(unittest.TestCase):
    """S-02: X-Forwarded-For solo se acepta del proxy local (funnel)."""

    class Req:
        def __init__(self, addr, xff=None):
            self.client_address = (addr, 1234)
            self.headers = {"X-Forwarded-For": xff} if xff else {}

    def test_xff_solo_desde_loopback(self):
        self.assertEqual(relay.client_ip(self.Req("127.0.0.1", "203.0.113.9")),
                         "203.0.113.9")
        self.assertEqual(relay.client_ip(self.Req("::ffff:127.0.0.1", "203.0.113.7")),
                         "203.0.113.7")
        # Un cliente de red no puede falsificar su IP para evadir el límite.
        self.assertEqual(relay.client_ip(self.Req("192.168.1.20", "203.0.113.9")),
                         "192.168.1.20")
        self.assertEqual(relay.client_ip(self.Req("::1")), "::1")


class RelayCountryCase(unittest.TestCase):
    """2.15.0: relay_ingest solo añade el país si es un código de dos letras."""

    def sent_headers(self, **kw):
        seen = {}

        class Resp:
            status = 200

            def read(self):
                return b"{}"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=None):
            seen.update({k.lower(): v for k, v in req.header_items()})
            return Resp()
        with unittest.mock.patch.object(urllib.request, "urlopen", fake):
            telemetry_forward.relay_ingest(b"{}", "Bearer x", "http://127.0.0.1:1", **kw)
        return seen

    def test_cabecera_de_pais(self):
        name = _tc.COUNTRY_HEADER.lower()
        self.assertEqual(self.sent_headers(country="ES").get(name), "ES")
        for bad in (None, "es", "ESP", "E\n", 7):
            self.assertNotIn(name, self.sent_headers(country=bad), bad)
        self.assertNotIn(name, self.sent_headers())


if __name__ == "__main__":
    unittest.main(verbosity=2)
