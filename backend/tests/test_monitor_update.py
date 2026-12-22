#!/usr/bin/env python3
"""Pruebas del actualizador del monitor (monitor_update.py).

Todo es local: un repositorio de origen en una carpeta temporal, una clave de
firma generada para la prueba, un launchctl simulado que solo anota sus
argumentos y un servidor de salud en 127.0.0.1. No toca el monitor instalado,
sus LaunchAgents ni GitHub.
"""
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

    def do_GET(self):
        self.send_response(type(self).status)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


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
                             notify=False)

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
