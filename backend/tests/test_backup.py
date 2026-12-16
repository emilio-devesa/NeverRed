"""Permisos del backup: el temporal nace y se queda en 0600 (S-09)."""
import os
import sqlite3
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backup  # noqa: E402


class BackupPermissionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = os.path.join(self.tmp.name, "src.db")
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE t (x INTEGER)")
        con.execute("INSERT INTO t VALUES (1)")
        con.commit()
        con.close()
        self.dest = os.path.join(self.tmp.name, "backups")

    def _run(self):
        argv = ["backup.py", "--db", self.db, "--dest", self.dest, "--keep", "14"]
        with mock.patch.object(sys, "argv", argv):
            backup.main()

    def test_temporal_nace_0600_y_salida_0600(self):
        modes = []
        real_connect = sqlite3.connect

        def connect(path, *args, **kwargs):
            if isinstance(path, str) and path.endswith(".tmp"):
                modes.append(stat.S_IMODE(os.stat(path).st_mode))
            return real_connect(path, *args, **kwargs)

        with mock.patch.object(backup.sqlite3, "connect", side_effect=connect):
            self._run()

        self.assertEqual(modes, [0o600])
        files = [f for f in os.listdir(self.dest) if f.endswith(".db")]
        self.assertEqual(len(files), 1)
        out = os.path.join(self.dest, files[0])
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o600)
        self.assertFalse([f for f in os.listdir(self.dest) if f.endswith(".tmp")])

    def test_no_se_borra_a_si_misma_ni_pisa_otra(self):
        """D-72: `--keep 0` eliminaba también la copia recién hecha."""
        for keep in (0, -3):
            with self.assertRaises(ValueError):
                backup.create_backup(self.db, self.dest, keep=keep)
            argv = ["backup.py", "--db", self.db, "--dest", self.dest, "--keep", str(keep)]
            with mock.patch.object(sys, "argv", argv), mock.patch("sys.stderr"), \
                    self.assertRaises(SystemExit):
                backup.main()
        with mock.patch.object(backup.time, "strftime", lambda fmt: "20261216-101500"):
            made = [backup.create_backup(self.db, self.dest, keep=2) for _ in range(3)]
        self.assertEqual(len(set(made)), 3)
        self.assertEqual([os.path.join(self.dest, n) for n in backup.backup_names(self.dest)],
                         made[1:], "se eliminan las más antiguas")

    def test_carpeta_privada_y_migracion_sin_limite(self):
        for _ in range(16):
            backup.create_backup(self.db, self.dest, keep=None)
        self.assertEqual(len(backup.backup_names(self.dest)), 16)
        self.assertEqual(stat.S_IMODE(os.stat(self.dest).st_mode), 0o700)

    def test_fallo_limpia_el_temporal(self):
        real_connect = sqlite3.connect

        def connect(path, *args, **kwargs):
            if isinstance(path, str) and path.endswith(".tmp"):
                raise RuntimeError("fallo simulado")
            return real_connect(path, *args, **kwargs)

        with mock.patch.object(backup.sqlite3, "connect", side_effect=connect):
            with self.assertRaises(RuntimeError):
                self._run()

        self.assertFalse([f for f in os.listdir(self.dest) if f.endswith(".tmp")])


if __name__ == "__main__":
    unittest.main()
