#!/usr/bin/env python3
"""Actualizador automático del monitor de telemetría (macOS).

Lo lanza su propio LaunchAgent al iniciar sesión y cada 6 horas. En cada
pasada:

1. Trae de GitHub la rama ``telemetry-monitor`` y las etiquetas
   ``monitor-vX.Y.Z`` a un repositorio propio (``repo/``, junto a los
   módulos). Una etiqueta que ya existía y ha cambiado en el remoto se
   rechaza: las etiquetas publicadas no se mueven.
2. Elige la etiqueta más alta. Si no es más nueva que la instalada, termina.
3. Exige que sea una etiqueta anotada firmada con la clave de release de
   NeverRed (``RELEASE_KEY``) y que su commit esté en la rama. Si no, no
   instala nada.
4. Extrae ``backend/`` en una carpeta temporal y pasa sus pruebas.
5. Si los módulos no cambian, solo anota la versión. Si cambian, guarda una
   copia de los módulos y de la BD del monitor en ``backups/``, instala los
   nuevos y reinicia el monitor y el relay con ``launchctl kickstart -k``.
6. Si en 30 s no responden, vuelve a los módulos anteriores y los reinicia.
7. Baja la tabla de países del relay (`ip-country.csv`) cuando sale la de cada
   mes. Si no se puede, sigue la que hubiera y lo intenta en la próxima pasada.

Una etiqueta que falla (firma, pruebas o arranque) se anota y no se vuelve a
intentar; la siguiente etiqueta publicada sí. Solo biblioteca estándar,
``git``, ``ssh-keygen`` y ``launchctl``.

Uso:
    monitor_update.py                  comprueba e instala si hay versión nueva
    monitor_update.py --check          solo informa, sin instalar
    monitor_update.py --install-agent  copia el actualizador y crea su LaunchAgent
    monitor_update.py --uninstall-agent
"""
import argparse
import csv
import datetime
import fcntl
import gzip
import http.client
import io
import json
import os
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass, field

REPO_URL = "https://github.com/emilio-devesa/NeverRed.git"
BRANCH = "telemetry-monitor"
TAG_RE = re.compile(r"^monitor-v(\d+)\.(\d+)\.(\d+)$")
# Clave pública de release (packaging/release-key.pub en main). Una
# actualización solo puede cambiarla si viene firmada con esta misma clave.
RELEASE_KEY = ("ssh-ed25519 "
               "AAAAC3NzaC1lZDI1NTE5AAAAIBXSqPW7x7HSHNj8akFRTv2dX7dUq1ZGnxwO5x3yRkCM")
MODULES = ("telemetry_common.py", "telemetry_forward.py", "telemetry_sink.py",
           "telemetry_relay.py", "monitor_update.py")
LABEL_PREFIX = "io.github.emilio-devesa.neverred."
SERVICE_LABELS = (LABEL_PREFIX + "telemetry-sink", LABEL_PREFIX + "telemetry-relay")
UPDATE_LABEL = LABEL_PREFIX + "telemetry-update"
HEALTH_URLS = ("http://127.0.0.1:8140/", "http://127.0.0.1:8082/health")
INSTALL_DIR = os.path.expanduser("~/Library/Application Support/NeverRed-monitor")
LOG_DIR = os.path.expanduser("~/Library/Logs/NeverRed")
INTERVAL = 6 * 3600
KEEP_BACKUPS = 5
VERSION_FILE = "monitor-version.json"
STATE_FILE = "monitor-update-state.json"
# «IP to Country Lite» de DB-IP (CC BY 4.0), que sale el día 1 de cada mes: unos
# 600 000 rangos, 5 MB comprimida. Los límites son holgados.
COUNTRY_URL = "https://download.db-ip.com/free/dbip-country-lite-%s.csv.gz"
COUNTRY_FILE = "ip-country.csv"
COUNTRY_MAX_GZ = 30 * 1024 * 1024
COUNTRY_MAX_CSV = 200 * 1024 * 1024
COUNTRY_MIN_RANGES = 100_000


@dataclass
class Config:
    install_dir: str = INSTALL_DIR
    repo_url: str = REPO_URL
    allowed_key: str = RELEASE_KEY
    labels: tuple = SERVICE_LABELS
    health_urls: tuple = HEALTH_URLS
    health_timeout: float = 30.0
    launchctl: list = field(default_factory=lambda: ["/bin/launchctl"])
    python: str = sys.executable
    test_timeout: float = 900.0
    notify: bool = True
    country_url: str = COUNTRY_URL  # vacía: no se baja
    country_min: int = COUNTRY_MIN_RANGES

    @property
    def repo_dir(self):
        return os.path.join(self.install_dir, "repo")

    @property
    def db_path(self):
        return os.path.join(self.install_dir, "telemetry-sink.db")


class UpdateError(Exception):
    """Fallo que impide instalar una etiqueta concreta."""


class TableError(Exception):
    """No se ha podido renovar la tabla de países; lleva el motivo."""


class TagMoved(Exception):
    """Una etiqueta ya descargada apunta ahora a otro commit en el remoto."""


def log(msg):
    print("%s %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg),
          flush=True)


def _git_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    # La configuración del usuario (firma, alias, hooks) no debe influir.
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    return env


def git(cfg, *args, check=True, binary=False):
    r = subprocess.run(["git", "-C", cfg.repo_dir] + list(args), env=_git_env(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    if check and r.returncode != 0:
        raise subprocess.CalledProcessError(r.returncode, args, r.stdout, r.stderr)
    return r if binary else r.stdout.decode("utf-8", "replace").strip()


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


def tag_key(tag):
    m = TAG_RE.match(tag or "")
    return tuple(int(x) for x in m.groups()) if m else None


def installed_tag(cfg):
    return _read_json(os.path.join(cfg.install_dir, VERSION_FILE)).get("tag")


def notify(cfg, text):
    if not cfg.notify:
        return
    try:
        subprocess.run(["/usr/bin/osascript", "-e",
                        "on run argv\ndisplay notification (item 1 of argv)"
                        ' with title "Monitor de NeverRed"\nend run', text],
                       timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def fetch(cfg):
    """Trae la rama y las etiquetas monitor-v*. Sin '+': un tag movido falla."""
    if not os.path.isdir(cfg.repo_dir):
        subprocess.run(["git", "init", "-q", "--bare", cfg.repo_dir], env=_git_env(),
                       check=True, timeout=60)
    git(cfg, "fetch", "--no-tags", cfg.repo_url,
        "+refs/heads/%s:refs/remotes/origin/%s" % (BRANCH, BRANCH),
        "refs/tags/monitor-v*:refs/tags/monitor-v*")


def latest_tag(cfg):
    tags = [t for t in git(cfg, "tag", "-l", "monitor-v*").split() if tag_key(t)]
    return max(tags, key=tag_key) if tags else None


def verify(cfg, tag):
    if git(cfg, "cat-file", "-t", "refs/tags/" + tag) != "tag":
        raise UpdateError("%s no es una etiqueta anotada" % tag)
    fd, signers = tempfile.mkstemp(prefix="allowed-signers-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write('neverred-release namespaces="git" %s\n' % cfg.allowed_key)
        r = git(cfg, "-c", "gpg.format=ssh", "-c", "gpg.ssh.allowedSignersFile=" + signers,
                "verify-tag", "refs/tags/" + tag, check=False, binary=True)
    finally:
        os.unlink(signers)
    if r.returncode != 0:
        raise UpdateError("la firma de %s no es válida" % tag)
    commit = git(cfg, "rev-parse", "refs/tags/%s^{commit}" % tag)
    if git(cfg, "merge-base", "--is-ancestor", commit,
           "refs/remotes/origin/" + BRANCH, check=False, binary=True).returncode != 0:
        raise UpdateError("%s no está en la rama %s" % (tag, BRANCH))
    return commit


def extract(cfg, tag, dest):
    """Extrae backend/ de la etiqueta en dest, solo ficheros y carpetas normales."""
    data = git(cfg, "archive", "--format=tar", "refs/tags/" + tag, "backend",
               binary=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for m in tar.getmembers():
            parts = m.name.split("/")
            if (m.name.startswith("/") or ".." in parts
                    or not (m.isfile() or m.isdir())):
                raise UpdateError("contenido no esperado en %s: %s" % (tag, m.name))
        tar.extractall(dest)
    missing = [n for n in MODULES if not os.path.isfile(os.path.join(dest, "backend", n))]
    if missing:
        raise UpdateError("faltan módulos en %s: %s" % (tag, ", ".join(missing)))


def run_tests(cfg, stage):
    tests_dir = os.path.join(stage, "backend", "tests")
    tests = sorted(f for f in os.listdir(tests_dir)
                   if f.startswith("test_") and f.endswith(".py")) \
        if os.path.isdir(tests_dir) else []
    if not tests:
        raise UpdateError("la etiqueta no trae pruebas")
    env = {k: v for k, v in os.environ.items() if not k.startswith("NEVERRED_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for t in tests:
        try:
            r = subprocess.run([cfg.python, os.path.join(tests_dir, t)], cwd=stage, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=cfg.test_timeout)
        except subprocess.TimeoutExpired:
            raise UpdateError("las pruebas %s no terminaron a tiempo" % t)
        if r.returncode != 0:
            tail = r.stdout.decode("utf-8", "replace").strip().splitlines()[-5:]
            raise UpdateError("fallan las pruebas %s: %s" % (t, " | ".join(tail)))
    return len(tests)


def same_files(src_dir, dst_dir):
    for n in MODULES:
        a, b = os.path.join(src_dir, n), os.path.join(dst_dir, n)
        if not os.path.isfile(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            if fa.read() != fb.read():
                return False
    return True


def backup(cfg, old_tag):
    root = os.path.join(cfg.install_dir, "backups")
    os.makedirs(root, mode=0o700, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(root, "%s-%s" % (stamp, old_tag or "sin-version"))
    os.makedirs(dest, mode=0o700)
    for n in MODULES:
        p = os.path.join(cfg.install_dir, n)
        if os.path.isfile(p):
            shutil.copy2(p, dest)
    if os.path.isfile(cfg.db_path):
        # Copia en caliente: el monitor sigue escribiendo mientras tanto.
        out = os.path.join(dest, os.path.basename(cfg.db_path))
        src = sqlite3.connect("file:%s?mode=ro" % cfg.db_path, uri=True, timeout=30)
        dst = sqlite3.connect(out)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        os.chmod(out, 0o600)
    for old in sorted(os.listdir(root))[:-KEEP_BACKUPS]:
        shutil.rmtree(os.path.join(root, old), ignore_errors=True)
    return dest


def install_files(src_dir, dst_dir, names):
    for n in names:
        src = os.path.join(src_dir, n)
        if not os.path.isfile(src):
            continue
        tmp = os.path.join(dst_dir, ".%s.tmp" % n)
        shutil.copy2(src, tmp)
        os.replace(tmp, os.path.join(dst_dir, n))


def restart(cfg):
    uid = os.getuid()
    for label in cfg.labels:
        r = subprocess.run(cfg.launchctl + ["kickstart", "-k", "gui/%d/%s" % (uid, label)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        if r.returncode != 0:
            log("launchctl kickstart %s devolvió %d" % (label, r.returncode))


def healthy(cfg):
    deadline = time.monotonic() + cfg.health_timeout
    pending = list(cfg.health_urls)
    while pending and time.monotonic() < deadline:
        url = pending[0]
        try:
            # Todo el plazo que quede: con los datos de años, el panel tarda más de 3 s en
            # responder y se daba por mala cualquier versión nueva (D-159).
            with urllib.request.urlopen(url, timeout=max(1, deadline - time.monotonic())) as r:
                if r.status == 200:
                    pending.pop(0)
                    continue
        except OSError:
            pass
        time.sleep(1)
    return not pending


def _mark_failed(cfg, tag, reason):
    state_path = os.path.join(cfg.install_dir, STATE_FILE)
    state = _read_json(state_path)
    state["failed"] = {"tag": tag, "reason": reason,
                       "at": datetime.datetime.now().isoformat(timespec="seconds")}
    _write_json(state_path, state)


def _record(cfg, tag, commit):
    _write_json(os.path.join(cfg.install_dir, VERSION_FILE),
                {"tag": tag, "commit": commit,
                 "installed_at": datetime.datetime.now().isoformat(timespec="seconds")})


def _download_countries(cfg, month, dest):
    """Deja en `dest` la tabla de un mes ("2026-12") y devuelve sus rangos, o
    None si ese mes aún no está publicado."""
    from telemetry_relay import GeoIP  # la comprueba quien la va a leer
    # El servidor rechaza a quien no se identifica.
    req = urllib.request.Request(cfg.country_url % month,
                                 headers={"User-Agent": "country-table-updater/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            packed = r.read(COUNTRY_MAX_GZ + 1)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise TableError("db-ip.com ha respondido %d" % e.code)
    except (OSError, http.client.HTTPException):
        raise TableError("sin conexión con db-ip.com")
    tmp = dest + ".tmp"
    try:
        if len(packed) > COUNTRY_MAX_GZ:
            raise ValueError
        with gzip.GzipFile(fileobj=io.BytesIO(packed)) as src, open(tmp, "wb") as out:
            left = COUNTRY_MAX_CSV
            for chunk in iter(lambda: src.read(1 << 20), b""):
                left -= len(chunk)
                if left < 0:
                    raise ValueError
                out.write(chunk)
        n = GeoIP(tmp).load()
        if n < cfg.country_min:
            raise ValueError
        os.replace(tmp, dest)
    except (ValueError, EOFError, zlib.error, gzip.BadGzipFile, csv.Error):
        raise TableError("la tabla descargada no es válida")
    except OSError:
        raise TableError("no se pudo guardar en el disco")
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return n


def renew_countries(cfg, have, today=None):
    """Tabla de países del relay: la de este mes o, si aún no ha salido, la del
    anterior. `have` es lo anotado la última vez; devuelve lo que hay que anotar."""
    dest = os.path.join(cfg.install_dir, COUNTRY_FILE)
    have = dict(have) if isinstance(have, dict) and os.path.isfile(dest) else {}
    have.pop("error", None)
    first = (today or datetime.datetime.now(datetime.timezone.utc).date()).replace(day=1)
    before = (first - datetime.timedelta(days=1)).replace(day=1)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    reason = "db-ip.com no la tiene publicada"
    for month in (first.strftime("%Y-%m"), before.strftime("%Y-%m")):
        if have.get("month") == month:
            return have
        try:
            n = _download_countries(cfg, month, dest)
        except TableError as e:
            reason = str(e)
            break
        if n:
            log("tabla de países de %s: %d rangos" % (month, n))
            return {"month": month, "ranges": n, "at": now}
    log("tabla de países sin renovar: " + reason)
    have["error"] = {"reason": reason, "at": now}
    return have


def run(cfg, check_only=False):
    """Una pasada. Devuelve un código de estado corto (lo usan las pruebas)."""
    os.makedirs(cfg.install_dir, exist_ok=True)
    lock = open(os.path.join(cfg.install_dir, ".monitor-update.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("ya hay otra actualización en curso")
        lock.close()
        return "locked"
    try:
        result = _run_locked(cfg, check_only)
        # El panel del monitor muestra cuándo se comprobó y con qué resultado.
        state_path = os.path.join(cfg.install_dir, STATE_FILE)
        state = _read_json(state_path)
        state["last_check"] = {"at": datetime.datetime.now().isoformat(timespec="seconds"),
                               "result": result}
        _write_json(state_path, state)
        if cfg.country_url and not check_only:
            state["countries"] = renew_countries(cfg, state.get("countries"))
            _write_json(state_path, state)
        return result
    finally:
        lock.close()


def _run_locked(cfg, check_only):
    current = installed_tag(cfg)
    state_path = os.path.join(cfg.install_dir, STATE_FILE)
    try:
        fetch(cfg)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
        err = (getattr(e, "stderr", b"") or b"").decode("utf-8", "replace")
        moved = sorted(set(re.findall(r"(monitor-v[0-9.]+)\s+\(would clobber existing tag\)",
                                      err)))
        if moved:
            # Las etiquetas publicadas no se mueven: puede ser un error o una
            # manipulación. Se bloquean las actualizaciones hasta revisarlo.
            log("BLOQUEADO: %s ha cambiado en el remoto. Comprueba la etiqueta y, si es"
                " legítima, borra %s para volver a empezar" % (", ".join(moved), cfg.repo_dir))
            state = _read_json(state_path)
            if state.get("moved_tags") != moved:
                state["moved_tags"] = moved
                _write_json(state_path, state)
                notify(cfg, "Actualizaciones bloqueadas: %s ha cambiado en GitHub." % moved[0])
            return "tag-moved"
        log("no se pudo consultar GitHub: %s" % err.strip()[:300])
        return "fetch-failed"
    tag = latest_tag(cfg)
    if not tag or (current and tag_key(current) and tag_key(tag) <= tag_key(current)):
        log("al día (%s)" % (current or "sin versiones publicadas"))
        return "up-to-date"
    failed = _read_json(state_path).get("failed", {})
    if failed.get("tag") == tag and not check_only:
        log("%s ya falló antes (%s); se espera a la siguiente" % (tag, failed.get("reason")))
        return "skipped-failed"
    try:
        commit = verify(cfg, tag)
    except UpdateError as e:
        log("no se instala: %s" % e)
        if not check_only:
            _mark_failed(cfg, tag, str(e))
            notify(cfg, "No se instala %s: %s." % (tag, e))
        return "rejected"
    if check_only:
        log("disponible %s (instalada: %s)" % (tag, current or "ninguna"))
        return "available"

    stage = tempfile.mkdtemp(prefix="neverred-monitor-")
    try:
        try:
            extract(cfg, tag, stage)
            n = run_tests(cfg, stage)
        except UpdateError as e:
            log("no se instala: %s" % e)
            _mark_failed(cfg, tag, str(e))
            notify(cfg, "No se instala %s: %s." % (tag, e))
            return "rejected"
        log("%s verificada y %d ficheros de pruebas en verde" % (tag, n))
        new_dir = os.path.join(stage, "backend")
        if same_files(new_dir, cfg.install_dir):
            _record(cfg, tag, commit)
            log("los módulos instalados ya son %s; solo se anota la versión" % tag)
            return "recorded"
        saved = backup(cfg, current)
        log("copia de seguridad en %s" % saved)
        install_files(new_dir, cfg.install_dir, MODULES)
        restart(cfg)
        if healthy(cfg):
            _record(cfg, tag, commit)
            log("instalada %s (%s)" % (tag, commit[:7]))
            notify(cfg, "Actualizado a %s." % tag)
            return "updated"
        log("%s no arranca; se vuelve a la versión anterior" % tag)
        install_files(saved, cfg.install_dir, MODULES)
        restart(cfg)
        back = healthy(cfg)
        _mark_failed(cfg, tag, "no arranca")
        log("vuelta atrás %s" % ("correcta" if back else "SIN RESPUESTA: revisar a mano"))
        notify(cfg, "%s no arrancó; se ha vuelto a %s%s." % (
            tag, current or "la versión anterior", "" if back else ", que tampoco responde"))
        return "rolled-back"
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def agent_plist(install_dir):
    return {
        "Label": UPDATE_LABEL,
        "ProgramArguments": ["/usr/bin/python3",
                             os.path.join(install_dir, "monitor_update.py")],
        "WorkingDirectory": install_dir,
        "RunAtLoad": True,
        "StartInterval": INTERVAL,
        "ProcessType": "Background",
        "StandardOutPath": os.path.join(LOG_DIR, "telemetry-update.log"),
        "StandardErrorPath": os.path.join(LOG_DIR, "telemetry-update.log"),
    }


def install_agent(cfg):
    os.makedirs(cfg.install_dir, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    me = os.path.abspath(__file__)
    target = os.path.join(cfg.install_dir, "monitor_update.py")
    if me != target:
        install_files(os.path.dirname(me), cfg.install_dir, ["monitor_update.py"])
    plist = os.path.expanduser("~/Library/LaunchAgents/%s.plist" % UPDATE_LABEL)
    with open(plist, "wb") as f:
        plistlib.dump(agent_plist(cfg.install_dir), f)
    domain = "gui/%d" % os.getuid()
    subprocess.run(cfg.launchctl + ["bootout", "%s/%s" % (domain, UPDATE_LABEL)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(cfg.launchctl + ["bootstrap", domain, plist], check=True)
    log("LaunchAgent %s instalado (cada %d h)" % (UPDATE_LABEL, INTERVAL // 3600))


def uninstall_agent(cfg):
    plist = os.path.expanduser("~/Library/LaunchAgents/%s.plist" % UPDATE_LABEL)
    subprocess.run(cfg.launchctl + ["bootout", "gui/%d/%s" % (os.getuid(), UPDATE_LABEL)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(plist):
        os.unlink(plist)
    log("LaunchAgent %s desinstalado" % UPDATE_LABEL)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Actualizador del monitor de telemetría.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="solo informa, sin instalar")
    g.add_argument("--install-agent", action="store_true")
    g.add_argument("--uninstall-agent", action="store_true")
    args = ap.parse_args(argv)
    cfg = Config()
    if args.install_agent:
        return install_agent(cfg)
    if args.uninstall_agent:
        return uninstall_agent(cfg)
    run(cfg, check_only=args.check)


if __name__ == "__main__":
    main()
