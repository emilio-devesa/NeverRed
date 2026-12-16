"""Los empaquetados copian todos los módulos backend que importa el servidor.

Regresión de la 2.9.0: `money.py` e `integrity.py` pasaron a ser imports de
`server.py` (vía `auth.py` y el propio servidor) pero no se añadieron a las
listas de macOS, Linux y Windows. El paquete se construía sin error y fallaba
al arrancar con `ModuleNotFoundError`, algo que ninguna suite cubría porque
los workflows validan el repo, no el paquete.

La prueba copia exactamente los módulos declarados por cada script a un
directorio temporal e importa `server`, de modo que cualquier import nuevo
que se olvide en una lista hace fallar el test.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
SH_SCRIPTS = {
    "linux": ROOT / "packaging" / "linux" / "build.sh",
    "macos": ROOT / "packaging" / "macos" / "build.sh",
}
PS1 = ROOT / "packaging" / "windows" / "build.ps1"


def _sh_modules(path):
    text = path.read_text(encoding="utf-8")
    return sorted(set(re.findall(r"backend/([A-Za-z0-9_]+\.py)", text)))


def _ps1_modules(path):
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^\s*\$BackMods\s*=\s*(.+)$", text, re.M)
    if not match:
        raise AssertionError("no se encontró $BackMods en build.ps1")
    return sorted(set(re.findall(r'"([A-Za-z0-9_]+\.py)"', match.group(1))))


class PackagingModulesTest(unittest.TestCase):
    def _assert_imports(self, name, modules):
        self.assertIn("server.py", modules, "%s no copia server.py" % name)
        missing = [m for m in modules if not (BACKEND / m).is_file()]
        self.assertEqual([], missing, "%s: módulos inexistentes" % name)
        with tempfile.TemporaryDirectory() as tmp:
            for module in modules:
                shutil.copyfile(BACKEND / module, Path(tmp) / module)
            # Sin NEVERRED_*: el import no debe tocar la configuración del entorno.
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith("NEVERRED_")}
            proc = subprocess.run(
                [sys.executable, "-c", "import server"], cwd=tmp, env=env,
                text=True, capture_output=True)
            self.assertEqual(
                0, proc.returncode,
                "%s no arranca; falta un módulo en la lista: %s"
                % (name, (proc.stderr or "").strip()))

    def test_empaquetados_copian_los_imports_del_servidor(self):
        for name, path in SH_SCRIPTS.items():
            with self.subTest(paquete=name):
                self._assert_imports(name, _sh_modules(path))
        with self.subTest(paquete="windows"):
            self._assert_imports("windows", _ps1_modules(PS1))


class BuildSinkTest(unittest.TestCase):
    """S-21: compilar sin variables no lleva destino; la versión oficial, sí."""

    def test_sin_direccion_por_defecto(self):
        for path in list(SH_SCRIPTS.values()) + [PS1]:
            for line in path.read_text(encoding="utf-8").splitlines():
                if re.search("sink", line, re.I):
                    self.assertNotRegex(line, r"https?://", path.name)

    def test_valor_efectivo_en_los_scripts_de_shell(self):
        for name, path in SH_SCRIPTS.items():
            line = re.search(r"^NEVERRED_BUILD_SINK=.*$",
                             path.read_text(encoding="utf-8"), re.M).group(0)
            for value in (None, "", "https://receptor.invalid"):
                env = {k: v for k, v in os.environ.items()
                       if not k.startswith("NEVERRED_")}
                if value is not None:
                    env["NEVERRED_BUILD_SINK"] = value
                out = subprocess.run(
                    ["sh", "-euc", line + '\nprintf %s "$NEVERRED_BUILD_SINK"'],
                    env=env, text=True, capture_output=True, check=True).stdout
                self.assertEqual(out, value or "", name)

    def test_los_workflows_pasan_el_destino(self):
        for name in ("linux", "macos", "windows"):
            text = (ROOT / ".github" / "workflows" / ("packaging-%s.yml" % name)
                    ).read_text(encoding="utf-8")
            self.assertIn("NEVERRED_BUILD_SINK: ${{ secrets.NEVERRED_BUILD_SINK }}", text)


if __name__ == "__main__":
    unittest.main()
