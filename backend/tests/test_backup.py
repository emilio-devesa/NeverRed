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


    def test_una_bd_danada_no_echa_a_las_copias_buenas(self):
        """D-101: con la BD dañada, cada copia nueva expulsaba a una que valía."""
        con = sqlite3.connect(self.db)
        con.execute("CREATE INDEX i ON t (x)")
        con.executemany("INSERT INTO t VALUES (?)", [(n,) for n in range(5000)])
        con.commit()
        page = con.execute("PRAGMA page_size").fetchone()[0]
        con.close()
        good = backup.create_backup(self.db, self.dest, keep=1)
        with open(self.db, "r+b") as f:  # una página del medio con basura
            f.seek(page * 5)
            f.write(b"\x55" * page)
        with self.assertRaises(sqlite3.DatabaseError):
            backup.create_backup(self.db, self.dest, keep=1)
        self.assertEqual(os.listdir(self.dest), [os.path.basename(good)])
        con = sqlite3.connect(good)
        self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        con.close()
        with self.assertRaises(SystemExit) as ctx:
            self._run()
        self.assertIn("las anteriores siguen ahí", str(ctx.exception))


class ScheduledBackupTest(unittest.TestCase):
    """N-8: con NEVERRED_BACKUP_DIR el servidor hace una copia al día."""

    setUp = BackupPermissionsTest.setUp

    def test_una_al_dia(self):
        first = backup.scheduled_backup(self.db, self.dest)
        self.assertTrue(first and os.path.isfile(first))
        # Recién hecha no toca otra.
        self.assertIsNone(backup.scheduled_backup(self.db, self.dest))
        # Un día después, sí.
        later = os.path.getmtime(first) + backup.BACKUP_EVERY
        self.assertTrue(backup.backup_due(self.dest, now=later))
        self.assertFalse(backup.backup_due(self.dest, now=later - 60))

    def test_bd_en_wal_no_deja_restos(self):
        """D-90: cada copia de una BD en WAL dejaba un `.tmp-shm`."""
        con = sqlite3.connect(self.db)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("INSERT INTO t VALUES (2)")
        con.commit()
        try:
            out = backup.create_backup(self.db, self.dest)
        finally:
            con.close()
        self.assertEqual(os.listdir(self.dest), [os.path.basename(out)])
        copy = sqlite3.connect(out)
        try:
            self.assertEqual(copy.execute("SELECT COUNT(*) FROM t").fetchone()[0], 2)
        finally:
            copy.close()

    def test_un_fallo_no_para_el_bucle(self):
        lines = []
        rounds = []

        def stop(_):
            rounds.append(1)
            if len(rounds) == 2:
                raise KeyboardInterrupt
        with mock.patch.object(backup.time, "sleep", stop), \
                mock.patch.object(backup, "create_backup", side_effect=OSError("x")):
            with self.assertRaises(KeyboardInterrupt):
                backup.backup_loop(self.db, self.dest, log=lines.append)
        self.assertEqual(len(rounds), 2, "sigue intentándolo tras el fallo")
        self.assertEqual(backup.state, "failed")
        with mock.patch.object(backup.time, "sleep", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            backup.backup_loop(self.db, self.dest, log=lambda _: None)
        self.assertEqual(backup.state, "ok", "la siguiente copia buena lo borra")
        self.assertTrue(all("ha fallado (OSError)" in x for x in lines), lines)
        self.assertFalse([x for x in lines if self.dest in x], "sin rutas en el registro")


if __name__ == "__main__":
    unittest.main()
