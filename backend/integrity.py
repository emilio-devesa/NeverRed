"""Diagnóstico de integridad contable (solo lectura).

Detecta:
- IDs duplicados de cuentas, asientos y plantillas recurrentes.
- Importes con más de dos decimales.
- Asientos descuadrados con comparación exacta (sin redondear).
- Versiones de formato desconocidas o estructuras inválidas.
- Cualquier otra cosa que `validate_data` rechazaría al guardar.

No modifica nada. Lo usan el CLI `diagnose_data.py` y `GET /api/diagnose`.
"""
import copy
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from validation import repair_data, validate_data
from money import (
    MAX_CENTS,
    TOO_BIG,
    AmountError,
    amount_decimal,
    amount_text,
    blob_to_api,
    decimal_places,
    schema_version_of,
)

DUP_KINDS = (("account", "accounts"), ("entry", "entries"),
             ("recurring", "recurring"))


def analyze_data(data):
    """Devuelve un informe serializable con todos los hallazgos."""
    report = {
        "schema_version": None,
        "ok": True,
        "duplicate_ids": [],
        "subcent_amounts": [],
        "unbalanced_entries": [],
        "invalid_amounts": [],
        "invalid_structure": [],
        "invalid_content": [],
        "unsupported_schema": False,
    }
    if not isinstance(data, dict):
        report["ok"] = False
        report["invalid_structure"].append({"reason": "El dato no es un objeto."})
        return report

    version = schema_version_of(data)
    report["schema_version"] = version
    if version not in (1, 2):
        report["unsupported_schema"] = True
        report["ok"] = False
    if version == 2 and data.get("amount_unit") == "decimal":
        version = 1  # una exportación: misma versión, pero importes decimales

    for kind, field in DUP_KINDS:
        items = data.get(field)
        if items is None:
            continue
        if not isinstance(items, list):
            report["invalid_structure"].append({"field": field})
            continue
        seen = {}
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                report["invalid_structure"].append(
                    {"field": field, "index": index})
                continue
            item_id = item.get("id")
            if isinstance(item_id, str) and item_id:
                seen.setdefault(item_id, []).append(index)
        for item_id, indexes in seen.items():
            if len(indexes) > 1:
                report["duplicate_ids"].append({
                    "kind": kind, "id": item_id,
                    "count": len(indexes), "indexes": indexes,
                })

    entries = data.get("entries")
    if isinstance(entries, list):
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            entry_id = entry.get("id") or "#%d" % index
            lines = entry.get("lines")
            if not isinstance(lines, list):
                report["invalid_structure"].append(
                    {"field": "entries.lines", "id": entry_id})
                continue
            debit = Decimal(0)
            credit = Decimal(0)
            for line_index, line in enumerate(lines):
                if not isinstance(line, dict):
                    report["invalid_structure"].append(
                        {"field": "entries.lines", "id": entry_id,
                         "line": line_index})
                    continue
                for field in ("debit", "credit"):
                    raw = line.get(field, 0)
                    try:
                        amount = _amount_for_version(raw, version)
                        if amount < 0:
                            raise AmountError("Importe negativo.")
                    except AmountError as exc:
                        report["invalid_amounts"].append({
                            "kind": "entry", "id": entry_id,
                            "line": line_index, "field": field,
                            "amount": str(raw), "error": str(exc),
                        })
                        continue
                    if field == "debit":
                        debit += amount
                    else:
                        credit += amount
                    if version == 1:
                        _check_subcent(report, amount, "entry", entry_id,
                                       entry_index=index, line=line_index,
                                       field=field)
            if debit != credit:
                report["unbalanced_entries"].append({
                    "id": entry_id,
                    "entry_index": index,
                    "debit": amount_text(debit),
                    "credit": amount_text(credit),
                    "difference": amount_text(debit - credit),
                })

    budgets = data.get("budgets")
    if isinstance(budgets, dict):
        for key, raw in budgets.items():
            try:
                amount = _amount_for_version(raw, version)
            except AmountError as exc:
                report["invalid_amounts"].append({
                    "kind": "budget", "id": str(key), "field": "value",
                    "amount": str(raw), "error": str(exc),
                })
                continue
            if amount < 0:
                report["invalid_amounts"].append({
                    "kind": "budget", "id": str(key), "field": "value",
                    "amount": str(raw), "error": "Presupuesto negativo.",
                })
            if version == 1:
                _check_subcent(report, amount, "budget", key, field="value")

    if not report["unsupported_schema"]:
        _check_content(report, data, version)
    report["ok"] = not _has_findings(report)
    return report


def _has_findings(report):
    return any(report[k] for k in (
        "duplicate_ids", "subcent_amounts", "unbalanced_entries",
        "invalid_amounts", "invalid_structure", "invalid_content",
        "unsupported_schema"))


def _check_content(report, data, version):
    """Todo lo que el servidor rechazaría al guardar, con su sitio (D-71).

    Usa el propio `validate_data`, elemento a elemento, para que el diagnóstico
    no pueda dar por bueno lo que luego no se guarda. Lo que se corrige solo al
    entrar (`repair_data`) no se señala, ni se repite lo ya anotado.
    """
    try:
        doc = repair_data(copy.deepcopy(data))
        if version == 2:
            doc = blob_to_api(doc)
        error = validate_data(doc)
    except Exception:
        if not _has_findings(report):
            report["invalid_content"].append(
                {"reason": "Los datos no se pueden convertir."})
        return
    if error is None:
        return

    def items(field):
        value = doc.get(field)
        return value if isinstance(value, list) else []

    known = {str(item.get("id")) for kind in (
        "unbalanced_entries", "invalid_amounts", "subcent_amounts",
        "invalid_structure") for item in report[kind]}
    ids = {a["id"] for a in items("accounts")
           if isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"]}
    # Cuentas de referencia válidas: un fallo de la cuenta se señala una vez,
    # no en cada asiento que la usa.
    refs = [{"id": i, "name": "x", "type": "Activo"} for i in ids
            if validate_data({"accounts": [{"id": i, "name": "x", "type": "Activo"}]}) is None]
    for field, base in (("accounts", []), ("entries", refs), ("recurring", refs)):
        for index, item in enumerate(items(field)):
            if not isinstance(item, dict):
                continue  # ya está en invalid_structure
            item_id = item.get("id") or "#%d" % index
            if field == "entries" and str(item_id) in known:
                continue
            probe = {"accounts": base}
            probe[field] = [item]
            reason = validate_data(probe)
            if reason:
                report["invalid_content"].append({
                    "field": field, "index": index, "id": str(item_id),
                    "reason": reason})
    if not _has_findings(report):
        report["invalid_content"].append({"reason": error})


def _amount_for_version(raw, version):
    """En v2 el importe debe ser un entero de céntimos; en v1, decimal."""
    if version == 2:
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise AmountError("Se esperaban céntimos enteros.")
        if abs(raw) > MAX_CENTS:
            raise AmountError(TOO_BIG)
        return Decimal(raw) / 100
    amount = amount_decimal(raw)
    if abs(amount) * 100 > MAX_CENTS:
        raise AmountError(TOO_BIG)
    return amount


def _check_subcent(report, amount, kind, item_id, **extra):
    if decimal_places(amount) <= 2:
        return
    down = int(amount.scaleb(2).to_integral_value(rounding=ROUND_FLOOR))
    up = int(amount.scaleb(2).to_integral_value(rounding=ROUND_CEILING))
    finding = {
        "kind": kind, "id": str(item_id), "amount": amount_text(amount),
        "cents_down": down, "cents_up": up,
    }
    finding.update(extra)
    report["subcent_amounts"].append(finding)


def repair_duplicate_ids(data):
    """Repara IDs duplicados de asientos y recurrentes con sufijos deterministas.

    No toca cuentas: un cambio de ID de cuenta exigiría reescribir las líneas
    que la referencian y puede ocultar un problema mayor. El diagnóstico las
    lista y la migración se detiene para ese usuario.
    """
    out = copy.deepcopy(data)
    changes = []
    for kind, field in (("entry", "entries"), ("recurring", "recurring")):
        items = out.get(field)
        if not isinstance(items, list):
            continue
        # Todos los IDs existentes quedan reservados: un ID previo no se
        # renombra nunca, aunque coincida con el sufijo elegido para otro.
        used = {item.get("id") for item in items
                if isinstance(item, dict) and isinstance(item.get("id"), str)
                and item["id"]}
        seen = set()
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            current = item.get("id")
            if not isinstance(current, str) or not current:
                continue
            if current not in seen:
                seen.add(current)
                continue
            new_id = _unique_id(current, used)
            item["id"] = new_id
            used.add(new_id)
            changes.append({
                "kind": kind, "index": index,
                "old": current, "new": new_id,
            })
    return out, changes


def _unique_id(base, used):
    suffix = 2
    while True:
        tail = "-r%d" % suffix
        candidate = base[:max(1, 64 - len(tail))] + tail
        if candidate not in used:
            return candidate
        suffix += 1


def fix_entry_balance(data):
    """Indica si todos los asientos están cuadrados tras resolver importes."""
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return True
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        debit = Decimal(0)
        credit = Decimal(0)
        for line in entry.get("lines") or []:
            if not isinstance(line, dict):
                continue
            try:
                debit += amount_decimal(line.get("debit", 0))
                credit += amount_decimal(line.get("credit", 0))
            except AmountError:
                return False
        if debit != credit:
            return False
    return True


def has_blocking_findings(report):
    """Hallazgos que exigen revisión manual antes de convertir el usuario.

    Los subcéntimos y los descuadres no bloquean: la migración los resuelve de
    forma interactiva. Las cuentas duplicadas, los importes no convertibles y
    las estructuras inválidas sí, porque no hay una reparación segura.
    """
    return bool(
        report["invalid_amounts"] or report["invalid_structure"]
        or report["unsupported_schema"]
        or any(d["kind"] == "account" for d in report["duplicate_ids"])
    )
