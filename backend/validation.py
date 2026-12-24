"""Validación y reparación de los datos contables.

Mismas reglas que js/core/document.mjs (validateDocument y repairDocument);
frontend/tests/document.test.mjs comprueba que coinciden.
"""
import re
from datetime import date as _date

from money import AmountError, cents_of

# Los IDs acaban en atributos `data-*` del HTML: se restringen a un alfabeto
# seguro para que ni un backup manipulado pueda inyectar marcado.
# Siempre con `fullmatch`: `$` también admite un salto de línea final (D-63).
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
CURRENCY_RE = re.compile(r"[A-Z]{3}")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MONTH_RE = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")  # D-87: sin meses 00 ni 13


# ---------------- Validación de datos contables ----------------
VALID_TYPES = ("Activo", "Pasivo", "Patrimonio", "Ingreso", "Gasto")


def _validate_lines(lines, ids):
    """Devuelve (debe, haber, error) en céntimos enteros."""
    if not isinstance(lines, list) or len(lines) < 2:
        return 0, 0, "Todo asiento necesita al menos 2 líneas."
    d = h = 0
    for l in lines:
        if not isinstance(l, dict):
            return 0, 0, "Línea de asiento inválida."
        # Una lista o un objeto no se pueden buscar en `ids`: era un 500 (D-99).
        if not isinstance(l.get("accountId"), str) or l["accountId"] not in ids:
            return 0, 0, "Línea con cuenta desconocida."
        try:
            db = cents_of(l.get("debit", 0))
            cr = cents_of(l.get("credit", 0))
        except AmountError as exc:
            return 0, 0, str(exc)
        if db < 0 or cr < 0:
            return 0, 0, "Importes inválidos en un asiento."
        if db > 0 and cr > 0:
            return 0, 0, "Una línea no puede tener debe y haber."
        if db == 0 and cr == 0:
            return 0, 0, "Línea sin importe."
        d, h = d + db, h + cr
    if d != h or d <= 0:
        return 0, 0, "Asiento descuadrado: debe ≠ haber."
    return d, h, None


NO_DESC = "Sin descripción"


def _no_final_break(value):
    return value[:-1] if isinstance(value, str) and value.endswith("\n") else value


def repair_data(data):
    """Repara lo que aceptaban versiones anteriores y `validate_data` ya no.

    Modifica y devuelve el documento (de la API o el blob). Mismas reglas que
    `repairDocument()` de js/core/document.mjs, que es quien avisa al usuario.
    Nunca toca importes ni cuentas.
    """
    if not isinstance(data, dict):
        return data

    def items(field):
        value = data.get(field)
        return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []

    def clean(item, *fields):
        for field in fields:
            if field in item:
                item[field] = _no_final_break(item[field])

    clean(data, "currency")
    for item in items("accounts"):
        clean(item, "id")
    for item in items("entries") + items("recurring"):
        clean(item, "id", "date", "lastRun")
        lines = item.get("lines")
        for line in lines if isinstance(lines, list) else []:
            if isinstance(line, dict):
                clean(line, "accountId")
    for e in items("entries"):
        desc = e.get("desc")
        if not isinstance(desc, str):
            number = isinstance(desc, (int, float)) and not isinstance(desc, bool)
            e["desc"] = str(desc) if number else NO_DESC
    recurring = items("recurring")
    used = {r["id"] for r in recurring if isinstance(r.get("id"), str)}
    for i, r in enumerate(recurring, 1):
        if r.get("id") is None:
            n = i
            while "plantilla-%d" % n in used:
                n += 1
            r["id"] = "plantilla-%d" % n
            used.add(r["id"])
        if r.get("day") is True:
            r["day"] = 1
        if "lastRun" in r and r["lastRun"] is None:
            del r["lastRun"]
        # Un mes imposible (2026-13) se aceptaba hasta la 2.11.0 (D-87). Sin
        # marca se genera solo el mes en curso, como ya hacía pendingMonths.
        last = r.get("lastRun")
        if isinstance(last, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}", last) \
                and not MONTH_RE.fullmatch(last):
            del r["lastRun"]
    if isinstance(data.get("budgets"), dict):
        known = {a.get("id") for a in items("accounts") if isinstance(a.get("id"), str)}
        budgets = {_no_final_break(k): v for k, v in data["budgets"].items()}
        data["budgets"] = {k: v for k, v in budgets.items() if k in known}
    return data


def validate_data(body):
    """Valida la contabilidad antes de guardarla. None = válido, str = error."""
    if not isinstance(body, dict):
        return "Cuerpo JSON inválido."
    accounts = body.get("accounts", [])
    entries = body.get("entries", [])
    if not isinstance(accounts, list) or not isinstance(entries, list):
        return "Formato de datos inválido."
    seq = body.get("seq")
    if seq is not None and (not isinstance(seq, int) or isinstance(seq, bool) or seq < 1):
        return "Secuencia inválida."
    version = body.get("schema_version")
    if version is not None and (
            not isinstance(version, int) or isinstance(version, bool)
            or version not in (1, 2)):
        return "Versión de formato no soportada."
    # La API siempre habla en decimales; el blob interno en céntimos. Una
    # unidad distinta solo puede venir de un cliente que no es 2.8.0/2.9.0.
    unit = body.get("amount_unit")
    if unit is not None and unit != "decimal":
        return "Unidad de importe no soportada."
    currency = body.get("currency")
    if currency is not None and (
            not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency)):
        return "Divisa inválida: %r." % (currency,)
    ids = set()
    for a in accounts:
        if not isinstance(a, dict):
            return "Cuenta inválida."
        if not isinstance(a.get("id"), str) or not a["id"]:
            return "Cuenta sin identificador."
        if not ID_RE.fullmatch(a["id"]):
            return "Identificador de cuenta inválido: %r." % (a["id"],)
        if a["id"] in ids:
            return "Identificador de cuenta duplicado: %r." % (a["id"],)
        if a.get("type") not in VALID_TYPES:
            return "Tipo de cuenta inválido: %r." % (a.get("type"),)
        if not isinstance(a.get("name"), str) or not a["name"].strip():
            return "Cuenta sin nombre."
        if "code" in a and not isinstance(a["code"], str):
            return "Código de cuenta inválido."
        ids.add(a["id"])
    entry_ids = set()
    for e in entries:
        if not isinstance(e, dict):
            return "Asiento inválido."
        if not isinstance(e.get("id"), str) or not ID_RE.fullmatch(e["id"]):
            return "Asiento sin identificador válido."
        if e["id"] in entry_ids:
            return "Identificador de asiento duplicado: %r." % (e["id"],)
        entry_ids.add(e["id"])
        if not isinstance(e.get("date"), str) or not DATE_RE.fullmatch(e["date"]):
            return "Fecha inválida en un asiento."
        try:
            _date(*map(int, e["date"].split("-")))
        except ValueError:
            return "Fecha inexistente en un asiento."
        if not isinstance(e.get("desc"), str):
            return "Asiento sin descripción."
        _, _, err = _validate_lines(e.get("lines"), ids)
        if err:
            return err
    budgets = body.get("budgets", {})
    if not isinstance(budgets, dict):
        return "Presupuestos inválidos."
    for k, v in budgets.items():
        if not isinstance(k, str):
            return "Presupuesto inválido."
        try:
            amount = cents_of(v)
        except AmountError as exc:
            return str(exc)
        if amount < 0:
            return "Presupuesto inválido."
    rec = body.get("recurring", [])
    if not isinstance(rec, list):
        return "Recurrentes inválidos."
    rec_ids = set()
    for r in rec:
        if not isinstance(r, dict):
            return "Plantilla recurrente inválida."
        # Sin identificador, la plantilla no se podría quitar desde la interfaz.
        if not isinstance(r.get("id"), str) or not ID_RE.fullmatch(r["id"]):
            return "Plantilla recurrente sin identificador válido."
        if r["id"] in rec_ids:
            return "Identificador de plantilla duplicado: %r." % (r["id"],)
        rec_ids.add(r["id"])
        if not isinstance(r.get("desc"), str) or not r["desc"].strip():
            return "Plantilla recurrente sin descripción."
        if type(r.get("day")) is not int or not 1 <= r["day"] <= 28:  # True es int
            return "Día inválido en plantilla recurrente."
        if "lastRun" in r and (not isinstance(r["lastRun"], str) or
                               not MONTH_RE.fullmatch(r["lastRun"])):
            return "Marca de generación inválida."
        _, _, err = _validate_lines(r.get("lines"), ids)
        if err:
            return err
    return None
