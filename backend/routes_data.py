"""Rutas de los datos contables y de su historial de versiones.

La clase se mezcla en el `Handler` de server.py, que aporta la sesión, la
respuesta JSON, la auditoría y los límites de intentos.
"""
import json
import threading
import time

import config

from auth import ServerBusy
from validation import repair_data, validate_data
from integrity import analyze_data
from money import (
    AmountError,
    api_data_to_blob,
    blob_to_api,
    dump_blob,
    parse_json,
    parse_json_exact,
)
from schema import db, etag_of, etag_of_text

# Snapshots de datos (P-F2): copia automática del blob anterior como mucho una
# vez por hora, además de las explícitas antes de importar y de restaurar.
# Topes: 20 copias y 5 MB por usuario; el más reciente de cada uno se conserva
# aunque supere el tope (una sola copia no se puede dividir). El de todo el
# servidor se aplica aparte, en accounts.sweep_snapshots (D-102).
SNAPSHOT_INTERVAL = 3600
SNAPSHOT_KEEP = 20
SNAPSHOT_BYTES = 5 * 1024 * 1024

# Leer, comprobar o guardar un libro ocupa mientras tanto unas 20 veces su tamaño: con doce
# de 9 MB a la vez, el servidor llegaba a 1,9 GB (S-70). Los grandes pasan de uno en uno y
# los demás, de cuatro en cuatro y sin esperar a los grandes. Quien no entra en BOOK_WAIT
# segundos recibe un 503, y la app lo reintenta.
BIG_BOOK = 1_000_000
BOOK_WAIT = 30
_big_books = threading.BoundedSemaphore(1)
_small_books = threading.BoundedSemaphore(4)
BOOK_BODY = 10_000_000  # el mayor que se acepta
# Lo que pueden sumar los libros de un mismo cliente que esperan turno o se están enviando.
CLIENT_BOOKS = 4 * BOOK_BODY


# ---------------- Snapshots de datos (P-F2) ----------------
def _blob_has_data(blob):
    """Un estado sin cuentas ni asientos no merece una copia (ruido inútil)."""
    return bool(isinstance(blob, dict) and (blob.get("accounts") or blob.get("entries")))


def _snapshot_meta(row):
    size = row["size"] if "size" in row.keys() else len(row["data"])
    return {"id": row["id"], "created_at": row["created_at"],
            "reason": row["reason"], "size": size}


def _prune_snapshots(con, user_id):
    """Aplica los topes de retención de un usuario. Los más recientes mandan."""
    rows = con.execute(
        "SELECT id, length(CAST(data AS BLOB)) AS size FROM data_snapshots"
        " WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,)
    ).fetchall()
    drop, kept = [], 0
    for i, row in enumerate(rows):
        # i == 0: el más reciente no se poda nunca, aunque él solo supere los
        # 5 MB; una única copia no se puede dividir y sigue siendo válida.
        if i and (i >= SNAPSHOT_KEEP or kept + row["size"] > SNAPSHOT_BYTES):
            drop.append(row["id"])
            continue
        kept += row["size"]
    if drop:
        con.executemany("DELETE FROM data_snapshots WHERE id = ?", [(i,) for i in drop])


def _take_snapshot(con, user_id, reason, payload, etag, now):
    """Guarda el blob indicado. Devuelve el id o None si no hay nada útil."""
    if not payload:
        return None
    try:
        blob = parse_json(payload)
    except Exception:
        return None
    if not _blob_has_data(blob):
        return None
    con.execute(
        "INSERT INTO data_snapshots (user_id, created_at, reason, etag, data)"
        " VALUES (?,?,?,?,?)",
        (user_id, now, reason, etag or etag_of(blob), payload))
    _prune_snapshots(con, user_id)
    return con.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]


class DataUnreadable(ValueError):
    """La fila de datos existe, pero su contenido no se puede interpretar."""


DATA_UNREADABLE = ("Los datos guardados en el servidor están dañados y no se pueden leer."
                   " No se ha borrado ni sobrescrito nada.")


def _read_blob(payload):
    """(blob, datos de la API). Nunca confunde datos ilegibles con vacíos."""
    try:
        blob = parse_json(payload)
        if not isinstance(blob, dict):
            raise ValueError("no es un objeto")
        return blob, blob_to_api(blob)
    except Exception as exc:
        raise DataUnreadable(DATA_UNREADABLE) from exc


def _payload_of(data):
    """(texto que se guarda, None) o (None, por qué no vale). El documento ocupa mucho
    más que su texto: quien llama no se lo queda."""
    err = validate_data(data)
    if err:
        return None, err
    try:
        # La API sigue siendo decimal; se guarda el blob en céntimos.
        return dump_blob(api_data_to_blob(data)), None
    except AmountError as exc:
        return None, str(exc)
    except RecursionError:  # algo desconocido, anidado cientos de veces (D-146)
        return None, "Los datos tienen demasiados niveles, unos dentro de otros."


def _is_readable(row):
    """¿Se puede leer el libro guardado? Si su texto da el ETag anotado, es el
    que escribió este servidor tras validarlo: interpretarlo otra vez en cada
    guardado costaba más que guardar (D-110)."""
    if isinstance(row["data"], str) and etag_of_text(row["data"]) == row["etag"]:
        return True
    try:
        _read_blob(row["data"])
        return True
    except DataUnreadable:
        return False


def _raw_etag(row):
    """ETag de una fila ilegible: el guardado o, si falta, el del texto."""
    return row["etag"] or etag_of(row["data"])


def _last_valid_snapshot(con, user_id):
    """Metadatos de la copia más reciente que se puede restaurar, o None."""
    rows = con.execute(
        "SELECT id, created_at, reason, data FROM data_snapshots"
        " WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,))
    for row in rows:
        try:
            blob = repair_data(parse_json_exact(row["data"]))
            if _blob_has_data(blob) and not validate_data(blob_to_api(blob)):
                return {"id": row["id"], "created_at": row["created_at"],
                        "reason": row["reason"]}
        except Exception:
            continue
    return None


def _snapshot_due(con, user_id, now):
    last = con.execute(
        "SELECT MAX(created_at) FROM data_snapshots WHERE user_id = ?",
        (user_id,)).fetchone()[0]
    return last is None or now - last >= SNAPSHOT_INTERVAL


class DataRoutes:
    # -- turno de los libros (S-70) --
    _turn = None      # el que tiene esta petición; lo suelta Handler._dispatch
    _held = None      # (cliente, bytes) de sus libros en curso

    def _take_turn(self, user_id, sent=0, snap_id=None):
        """Espera a que haya sitio para el libro de esta cuenta: el guardado, los `sent`
        bytes que manda o la versión `snap_id`, lo que más ocupe. Hasta que se suelta no
        se espera a la red: `_send_json` guarda la respuesta y sale después."""
        self._wait_turn(_small_books)
        con = db()
        size = max(sent, con.execute(
            "SELECT COALESCE(MAX(LENGTH(CAST(data AS BLOB))), 0) FROM ("
            "SELECT data FROM user_data WHERE user_id = ? UNION ALL"
            " SELECT data FROM data_snapshots WHERE id = ? AND user_id = ?)",
            (user_id, snap_id, user_id)).fetchone()[0])
        con.close()
        self._hold(size)
        if size > BIG_BOOK:
            self._end_turn()
            self._wait_turn(_big_books)

    def _wait_turn(self, turns):
        if not turns.acquire(timeout=BOOK_WAIT):
            raise ServerBusy()
        self._turn = turns

    def _end_turn(self):
        if self._turn is not None:
            self._turn.release()
            self._turn = None

    def _hold(self, size):
        """Cuenta un libro de `size` bytes entre los que tiene en curso este cliente, hasta
        que acabe la petición. Sin tope, bastaba con dejar muchos a medias."""
        client, held = self._held or ("libros:" + self.client_ip(), 0)
        if size <= held:
            return
        if not self.server.enter(client, size - held, CLIENT_BOOKS):
            raise ServerBusy()
        self._held = (client, size)

    def _read_book(self, user_id):
        """El JSON con un libro: el único cuerpo grande, y solo de quien ya ha entrado
        (S-69). El turno se pide después de recibirlo, para que una conexión lenta no
        haga esperar a nadie."""
        raw = None
        if self._length <= BOOK_BODY:
            self._hold(self._length)
            raw = self._read_body()
        self._take_turn(user_id, sent=len(raw or b""))
        return self._parse_body(raw, parse_json_exact)

    def _api_get_data(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        row = con.execute("SELECT etag FROM user_data WHERE user_id = ?",
                          (user["id"],)).fetchone()
        con.close()
        if row and row["etag"] and self._etag_matches(
                self.headers.get("If-None-Match"), row["etag"]):
            return self._send_not_modified(row["etag"])
        self._take_turn(user["id"])
        con = db()
        row = con.execute(
            "SELECT data, etag FROM user_data WHERE user_id = ?", (user["id"],)
        ).fetchone()
        data, etag = {}, etag_of({})
        try:
            if row:
                blob, data = _read_blob(row["data"])
                etag = row["etag"] or etag_of(blob)
        except DataUnreadable as exc:
            # Responder {} haría pasar unos datos dañados por una contabilidad
            # vacía y el siguiente guardado los sobrescribiría (D-37).
            snapshot = _last_valid_snapshot(con, user["id"])
            con.close()
            self._extra = {"ETag": _raw_etag(row)}
            return self._send_json(500, {
                "error": str(exc), "code": "data_unreadable",
                "etag": _raw_etag(row), "snapshot": snapshot})
        con.close()
        self._extra = {"ETag": etag}
        # También en el cuerpo: un proxy que comprime cambia o quita la cabecera,
        # y sin la versión exacta el siguiente guardado sería un conflicto (D-129).
        self._send_json(200, {"data": data, "etag": etag}, compress=True)

    def _api_diagnose(self):
        """Diagnóstico de solo lectura de los datos del usuario autenticado."""
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        self._take_turn(user["id"])
        con = db()
        row = con.execute(
            "SELECT data FROM user_data WHERE user_id = ?", (user["id"],)
        ).fetchone()
        con.close()
        try:
            blob = parse_json_exact(row["data"]) if row else {}
        except Exception:
            return self._send_json(500, {"error": "Datos almacenados ilegibles."})
        self._send_json(200, analyze_data(blob))

    def _api_put_data(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        payload, err = _payload_of(self._read_book(user["id"]))
        if err:
            return self._send_json(400, {"error": err})
        size = len(payload.encode("utf-8"))
        new_etag = etag_of_text(payload)
        want = self.headers.get("If-Match")
        now = int(time.time())
        con = db()
        previous = con.execute(
            "SELECT data, etag FROM user_data WHERE user_id = ?",
            (user["id"],)).fetchone()
        limit = config.USER_MAX_BYTES
        if limit and size > limit and (
                previous is None or size > len(previous["data"].encode("utf-8"))):
            # Cuota por usuario (S-46): se rechaza entero, como cualquier otro
            # error; lo no guardado sigue en el navegador. Solo si el libro
            # crece: quien ya la supera puede seguir corrigiendo y borrando.
            con.close()
            return self._send_json(413, dict(config.text_with(
                "Tu libro ocupa {size} KB y el máximo de este servidor es {max} KB. "
                "No se ha guardado.", size=size // 1024, max=limit // 1024), code="quota"))
        if previous is not None and not _is_readable(previous):
            con.close()
            return self._send_json(
                500, {"error": DATA_UNREADABLE, "code": "data_unreadable"})
        try:
            # Copia automática (AD-14): el estado que se va a sobrescribir,
            # como mucho una vez por hora. Si el PUT acaba en conflicto, el
            # rollback deshace también la copia. La importación explícita usa
            # POST /api/data/snapshots antes de pisar los datos (RC-19).
            if previous is not None and _snapshot_due(con, user["id"], now):
                _take_snapshot(con, user["id"], "auto",
                               previous["data"], previous["etag"], now)
            if want:
                # UPDATE condicional atómico: si otro hilo o equipo ya cambió
                # el ETag, rowcount es 0 y se responde 409 con la copia vigente.
                cur = con.execute(
                    "UPDATE user_data SET data=?, updated_at=?, etag=?"
                    " WHERE user_id=? AND etag=?",
                    (payload, now, new_etag, user["id"], want))
                if cur.rowcount == 0:
                    row = con.execute(
                        "SELECT data, etag FROM user_data WHERE user_id=?",
                        (user["id"],)).fetchone()
                    if row is None and want == etag_of({}):
                        # La cuenta no tiene datos y el cliente parte de ahí.
                        con.execute(
                            "INSERT INTO user_data"
                            " (user_id, data, updated_at, etag) VALUES (?,?,?,?)",
                            (user["id"], payload, now, new_etag))
                        con.commit()
                    else:
                        con.rollback()
                        # Sin fila es que se borró todo desde otro equipo:
                        # crearla devolvería el libro borrado (D-97).
                        try:
                            stored = json.loads(row["data"]) if row else {}
                            current = blob_to_api(stored)
                        except Exception:
                            stored, current = {}, {}
                        cur_etag = (row["etag"] if row else None) or etag_of(stored)
                        if cur_etag == want:
                            # La columna etag estaba desincronizada (fila
                            # antigua): se repara comparando el dato real.
                            cur = con.execute(
                                "UPDATE user_data SET data=?, updated_at=?, etag=?"
                                " WHERE user_id=? AND data=?",
                                (payload, now, new_etag, user["id"], row["data"]))
                            if cur.rowcount == 0:
                                self._extra = {"ETag": cur_etag}
                                return self._send_json(409, {
                                    "error": "Tus datos cambiaron en otro lugar."
                                             " Recarga o confirma sobrescribir.",
                                    "server": current, "etag": cur_etag}, compress=True)
                            con.commit()
                        else:
                            self._extra = {"ETag": cur_etag}
                            return self._send_json(409, {
                                "error": "Tus datos cambiaron en otro lugar."
                                         " Recarga o confirma sobrescribir.",
                                "server": current, "etag": cur_etag}, compress=True)
                else:
                    con.commit()
            else:
                con.execute(
                    "INSERT INTO user_data (user_id, data, updated_at, etag)"
                    " VALUES (?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET"
                    " data=excluded.data, updated_at=excluded.updated_at,"
                    " etag=excluded.etag",
                    (user["id"], payload, now, new_etag))
                con.commit()
        finally:
            con.close()
        self._extra = {"ETag": new_etag}
        self._send_json(200, {"ok": True, "etag": new_etag})

    # -- snapshots de datos (P-F2) --
    def _api_snapshots(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        rows = con.execute(
            "SELECT id, created_at, reason, length(CAST(data AS BLOB)) AS size FROM data_snapshots"
            " WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user["id"],)
        ).fetchall()
        con.close()
        self._send_json(200, {"snapshots": [_snapshot_meta(r) for r in rows]})

    def _api_snapshot_create(self):
        """Copia explícita del estado actual antes de pisarlo: al importar
        (RC-19) o al resolver un conflicto a favor de este equipo (D-98). Con
        `data`, de lo que ese equipo va a descartar, que aquí no está (D-103)."""
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_book(user["id"])
        if not self._length:
            body = {}
        # Un cuerpo ilegible no es «sin cuerpo»: se copiaba lo del servidor y se daba por
        # guardado lo que ese equipo iba a descartar (D-152).
        if not isinstance(body, dict):
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        reason = str(body.get("reason") or "import").strip().lower()
        if reason not in ("import", "conflict"):
            return self._send_json(400, {"error": "Motivo de copia no válido."})
        sent = None
        if "data" in body:
            # Las mismas reglas y la misma cuota que al guardar.
            sent, err = _payload_of(body.pop("data"))
            if err:
                return self._send_json(400, {"error": err})
        con = db()
        row = con.execute(
            "SELECT data, etag FROM user_data WHERE user_id = ?", (user["id"],)
        ).fetchone()
        if sent:
            size, stored = [len(text.encode("utf-8"))
                            for text in (sent, row["data"] if row else "")]
            if config.USER_MAX_BYTES and size > max(config.USER_MAX_BYTES, stored):
                con.close()
                return self._send_json(413, {
                    "error": "La copia no cabe en el historial.", "code": "quota"})
            row = {"data": sent, "etag": None}
        now = int(time.time())
        snap_id = _take_snapshot(con, user["id"], reason,
                                 row["data"] if row else None,
                                 row["etag"] if row else None, now)
        con.commit()
        con.close()
        if snap_id is None:
            return self._send_json(200, {"ok": True, "created": False})
        self._audit("snapshot_create", user["id"], reason)
        self._send_json(200, {"ok": True, "created": True,
                              "snapshot": {"id": snap_id, "created_at": now,
                                           "reason": reason}})

    def _api_snapshot_restore(self, snap_id):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json() or {}
        want = (self.headers.get("If-Match") or "").strip()
        if not want:
            return self._send_json(428, {
                "error": "Falta la versión actual de los datos (If-Match)."
                         " Recarga la página e inténtalo de nuevo."})
        self._take_turn(user["id"], snap_id=snap_id)
        con = db()
        snap = con.execute(
            "SELECT * FROM data_snapshots WHERE id = ? AND user_id = ?",
            (snap_id, user["id"])).fetchone()
        if snap is None:
            con.close()
            return self._send_json(404, {"error": "Esa versión no existe."})
        cur = con.execute(
            "SELECT data, etag FROM user_data WHERE user_id = ?", (user["id"],)
        ).fetchone()
        cur_damaged = False
        try:
            cur_blob = _read_blob(cur["data"])[0] if cur else {}
            cur_etag = (cur["etag"] or etag_of(cur_blob)) if cur else etag_of({})
        except DataUnreadable:
            cur_blob, cur_etag, cur_damaged = {}, _raw_etag(cur), True
        if want != cur_etag:
            try:
                current = blob_to_api(cur_blob)
            except Exception:
                current = {}
            con.close()
            self._extra = {"ETag": cur_etag}
            return self._send_json(409, {
                "error": "Los datos cambiaron desde que abriste el historial."
                         " Recarga la página e inténtalo de nuevo.",
                "server": current, "etag": cur_etag})
        try:
            # Una copia antigua puede tener lo que hoy se rechaza (D-63).
            blob = repair_data(parse_json_exact(snap["data"]))
            api = blob_to_api(blob)
        except Exception:
            con.close()
            return self._send_json(500, {"error": "La copia guardada no es legible."})
        if not _blob_has_data(blob):
            con.close()
            return self._send_json(
                500, {"error": "La copia guardada no contiene datos contables."})
        if validate_data(api):
            con.close()
            return self._send_json(
                500, {"error": "La copia guardada no supera la validación contable."})
        # Sustituye todo el libro: pide el código si la cuenta lo usa (N-10).
        if not self._second_factor(user, body.get("code")):
            con.close()
            return None
        now = int(time.time())
        # Siempre se guarda el estado actual antes de restaurar (AD-14); si la
        # restauración falla a mitad, el rollback deja intacto el estado.
        if cur_damaged:
            # Se conserva el original tal cual, por si se puede recuperar algo.
            con.execute(
                "INSERT INTO data_snapshots (user_id, created_at, reason, etag, data)"
                " VALUES (?,?,?,?,?)",
                (user["id"], now, "damaged", cur_etag, cur["data"]))
            _prune_snapshots(con, user["id"])
        elif cur is not None:
            _take_snapshot(con, user["id"], "restore", cur["data"], cur["etag"], now)
        payload = dump_blob(blob)
        new_etag = etag_of_text(payload)  # el anterior deja de ser válido (RC-21)
        if cur is None:
            # Sin fila previa el ETag de referencia es el de un estado vacío.
            res = con.execute(
                "INSERT INTO user_data (user_id, data, updated_at, etag)"
                " VALUES (?,?,?,?) ON CONFLICT(user_id) DO NOTHING",
                (user["id"], payload, now, new_etag))
        else:
            # UPDATE condicional atómico: si otro equipo cambió los datos entre
            # la lectura y la escritura, no se restaura y se responde 409.
            res = con.execute(
                "UPDATE user_data SET data=?, updated_at=?, etag=?"
                " WHERE user_id = ? AND " + ("data = ?" if cur_damaged else "etag = ?"),
                (payload, now, new_etag, user["id"],
                 cur["data"] if cur_damaged else cur_etag))
        if res.rowcount == 0:
            con.rollback()  # deshace también la copia 'restore'
            row = con.execute(
                "SELECT data, etag FROM user_data WHERE user_id = ?",
                (user["id"],)).fetchone()
            try:
                latest = json.loads(row["data"]) if row else {}
                latest_etag = (row["etag"] or etag_of(latest)) if row else etag_of({})
                current = blob_to_api(latest)
            except Exception:
                latest_etag, current = etag_of({}), {}
            con.close()
            self._extra = {"ETag": latest_etag}
            return self._send_json(409, {
                "error": "Los datos cambiaron desde que abriste el historial."
                         " Recarga la página e inténtalo de nuevo.",
                "server": current, "etag": latest_etag})
        con.commit()
        con.close()
        self._audit("snapshot_restore", user["id"], snap_id)
        self._extra = {"ETag": new_etag}
        self._send_json(200, {"ok": True, "etag": new_etag})

    def _api_snapshot_download(self, snap_id):
        """JSON decimal importable, con el mismo contrato que el export."""
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        self._take_turn(user["id"], snap_id=snap_id)
        con = db()
        snap = con.execute(
            "SELECT created_at, data FROM data_snapshots WHERE id = ? AND user_id = ?",
            (snap_id, user["id"])).fetchone()
        con.close()
        if snap is None:
            return self._send_json(404, {"error": "Esa versión no existe."})
        try:
            body = dict(blob_to_api(parse_json_exact(snap["data"])))
        except Exception:
            return self._send_json(500, {"error": "La copia guardada no es legible."})
        body["schema_version"] = 2
        body["amount_unit"] = "decimal"
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime(snap["created_at"]))
        self._extra = {
            "Content-Disposition":
                'attachment; filename="neverred-version-%s.json"' % stamp}
        self._send_json(200, body, compress=True)

    def _api_delete_data(self):
        """«Borrar todo» (RC-18): datos y snapshots se borran juntos o nada.

        Exige la contraseña, y el código si la cuenta lo usa, como borrar la
        cuenta, y deja una sola versión con lo borrado para poder deshacerlo
        desde el historial (D-85)."""
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        if not self._password_ok(user, body, "wipe_denied") \
                or not self._second_factor(user, body.get("code")):
            return None
        self._take_turn(user["id"])
        con = db()
        previous = con.execute("SELECT data, etag FROM user_data WHERE user_id = ?",
                               (user["id"],)).fetchone()
        con.execute("DELETE FROM data_snapshots WHERE user_id = ?", (user["id"],))
        con.execute("DELETE FROM user_data WHERE user_id = ?", (user["id"],))
        if previous is not None:
            _take_snapshot(con, user["id"], "wipe", previous["data"], previous["etag"],
                           int(time.time()))
        con.commit()
        con.close()
        self._audit("wipe", user["id"])
        self._send_json(200, {"ok": True, "etag": etag_of({})})
