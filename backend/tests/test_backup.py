"""Copias de seguridad: permisos (S-09), una al día (N-8) y las automáticas de la app de
escritorio (N-23). Su ajuste, visto desde la app, en test_operacion.py."""
import json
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

    def test_solo_quita_las_que_ha_hecho_el(self):
        """D-156: al conservar 14 se borraba cualquier «neverred-….db» de la carpeta."""
        os.makedirs(self.dest)
        theirs = ["neverred-antes-del-cambio.db", "neverred-20250101.db", "neverred-20250101-000000.db.zip",
                  "neverred-20250101-000000-copia.db", "otra.db"]
        old = ["neverred-20250101-000000.db", "neverred-20250101-000000-2.db"]
        for name in theirs + old:
            with open(os.path.join(self.dest, name), "w") as f:
                f.write("x")
        self.assertEqual(backup.backup_names(self.dest), old)
        out = backup.create_backup(self.db, self.dest, keep=1)
        self.assertEqual(sorted(os.listdir(self.dest)), sorted(theirs + [os.path.basename(out)]))

    def test_una_hecha_con_el_reloj_adelantado_no_impide_las_siguientes(self):
        out = backup.create_backup(self.db, self.dest)
        os.utime(out, (2 ** 32, 2 ** 32))  # el año 2106
        self.assertTrue(backup.backup_due(self.dest))
        backup.create_backup(self.db, self.dest)
        self.assertFalse(backup.backup_due(self.dest))

    def test_lo_que_dejo_a_medias_un_corte_se_recoge(self):
        os.makedirs(self.dest)
        names = {"neverred-20260101-000000.db.ab12cd.tmp": True, "neverred-20260101-000000-2.db.ab12cd.tmp-shm": True,
                 "neverred-20260102-000000.db.ab12cd.tmp": False, "apuntes.tmp": False}
        for name, old in names.items():
            path = os.path.join(self.dest, name)
            open(path, "w").close()
            when = backup.time.time() - (2 * backup.BACKUP_EVERY if old or name == "apuntes.tmp" else 60)
            os.utime(path, (when, when))
        out = backup.create_backup(self.db, self.dest)
        # Lo de hace un minuto puede ser de otra copia que se está haciendo; lo demás no es suyo.
        self.assertEqual(sorted(os.listdir(self.dest)),
                         sorted([n for n, gone in names.items() if not gone] + [os.path.basename(out)]))

    def test_una_carpeta_con_signos_en_el_nombre(self):
        """D-157: con «%», «#» o «?» en la ruta no se podía hacer ni comprobar ninguna copia."""
        folder = os.path.join(self.tmp.name, "100% mío #1 ¿sí?")
        os.makedirs(folder)
        source = os.path.join(folder, "n%20.db")
        os.rename(self.db, source)
        con = sqlite3.connect(source)
        con.executescript("CREATE TABLE users (id INTEGER); CREATE TABLE user_data (user_id INTEGER, data TEXT)")
        con.close()
        report = backup.verify_backup(backup.create_backup(source, folder))
        self.assertEqual((report["integrity"], report["users"]), ("ok", 0))


class DesktopBackupTest(unittest.TestCase):
    """N-23: las de la app de escritorio, activadas sin configurar nada."""

    def setUp(self):
        BackupPermissionsTest.setUp(self)
        self.data = os.path.join(self.tmp.name, "datos")
        self.chosen = os.path.join(self.tmp.name, "otro disco")
        for folder in (self.data, self.chosen):
            os.makedirs(folder)
        state = mock.patch.object(backup, "state", "pending")
        state.start()
        self.addCleanup(state.stop)

    def one_round(self):
        """Una pasada del bucle, como al arrancar la app."""
        with mock.patch.object(backup.time, "sleep", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            backup.backup_loop(self.db, lambda: backup.desktop_dest(self.data), log=lambda _: None)
        return backup.state

    def test_sin_tocar_nada_van_a_la_carpeta_de_datos(self):
        status = backup.desktop_status(self.data)
        path = os.path.join(self.data, "backups")
        self.assertEqual(status, {"enabled": True, "folder": "", "path": path, "last": 0, "problem": ""})
        self.assertEqual(self.one_round(), "ok")
        self.assertEqual(len(backup.backup_names(path)), 1)
        self.assertGreater(backup.desktop_status(self.data)["last"], 0)
        # Un ajuste que no se entiende no las apaga.
        for text in ("", "[]", "null", "{", '{"enabled": false}', '{"enabled": 0, "folder": "", "name": ""}',
                     '{"enabled": false, "folder": null, "name": ""}', "\x00\xff"):
            with open(os.path.join(self.data, backup.SETTINGS), "w", encoding="latin-1") as f:
                f.write(text)
            self.assertEqual(backup.desktop_dest(self.data), path, repr(text))

    def test_en_una_carpeta_elegida(self):
        backup.set_desktop(self.db, self.data, True, self.chosen)
        name, = os.listdir(self.chosen)
        self.assertRegex(name, r"^NeverRed-([A-Za-z0-9-]+-)?[0-9a-f]{4}$")
        path = os.path.join(self.chosen, name)
        self.assertEqual(len(backup.backup_names(path)), 1, "la primera se hace al elegirla")
        status = backup.desktop_status(self.data)
        self.assertEqual((status["folder"], status["path"], backup.state), (self.chosen, path, "ok"))
        # Ir y volver no estrena otra carpeta, y guardar sin cambios no hace otra copia.
        backup.set_desktop(self.db, self.data, True, "")
        for _ in range(2):
            backup.set_desktop(self.db, self.data, True, self.chosen)
        self.assertEqual(os.listdir(self.chosen), [name])
        self.assertEqual(len(backup.backup_names(path)), 1)
        self.assertEqual(sorted(os.listdir(self.data)), ["backups", "backups.json"])

    def test_dos_equipos_en_la_misma_nube_no_se_quitan_las_copias(self):
        other = os.path.join(self.tmp.name, "datos del portátil")
        os.makedirs(other)
        with mock.patch.object(backup.socket, "gethostname", lambda: "iMac de José.local"):
            for data in (self.data, other):
                backup.set_desktop(self.db, data, True, self.chosen)
        paths = {backup.desktop_dest(data) for data in (self.data, other)}
        self.assertEqual(len(paths), 2)
        for path in paths:
            self.assertRegex(os.path.basename(path), "^NeverRed-iMac-de-Jos-[0-9a-f]{4}$")
        with mock.patch.object(backup.socket, "gethostname", lambda: "日本"):
            third = os.path.join(self.tmp.name, "tercero")
            os.makedirs(third)
            backup.set_desktop(self.db, third, True, self.chosen)
        self.assertRegex(os.path.basename(backup.desktop_dest(third)), "^NeverRed-[0-9a-f]{4}$")

    def test_si_falta_el_disco_se_dice_y_no_se_crea_otra_en_su_sitio(self):
        backup.set_desktop(self.db, self.data, True, self.chosen)
        moved = self.chosen + " desconectado"
        os.rename(self.chosen, moved)
        self.assertEqual(self.one_round(), "failed")
        self.assertFalse(os.path.exists(self.chosen))
        status = backup.desktop_status(self.data)
        self.assertEqual((status["problem"], status["last"], status["enabled"]), ("missing", 0, True))
        os.rename(moved, self.chosen)
        # Está, pero no se puede copiar en ella: es otro problema, y también se dice.
        with mock.patch.object(backup, "create_backup", side_effect=OSError(28, "sin sitio")), \
                mock.patch.object(backup, "backup_due", return_value=True):
            self.assertEqual(self.one_round(), "failed")
        status = backup.desktop_status(self.data)
        self.assertEqual((status["problem"], status["last"] > 0), ("failed", True))
        self.assertEqual(self.one_round(), "ok")
        self.assertEqual(backup.desktop_status(self.data)["problem"], "")

    def test_si_no_se_puede_copiar_ahi_el_ajuste_no_cambia(self):
        backup.set_desktop(self.db, self.data, True, "")
        with mock.patch.object(backup.sqlite3, "connect", side_effect=OSError(28, "sin sitio")), \
                self.assertRaises(OSError):
            backup.set_desktop(self.db, self.data, True, self.chosen)
        self.assertEqual(backup.desktop_settings(self.data)["folder"], "")
        self.assertEqual(backup.state, "ok", "las de antes siguen bien")

    def test_apagadas(self):
        backup.set_desktop(self.db, self.data, True, self.chosen)
        last = backup.desktop_status(self.data)["last"]
        backup.set_desktop(self.db, self.data, False, self.chosen)
        self.assertEqual((backup.state, self.one_round()), ("off", "off"))
        status = backup.desktop_status(self.data)
        self.assertEqual((status["enabled"], status["folder"], status["last"]), (False, self.chosen, last))
        os.rename(self.chosen, self.chosen + " desconectado")
        self.assertEqual(backup.desktop_status(self.data)["problem"], "", "apagadas, no hay nada que arreglar")
        self.assertFalse(json.loads(open(os.path.join(self.data, backup.SETTINGS), encoding="utf-8").read())["enabled"])


if __name__ == "__main__":
    unittest.main()
