#!/usr/bin/env python3
"""Pruebas del actualizador del monitor (monitor_update.py).

Todo es local: un repositorio de origen en una carpeta temporal, una clave de
firma generada para la prueba, un launchctl simulado que solo anota sus
argumentos y un servidor de salud y de tablas de países en 127.0.0.1. No toca
el monitor instalado, sus LaunchAgents, GitHub ni db-ip.com.
"""
import datetime
import gzip
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import monitor_update as mu  # noqa: E402

GIT_ENV = dict(mu._git_env(), GIT_AUTHOR_NAME="Prueba", GIT_AUTHOR_EMAIL="prueba@example.invalid",
               GIT_COMMITTER_NAME="Prueba", GIT_COMMITTER_EMAIL="prueba@example.invalid")

FAKE_LAUNCHCTL = """import sys
with open(%r, "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
"""


class Health(BaseHTTPRequestHandler):
    status = 200
    tables = {}  # "/2026-12" -> (estado, cuerpo); las demás, 404
    asked = []

    def do_GET(self):
        status, body = type(self).status, b"ok"
        if self.path != "/":
            self.asked.append((self.path, self.headers.get("User-Agent")))
            status, body = self.tables.get(self.path, (404, b"no"))
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def table(n, country="ES"):
    """Tabla de países de `n` rangos, comprimida como la de db-ip.com."""
    return gzip.compress("".join("1.0.%d.0,1.0.%d.255,%s\n" % (i, i, country)
                                 for i in range(n)).encode())


def sh(cwd, *args):
    subprocess.run(list(args), cwd=cwd, env=GIT_ENV, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def keygen(path):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "prueba", "-f", path],
                   check=True)
    with open(path + ".pub") as f:
        return " ".join(f.read().split()[:2])


class UpdaterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = tempfile.mkdtemp()
        cls.key = os.path.join(cls.keys, "release")
        cls.pub = keygen(cls.key)
        cls.other = os.path.join(cls.keys, "otra")
        keygen(cls.other)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Health)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.health = "http://127.0.0.1:%d/" % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.keys, ignore_errors=True)

    def setUp(self):
        Health.status = 200
        Health.tables, Health.asked = {}, []
        self.tmp = tempfile.mkdtemp()
        self.origin = os.path.join(self.tmp, "origin")
        self.install = os.path.join(self.tmp, "instalado")
        self.calls = os.path.join(self.tmp, "launchctl.log")
        fake = os.path.join(self.tmp, "launchctl.py")
        with open(fake, "w") as f:
            f.write(FAKE_LAUNCHCTL % self.calls)
        os.makedirs(self.origin)
        sh(self.origin, "git", "init", "-q", "-b", mu.BRANCH)
        self.commit_version("1")
        # Instalación previa: módulos «antiguos» y una BD sintética.
        os.makedirs(self.install)
        for n in mu.MODULES:
            with open(os.path.join(self.install, n), "w") as f:
                f.write("# antiguo %s\n" % n)
        con = sqlite3.connect(os.path.join(self.install, "telemetry-sink.db"))
        con.execute("CREATE TABLE t (x)")
        con.execute("INSERT INTO t VALUES (42)")
        con.commit()
        con.close()
        self.cfg = mu.Config(install_dir=self.install, repo_url=self.origin,
                             allowed_key=self.pub, health_urls=(self.health,),
                             health_timeout=2, launchctl=[sys.executable, fake],
                             notify=False, country_url="", country_min=3)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- ayudas ----------------------------------------------------------
    def commit_version(self, v, tests_pass=True):
        b = os.path.join(self.origin, "backend")
        os.makedirs(os.path.join(b, "tests"), exist_ok=True)
        for n in mu.MODULES:
            with open(os.path.join(b, n), "w") as f:
                f.write("# versión %s de %s\n" % (v, n))
        with open(os.path.join(b, "tests", "test_ok.py"), "w") as f:
            f.write("import sys\nsys.exit(%d)\n" % (0 if tests_pass else 1))
        sh(self.origin, "git", "add", "-A")
        sh(self.origin, "git", "commit", "-q", "-m", "versión " + v)

    def tag(self, name, key=None, signed=True):
        args = ["git", "-c", "gpg.format=ssh", "-c", "user.signingkey=" + (key or self.key),
                "tag", "-m", name]
        sh(self.origin, *(args + (["-s"] if signed else []) + [name]))

    def module(self, n="telemetry_sink.py"):
        with open(os.path.join(self.install, n)) as f:
            return f.read()

    def launchctl_calls(self):
        if not os.path.exists(self.calls):
            return []
        with open(self.calls) as f:
            return f.read().splitlines()

    def version(self):
        return mu.installed_tag(self.cfg)

    # -- casos -----------------------------------------------------------
    def test_installs_signed_tag_backs_up_and_restarts(self):
        self.tag("monitor-v1.0.0")
        self.assertEqual(mu.run(self.cfg), "updated")
        self.assertEqual(self.module(), "# versión 1 de telemetry_sink.py\n")
        self.assertEqual(self.version(), "monitor-v1.0.0")
        calls = self.launchctl_calls()
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(c.startswith("kickstart -k gui/") for c in calls))
        self.assertTrue(calls[0].endswith(mu.SERVICE_LABELS[0]))
        backups = os.listdir(os.path.join(self.install, "backups"))
        self.assertEqual(len(backups), 1)
        saved = os.path.join(self.install, "backups", backups[0])
        with open(os.path.join(saved, "telemetry_sink.py")) as f:
            self.assertEqual(f.read(), "# antiguo telemetry_sink.py\n")
        con = sqlite3.connect(os.path.join(saved, "telemetry-sink.db"))
        self.assertEqual(con.execute("SELECT x FROM t").fetchone()[0], 42)
        con.close()
        # Segunda pasada: nada que hacer.
        self.assertEqual(mu.run(self.cfg), "up-to-date")
        self.assertEqual(len(self.launchctl_calls()), 2)

    def test_picks_highest_version_not_newest_tag(self):
        self.tag("monitor-v1.10.0")
        self.commit_version("2")
        self.tag("monitor-v1.9.0")
        self.assertEqual(mu.run(self.cfg), "updated")
        self.assertEqual(self.version(), "monitor-v1.10.0")
        self.assertIn("versión 1 ", self.module())

    def test_rejects_unsigned_tag(self):
        self.tag("monitor-v1.0.0", signed=False)
        self.assertEqual(mu.run(self.cfg), "rejected")
        self.assertIn("antiguo", self.module())
        self.assertEqual(self.launchctl_calls(), [])
        self.assertIsNone(self.version())

    def test_rejects_lightweight_tag(self):
        sh(self.origin, "git", "tag", "monitor-v1.0.0")
        self.assertEqual(mu.run(self.cfg), "rejected")
        self.assertIn("antiguo", self.module())

    def test_rejects_tag_signed_with_other_key(self):
        self.tag("monitor-v1.0.0", key=self.other)
        self.assertEqual(mu.run(self.cfg), "rejected")
        self.assertIn("antiguo", self.module())
        self.assertEqual(self.launchctl_calls(), [])

    def test_rejects_tag_outside_branch(self):
        sh(self.origin, "git", "switch", "-q", "-c", "otra")
        self.commit_version("x")
        self.tag("monitor-v1.0.0")
        sh(self.origin, "git", "switch", "-q", mu.BRANCH)
        self.assertEqual(mu.run(self.cfg), "rejected")
        self.assertIn("antiguo", self.module())

    def test_failing_tests_block_install_and_are_not_retried(self):
        self.commit_version("2", tests_pass=False)
        self.tag("monitor-v1.0.0")
        self.assertEqual(mu.run(self.cfg), "rejected")
        self.assertIn("antiguo", self.module())
        self.assertEqual(self.launchctl_calls(), [])
        self.assertEqual(mu.run(self.cfg), "skipped-failed")
        # La siguiente etiqueta publicada sí se intenta.
        self.commit_version("3")
        self.tag("monitor-v1.0.1")
        self.assertEqual(mu.run(self.cfg), "updated")
        self.assertEqual(self.version(), "monitor-v1.0.1")

    def test_rolls_back_when_monitor_does_not_answer(self):
        Health.status = 500
        self.tag("monitor-v1.0.0")
        self.assertEqual(mu.run(self.cfg), "rolled-back")
        self.assertEqual(self.module(), "# antiguo telemetry_sink.py\n")
        self.assertEqual(len(self.launchctl_calls()), 4)
        self.assertIsNone(self.version())
        Health.status = 200
        self.assertEqual(mu.run(self.cfg), "skipped-failed")

    def test_waits_for_a_slow_panel(self):
        """D-159: con los datos de años el panel tarda en responder, y no por eso está roto."""
        class Page:
            status = 200
            __enter__ = lambda self: self
            __exit__ = lambda self, *exc: None
        now, asked = [1000.0], []

        def urlopen(url, timeout):
            asked.append(timeout)
            now[0] += min(12, timeout)  # la página tarda 12 s
            if timeout < 12:
                raise OSError("timed out")
            return Page()
        with mock.patch.object(mu.urllib.request, "urlopen", urlopen), \
                mock.patch.object(mu.time, "monotonic", lambda: now[0]), \
                mock.patch.object(mu.time, "sleep", lambda s: now.__setitem__(0, now[0] + s)):
            self.assertTrue(mu.healthy(mu.Config(health_urls=("http://a/",), health_timeout=30)))
            self.assertEqual(asked, [30])
            # El plazo es el de siempre: si nadie responde a tiempo, se vuelve atrás.
            self.assertFalse(mu.healthy(mu.Config(health_urls=("http://a/",) * 3, health_timeout=30)))
            self.assertLessEqual(now[0] - 1012, 32)

    def test_identical_modules_only_record_version(self):
        self.tag("monitor-v1.0.0")
        for n in mu.MODULES:
            shutil.copy(os.path.join(self.origin, "backend", n), self.install)
        self.assertEqual(mu.run(self.cfg), "recorded")
        self.assertEqual(self.version(), "monitor-v1.0.0")
        self.assertEqual(self.launchctl_calls(), [])
        self.assertFalse(os.path.exists(os.path.join(self.install, "backups")))

    def test_never_downgrades(self):
        self.tag("monitor-v1.0.0")
        mu._record(self.cfg, "monitor-v2.0.0", "0" * 40)
        self.assertEqual(mu.run(self.cfg), "up-to-date")
        self.assertIn("antiguo", self.module())

    def test_moved_tag_is_refused(self):
        self.tag("monitor-v1.0.0")
        self.assertEqual(mu.run(self.cfg), "updated")
        self.commit_version("2")
        sh(self.origin, "git", "tag", "-d", "monitor-v1.0.0")
        self.tag("monitor-v1.0.0")
        self.commit_version("3")
        self.tag("monitor-v1.0.1")
        self.assertEqual(mu.run(self.cfg), "tag-moved")
        self.assertIn("versión 1 ", self.module())
        state = json.load(open(os.path.join(self.install, mu.STATE_FILE)))
        self.assertEqual(state["moved_tags"], ["monitor-v1.0.0"])
        # Sigue bloqueado mientras no se revise, aunque haya otra etiqueta firmada.
        self.assertEqual(mu.run(self.cfg), "tag-moved")
        self.assertEqual(self.version(), "monitor-v1.0.0")

    def test_unreachable_repository_changes_nothing(self):
        self.cfg.repo_url = os.path.join(self.tmp, "no-existe")
        self.assertEqual(mu.run(self.cfg), "fetch-failed")
        self.assertIn("antiguo", self.module())

    def test_check_only_reports_without_installing(self):
        self.tag("monitor-v1.0.0")
        self.assertEqual(mu.run(self.cfg, check_only=True), "available")
        self.assertIn("antiguo", self.module())
        self.assertEqual(self.launchctl_calls(), [])

    def test_keeps_last_backups_only(self):
        for i in range(mu.KEEP_BACKUPS + 2):
            os.makedirs(os.path.join(self.install, "backups", "20260101-0000%02d-x" % i))
        mu.backup(self.cfg, "monitor-v0.0.1")
        self.assertEqual(len(os.listdir(os.path.join(self.install, "backups"))),
                         mu.KEEP_BACKUPS)

    def test_concurrent_run_is_skipped(self):
        import fcntl
        with open(os.path.join(self.install, ".monitor-update.lock"), "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.assertEqual(mu.run(self.cfg), "locked")

    # -- tabla de países del relay (D-144) ---------------------------------
    def countries(self, have=None, day=(2026, 12, 29)):
        self.cfg.country_url = self.health + "%s"
        del Health.asked[:]
        return mu.renew_countries(self.cfg, have, datetime.date(*day))

    def country_file(self):
        with open(os.path.join(self.install, mu.COUNTRY_FILE), "rb") as f:
            return f.read()

    def test_country_table_is_renewed_every_month(self):
        Health.tables["/2026-12"] = (200, table(3))
        have = self.countries()
        self.assertEqual((have["month"], have["ranges"]), ("2026-12", 3))
        self.assertEqual(self.country_file(), gzip.decompress(table(3)))
        # db-ip.com rechaza el nombre que Python pone por defecto.
        self.assertEqual(len(Health.asked), 1)
        self.assertNotIn("Python", Health.asked[0][1])
        # Ya la tiene: no vuelve a pedirla en todo el mes, salvo que falte.
        self.assertEqual(self.countries(have), have)
        self.assertEqual(Health.asked, [])
        os.remove(os.path.join(self.install, mu.COUNTRY_FILE))
        self.assertEqual(self.countries(have)["month"], "2026-12")
        # El día 1 la nueva puede no haber salido: sigue la que hay, sin error.
        self.assertEqual(self.countries(have, (2027, 1, 1)), have)
        self.assertEqual([p for p, _ua in Health.asked], ["/2027-01"])
        Health.tables["/2027-01"] = (200, table(4))
        self.assertEqual(self.countries(have, (2027, 1, 1))["month"], "2027-01")
        self.assertEqual(self.country_file(), gzip.decompress(table(4)))

    def test_country_table_first_time_on_day_one(self):
        Health.tables["/2026-11"] = (200, table(3))
        self.assertEqual(self.countries(day=(2026, 12, 1))["month"], "2026-11")

    def test_bad_country_table_keeps_the_previous_one(self):
        Health.tables["/2026-12"] = (200, table(3))
        have = self.countries()
        before = self.country_file()
        day = (2027, 1, 15)
        invalid = "la tabla descargada no es válida"
        for name, answer, reason in (
                ("página web", (200, b"<html>mantenimiento</html>"), invalid),
                ("vacía", (200, b""), invalid),
                ("cortada", (200, table(200)[:-20]), invalid),
                ("sin países", (200, gzip.compress(b"a,b,c\n" * 50)), invalid),
                ("muy pocos rangos", (200, table(2)), invalid),
                ("otro alfabeto", (200, gzip.compress(b"\xff\xfe" * 50)), invalid),
                ("error del servidor", (503, b"no"), "db-ip.com ha respondido 503")):
            Health.tables["/2027-01"] = answer
            got = self.countries(have, day)
            self.assertEqual((got["month"], got["error"]["reason"]), ("2026-12", reason), name)
            self.assertEqual(self.country_file(), before, name)
        Health.tables["/2027-01"] = (200, table(200))
        with mock.patch.object(mu, "COUNTRY_MAX_CSV", 1000):  # una bomba comprimida
            self.assertEqual(self.countries(have, day)["error"]["reason"], invalid)
        with mock.patch.object(mu, "COUNTRY_MAX_GZ", 100):
            self.assertEqual(self.countries(have, day)["error"]["reason"], invalid)
        self.assertEqual(self.country_file(), before)
        self.assertFalse([n for n in os.listdir(self.install) if n.endswith(".tmp")])
        # Sin red, y con ninguna de las dos publicada.
        del Health.tables["/2027-01"], Health.tables["/2026-12"]
        old = dict(have, month="2026-10")
        self.assertEqual(self.countries(old, day)["error"]["reason"],
                         "db-ip.com no la tiene publicada")
        self.cfg.country_url = "http://127.0.0.1:9/%s"
        got = mu.renew_countries(self.cfg, have, datetime.date(*day))
        self.assertEqual(got["error"]["reason"], "sin conexión con db-ip.com")
        # Al conseguirla, el error desaparece.
        Health.tables["/2027-01"] = (200, table(5))
        self.assertNotIn("error", self.countries(got, day))

    def test_every_pass_renews_the_country_table(self):
        now = datetime.datetime.now(datetime.timezone.utc)
        path = os.path.join(self.install, mu.STATE_FILE)
        self.cfg.country_url = self.health + "%s"
        self.tag("monitor-v1.0.0")
        # Que no se pueda bajar no estropea la actualización, ni al revés.
        self.assertEqual(mu.run(self.cfg, check_only=True), "available")
        self.assertEqual(Health.asked, [])
        self.assertEqual(mu.run(self.cfg), "updated")
        with open(path) as f:
            state = json.load(f)
        self.assertEqual(state["last_check"]["result"], "updated")
        self.assertIn("error", state["countries"])
        Health.tables["/" + now.strftime("%Y-%m")] = (200, table(3))
        self.cfg.repo_url = os.path.join(self.tmp, "no-existe")
        self.assertEqual(mu.run(self.cfg), "fetch-failed")
        with open(path) as f:
            state = json.load(f)
        self.assertEqual(state["last_check"]["result"], "fetch-failed")
        self.assertEqual(state["countries"]["ranges"], 3)

    def test_agent_plist(self):
        p = mu.agent_plist("/x")
        self.assertEqual(p["Label"], mu.UPDATE_LABEL)
        self.assertEqual(p["ProgramArguments"], ["/usr/bin/python3", "/x/monitor_update.py"])
        self.assertEqual(p["StartInterval"], 6 * 3600)
        self.assertTrue(p["RunAtLoad"])

    def test_embedded_key_is_the_release_key(self):
        r = subprocess.run(["ssh-keygen", "-lf", "/dev/stdin"], input=mu.RELEASE_KEY.encode(),
                           stdout=subprocess.PIPE, check=True)
        self.assertIn(b"SHA256:GkqjtpnEwQtbiySZdm1/evlfDV5om4sWkTqDWLuX2BQ", r.stdout)

    def test_every_pass_records_last_check(self):
        self.assertEqual(mu.run(self.cfg), "up-to-date")
        state = json.load(open(os.path.join(self.install, mu.STATE_FILE)))
        self.assertEqual(state["last_check"]["result"], "up-to-date")
        self.cfg.repo_url = os.path.join(self.tmp, "no-existe")
        mu.run(self.cfg)
        state = json.load(open(os.path.join(self.install, mu.STATE_FILE)))
        self.assertEqual(state["last_check"]["result"], "fetch-failed")
        self.assertEqual(len(state["last_check"]["at"]), 19)

    def test_state_files_are_json(self):
        self.tag("monitor-v1.0.0")
        mu.run(self.cfg)
        with open(os.path.join(self.install, mu.VERSION_FILE)) as f:
            data = json.load(f)
        self.assertEqual(set(data), {"tag", "commit", "installed_at"})
        self.assertEqual(len(data["commit"]), 40)


if __name__ == "__main__":
    unittest.main(verbosity=1)
