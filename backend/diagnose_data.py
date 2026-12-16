#!/usr/bin/env python3
"""Diagnóstico de integridad contable de solo lectura (D-11a).

Uso:
    python3 backend/diagnose_data.py --db backend/neverred.db
    python3 backend/diagnose_data.py --json neverred-2026-01-01.json
    python3 backend/diagnose_data.py --db copia.db --format json

Salida legible por defecto; `--format json` imprime el mismo informe en JSON.
Código de salida: 0 sin hallazgos, 1 con hallazgos, 2 error de uso o lectura.
Nunca escribe en la base de datos ni en el JSON de entrada.
"""
import argparse
import json
import os
import sqlite3
import sys

from integrity import analyze_data
from money import parse_json_exact


def _read_db(path, user=None):
    if not os.path.isfile(path):
        raise SystemExit("No existe la BD: %s" % path)
    con = sqlite3.connect(
        "file:%s?mode=ro" % os.path.abspath(path), uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    try:
        sql = "SELECT user_id, data FROM user_data"
        args = ()
        if user is not None:
            sql += " WHERE user_id = ?"
            args = (user,)
        rows = con.execute(sql + " ORDER BY user_id", args).fetchall()
    finally:
        con.close()
    result = []
    for row in rows:
        try:
            data = parse_json_exact(row["data"])
        except Exception as exc:
            result.append({
                "user_id": row["user_id"],
                "ok": False,
                "error": "JSON ilegible: %s" % exc,
            })
            continue
        report = analyze_data(data)
        report["user_id"] = row["user_id"]
        result.append(report)
    return result


def _read_json(path):
    if not os.path.isfile(path):
        raise SystemExit("No existe el JSON: %s" % path)
    with open(path, "r", encoding="utf-8") as fh:
        data = parse_json_exact(fh.read())
    return [analyze_data(data)]


def _print_findings(report, prefix="  "):
    for item in report["duplicate_ids"]:
        print("%s- ID duplicado %s %r x%d (índices %s)" % (
            prefix, item["kind"], item["id"], item["count"], item["indexes"]))
    for item in report["subcent_amounts"]:
        print("%s- subcéntimo %s %r %s=%s" % (
            prefix, item["kind"], item["id"], item.get("field", ""),
            item["amount"]))
    for item in report["unbalanced_entries"]:
        print("%s- descuadre asiento %r: debe %s ≠ haber %s (%s)" % (
            prefix, item["id"], item["debit"], item["credit"],
            item["difference"]))
    for item in report["invalid_amounts"]:
        print("%s- importe inválido %s %r: %s" % (
            prefix, item["kind"], item["id"], item["error"]))
    for item in report["invalid_structure"]:
        print("%s- estructura inválida: %s" % (prefix, item))
    for item in report["invalid_content"]:
        print("%s- %s%s" % (prefix, item["reason"], (
            " (%s %r)" % (item["field"], item["id"]) if "id" in item else "")))
    if report["unsupported_schema"]:
        print("%s- versión de formato desconocida." % prefix)


def _summary(report):
    return ("schema=%s duplicados=%d subcéntimos=%d descuadres=%d"
            " inválidos=%d" % (
                report["schema_version"],
                len(report["duplicate_ids"]),
                len(report["subcent_amounts"]),
                len(report["unbalanced_entries"]),
                len(report["invalid_amounts"])
                + len(report["invalid_structure"])
                + len(report["invalid_content"])
                + (1 if report["unsupported_schema"] else 0)))


def main():
    ap = argparse.ArgumentParser(
        description="Diagnóstico de integridad contable (solo lectura).")
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--db", help="base de datos SQLite a inspeccionar")
    source.add_argument("--json", help="export JSON a inspeccionar")
    ap.add_argument("--user", type=int, default=None,
                    help="limita el diagnóstico a un user_id")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    args = ap.parse_args()

    try:
        if args.db:
            reports = _read_db(args.db, args.user)
            source_name = args.db
        else:
            reports = _read_json(args.json)
            source_name = args.json
    except (OSError, sqlite3.Error) as exc:
        print("Error leyendo %s: %s" % (args.db or args.json, exc),
              file=sys.stderr)
        return 2

    if args.format == "json":
        payload = {"source": source_name, "results": reports}
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print("Diagnóstico de %s" % source_name)
        if not reports:
            print("  Sin filas de datos.")
        for report in reports:
            label = ("usuario %s" % report["user_id"]
                     if "user_id" in report else "datos")
            if "error" in report:
                print("%s: %s" % (label, report["error"]))
                continue
            print("%s: %s%s" % (
                label, _summary(report),
                "" if report["ok"] else "  <-- requiere atención"))
            _print_findings(report)
        print("Solo lectura: no se ha modificado nada.")

    return 0 if all(r.get("ok") for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
