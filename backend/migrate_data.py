#!/usr/bin/env python3
"""Migración explícita de los datos contables al formato 2 (céntimos).

Uso:
    python3 backend/migrate_data.py --db backend/neverred.db            # dry-run
    python3 backend/migrate_data.py --db backend/neverred.db --apply    # migra

Garantías:
- Dry-run de solo lectura (`mode=ro` + `query_only`), sin backup ni escrituras.
- `--apply` exige una copia previa verificada con `PRAGMA integrity_check`.
- Cada usuario se actualiza en una transacción y con `WHERE data=?`, para no
  pisar un cambio concurrente. Detén el servidor antes de migrar.
- Los IDs duplicados de asientos/recurrentes se reparan con sufijos
  deterministas; las cuentas duplicadas no se tocan (requieren revisión).
- Los importes con más de dos decimales y los asientos descuadrados se
  resuelven de forma interactiva, valor por valor. Nunca se redondean solos.
  Sin terminal interactiva, ese usuario se deja intacto y se informa.
"""
import argparse
import os
import sqlite3
import sys
import time

import backup
from integrity import (
    analyze_data,
    fix_entry_balance,
    has_blocking_findings,
    repair_duplicate_ids,
)
from money import (
    AmountError,
    amount_decimal,
    amount_text,
    api_data_to_blob,
    decimal_places,
    dump_blob,
    parse_json_exact,
    schema_version_of,
)
from schema import etag_of


class Reporter:
    """Salida por pantalla y, opcionalmente, a un fichero 0600."""

    def __init__(self, path=None):
        self.fd = None
        if path:
            self.fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

    def line(self, text=""):
        print(text)
        if self.fd is not None:
            os.write(self.fd, (text + "\n").encode("utf-8"))

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def _open_readonly(path):
    con = sqlite3.connect(
        "file:%s?mode=ro" % os.path.abspath(path), uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    return con


def _rows(con, user=None):
    sql = "SELECT user_id, data FROM user_data"
    args = ()
    if user is not None:
        sql += " WHERE user_id = ?"
        args = (user,)
    return con.execute(sql + " ORDER BY user_id", args).fetchall()


def _integrity(path):
    con = sqlite3.connect(path, timeout=30)
    try:
        rows = con.execute("PRAGMA integrity_check").fetchall()
    finally:
        con.close()
    return "ok" if rows and rows[0][0] == "ok" else "; ".join(
        str(row[0]) for row in rows)


def _entry_totals(entry):
    debit = credit = 0
    for line in entry.get("lines") or []:
        if not isinstance(line, dict):
            continue
        try:
            debit += amount_decimal(line.get("debit", 0))
            credit += amount_decimal(line.get("credit", 0))
        except AmountError:
            continue
    return debit, credit


def _ask_amount(finding):
    """Pregunta por un importe subcéntimo. Devuelve Decimal o None (saltar)."""
    if finding["kind"] == "budget":
        label = "presupuesto %s" % finding["id"]
    else:
        label = "asiento %s, línea %s, %s" % (
            finding["id"], finding["line"], finding["field"])
    down = finding["cents_down"]
    up = finding["cents_up"]
    while True:
        try:
            answer = input(
                "  %s = %s  [d] bajar a %.2f  [u] subir a %.2f"
                "  [e] escribir importe  [s] saltar usuario: "
                % (label, finding["amount"], down / 100, up / 100)).strip().lower()
        except EOFError:
            return None
        if answer in ("d", "bajar"):
            return amount_decimal("%.2f" % (down / 100))
        if answer in ("u", "subir"):
            return amount_decimal("%.2f" % (up / 100))
        if answer in ("s", "saltar"):
            return None
        if answer in ("e", "escribir"):
            try:
                raw = input("    importe (máx. 2 decimales): ").strip()
                value = amount_decimal(raw)
            except (EOFError, AmountError) as exc:
                print("    importe inválido: %s" % exc)
                continue
            if value < 0:
                print("    el importe no puede ser negativo.")
                continue
            if decimal_places(value) > 2:
                print("    máximo dos decimales.")
                continue
            return value
        print("    opción no válida.")


def _adjust_entry(entry):
    """Ajusta un asiento descuadrado con confirmación explícita."""
    while True:
        debit, credit = _entry_totals(entry)
        if debit == credit:
            return True
        print("  asiento %s sigue descuadrado: debe %s ≠ haber %s" % (
            entry.get("id"), amount_text(debit), amount_text(credit)))
        lines = entry.get("lines") or []
        for index, line in enumerate(lines):
            if isinstance(line, dict):
                print("    [%d] %s  debe=%s  haber=%s" % (
                    index, line.get("accountId"),
                    amount_text(line.get("debit", 0)),
                    amount_text(line.get("credit", 0))))
        try:
            answer = input(
                "  [a]justar la línea mayor  [m]elegir línea  "
                "[r]eintentar  [s]saltar usuario: ").strip().lower()
        except EOFError:
            return False
        if answer in ("s", "saltar"):
            return False
        if answer in ("r", "reintentar"):
            continue
        if not lines:
            return False
        if answer in ("a", "ajustar"):
            diff = debit - credit
            field = "credit" if diff > 0 else "debit"
            index = max(
                range(len(lines)),
                key=lambda i: amount_decimal(lines[i].get(field, 0))
                if isinstance(lines[i], dict) else 0)
            if not isinstance(lines[index], dict):
                return False
            lines[index][field] = amount_decimal(
                lines[index].get(field, 0)) + abs(diff)
            print("  ajustada la línea %d (%s) en %s." % (
                index, lines[index].get("accountId"), amount_text(abs(diff))))
            continue
        if answer in ("m", "elegir"):
            try:
                index = int(input("    número de línea: ").strip())
                field = input("    campo [d]ebe/[h]aber: ").strip().lower()
                field = "debit" if field in ("d", "debe") else "credit"
                raw = input("    importe (máx. 2 decimales): ").strip()
                value = amount_decimal(raw)
            except (EOFError, ValueError, AmountError) as exc:
                print("    dato inválido: %s" % exc)
                continue
            if not 0 <= index < len(lines) or not isinstance(lines[index], dict):
                print("    línea fuera de rango.")
                continue
            if value < 0:
                print("    el importe no puede ser negativo.")
                continue
            if decimal_places(value) > 2:
                print("    máximo dos decimales.")
                continue
            lines[index][field] = value
            continue
        print("    opción no válida.")


def _resolve_user(data):
    """Resuelve por terminal los subcéntimos y descuadres. None si se cancela."""
    while True:
        report = analyze_data(data)
        if report["subcent_amounts"]:
            finding = report["subcent_amounts"][0]
            resolved = _ask_amount(finding)
            if resolved is None:
                return None
            if finding["kind"] == "budget":
                data["budgets"][finding["id"]] = resolved
            else:
                entry = data["entries"][finding["entry_index"]]
                entry["lines"][finding["line"]][finding["field"]] = resolved
            continue
        if report["unbalanced_entries"]:
            finding = report["unbalanced_entries"][0]
            entry = data["entries"][finding["entry_index"]]
            if not _adjust_entry(entry):
                return None
            continue
        break
    if not fix_entry_balance(data):
        return None
    return data


def _describe(report):
    return ("duplicados=%d subcéntimos=%d descuadres=%d inválidos=%d"
            % (len(report["duplicate_ids"]), len(report["subcent_amounts"]),
               len(report["unbalanced_entries"]),
               len(report["invalid_amounts"]) + len(report["invalid_structure"])
               + len(report["invalid_content"])))


def _print_findings(out, report):
    for item in report["duplicate_ids"]:
        out.line("  - ID duplicado %s %r x%d (índices %s)" % (
            item["kind"], item["id"], item["count"], item["indexes"]))
    for item in report["subcent_amounts"]:
        out.line("  - subcéntimo %s %r %s=%s" % (
            item["kind"], item["id"], item.get("field", ""), item["amount"]))
    for item in report["unbalanced_entries"]:
        out.line("  - descuadre asiento %r: debe %s ≠ haber %s (%s)" % (
            item["id"], item["debit"], item["credit"], item["difference"]))
    for item in report["invalid_amounts"]:
        out.line("  - importe inválido %s %r: %s" % (
            item["kind"], item["id"], item["error"]))
    for item in report["invalid_structure"]:
        out.line("  - estructura inválida: %s" % (item,))
    for item in report["invalid_content"]:
        out.line("  - %s%s" % (item["reason"], (
            " (%s %r)" % (item["field"], item["id"]) if "id" in item else "")))
    if report["unsupported_schema"]:
        out.line("  - versión de formato desconocida.")


def _leave_intact(out, label, report):
    out.line("%s: se deja intacto; requiere revisión manual." % label)
    _print_findings(out, report)


def main():
    ap = argparse.ArgumentParser(
        description="Migra los datos contables al formato 2 (céntimos).")
    ap.add_argument("--db", default=os.environ.get("NEVERRED_DB", ""))
    ap.add_argument("--apply", action="store_true",
                    help="escribe los cambios (por defecto, dry-run)")
    ap.add_argument("--user", type=int, default=None)
    ap.add_argument("--backup-dest", default=None)
    ap.add_argument("--report", default=None,
                    help="fichero de informe (se crea 0600)")
    args = ap.parse_args()
    if not args.db:
        raise SystemExit("Falta --db o NEVERRED_DB.")
    if not os.path.isfile(args.db):
        raise SystemExit("No existe la BD: %s" % args.db)

    out = Reporter(args.report)
    code = 0
    try:
        if not args.apply:
            con = _open_readonly(args.db)
            try:
                rows = _rows(con, args.user)
            finally:
                con.close()
            out.line("Dry-run de solo lectura sobre %s" % args.db)
            for row in rows:
                try:
                    data = parse_json_exact(row["data"])
                except Exception as exc:
                    out.line("usuario %d: JSON ilegible: %s" % (row["user_id"], exc))
                    code = 1
                    continue
                report = analyze_data(data)
                out.line("usuario %d: schema=%s %s" % (
                    row["user_id"], report["schema_version"], _describe(report)))
                _print_findings(out, report)
                if not report["ok"]:
                    code = 1
            out.line("Sin cambios. Usa --apply para migrar.")
            return code

        dest = args.backup_dest or os.path.join(
            os.path.dirname(os.path.abspath(args.db)), "backups")
        # Sin límite: migrar no puede costar la copia más antigua (D-72).
        try:
            backup_path = backup.create_backup(args.db, dest, keep=None)
        except sqlite3.DatabaseError as exc:
            raise SystemExit("La BD está dañada y no se puede copiar; no se migra. (%s)" % exc)
        status = _integrity(backup_path)
        out.line("Copia previa: %s (integrity_check=%s)" % (backup_path, status))
        if status != "ok":
            raise SystemExit("La copia no pasó integrity_check; no se migra.")
        status = _integrity(args.db)
        out.line("Integrity_check de la BD original: %s" % status)
        if status != "ok":
            raise SystemExit("La BD no pasó integrity_check; no se migra.")

        interactive = sys.stdin.isatty()
        if not interactive:
            out.line("Sin terminal interactiva: los casos dudosos se dejan intactos.")

        con = sqlite3.connect(args.db, timeout=30)
        con.execute("PRAGMA secure_delete=ON")  # como schema.db (S-71)
        con.isolation_level = None
        con.row_factory = sqlite3.Row
        try:
            rows = _rows(con, args.user)
            for row in rows:
                user_id = row["user_id"]
                old = row["data"]
                label = "usuario %d" % user_id
                try:
                    data = parse_json_exact(old)
                except Exception as exc:
                    out.line("%s: JSON ilegible (%s); se deja intacto." % (
                        label, exc))
                    code = 1
                    continue
                report = analyze_data(data)
                version = schema_version_of(data)

                if version == 2:
                    # Ya está en céntimos: solo se reparan IDs duplicados. Los
                    # descuadres de un blob v2 no se tocan aquí.
                    if (has_blocking_findings(report)
                            or report["unbalanced_entries"]):
                        _leave_intact(out, label, report)
                        code = 1
                        continue
                    data, changes = repair_duplicate_ids(data)
                    if not changes:
                        out.line("%s: ya está en formato 2; no se toca." % label)
                        continue
                    for change in changes:
                        out.line("%s: ID %s %r -> %r (índice %d)" % (
                            label, change["kind"], change["old"],
                            change["new"], change["index"]))
                    blob = data
                else:
                    if has_blocking_findings(report):
                        _leave_intact(out, label, report)
                        code = 1
                        continue
                    data, changes = repair_duplicate_ids(data)
                    for change in changes:
                        out.line("%s: ID %s %r -> %r (índice %d)" % (
                            label, change["kind"], change["old"],
                            change["new"], change["index"]))
                    report = analyze_data(data)
                    if (report["subcent_amounts"]
                            or report["unbalanced_entries"]):
                        if not interactive:
                            out.line(
                                "%s: %s; se deja intacto. Ejecuta de nuevo con "
                                "terminal interactiva." % (label, _describe(report)))
                            _print_findings(out, report)
                            code = 1
                            continue
                        resolved = _resolve_user(data)
                        if resolved is None:
                            out.line("%s: resolución cancelada; se deja "
                                     "intacto." % label)
                            code = 1
                            continue
                        data = resolved
                        report = analyze_data(data)
                        if has_blocking_findings(report):
                            _leave_intact(out, label, report)
                            code = 1
                            continue
                    try:
                        blob = api_data_to_blob(data)
                    except AmountError as exc:
                        out.line("%s: no se pudo convertir: %s" % (label, exc))
                        code = 1
                        continue

                payload = dump_blob(blob)
                new_etag = etag_of(blob)
                con.execute("BEGIN IMMEDIATE")
                cur = con.execute(
                    "UPDATE user_data SET data=?, etag=?, updated_at=?"
                    " WHERE user_id=? AND data=?",
                    (payload, new_etag, int(time.time()), user_id, old))
                if cur.rowcount == 0:
                    con.rollback()
                    out.line("%s: los datos cambiaron durante la migración; "
                             "detén el servidor y reintenta." % label)
                    code = 1
                    continue
                con.commit()
                out.line("%s: migrado a formato 2 (%s)." % (
                    label, _describe(report)))

            status = _integrity(args.db)
            out.line("Integrity_check final: %s" % status)
            if status != "ok":
                code = 1
        finally:
            con.close()
        return code
    finally:
        out.close()


if __name__ == "__main__":
    sys.exit(main())
