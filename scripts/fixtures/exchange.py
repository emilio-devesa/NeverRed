"""Pasa por el servidor de la 2.9.1 el archivo exportado por la app nativa.

Uso interno de scripts/generate-fixtures.sh. Recibe la salida de exchange.mjs y
añade el veredicto del validador y los céntimos que habría guardado.
"""
import json
import sys

sys.path.insert(0, sys.argv[1])
from auth import validate_data  # noqa: E402
from money import api_data_to_blob, parse_json_exact  # noqa: E402

VALID = {
    "schema_version": 2, "amount_unit": "decimal", "currency": "EUR",
    "user": {"name": "Ana", "currency": "EUR"}, "seq": 2,
    "accounts": [{"id": "banco", "type": "Activo", "name": "Banco"},
                 {"id": "comida", "type": "Gasto", "name": "Comida"}],
    "entries": [{"id": "e1", "n": 1, "date": "2026-12-15", "desc": "Compra", "lines": [
        {"accountId": "comida", "debit": 12.5, "credit": 0},
        {"accountId": "banco", "debit": 0, "credit": 12.5}]}],
    "budgets": {}, "recurring": [],
}

result = json.load(sys.stdin)
native = result["nativeExport"]
body = parse_json_exact(native.pop("body"))
native["error"] = validate_data(body)
blob = api_data_to_blob(body)
native["currency"] = blob["currency"]
native["seq"] = blob["seq"]
native["budgets"] = blob["budgets"]
native["entries"] = [
    {"id": e["id"], "n": e["n"], "date": e["date"], "desc": e["desc"],
     "lines": [{"account": l["accountId"], "debit": l["debit"], "credit": l["credit"]}
               for l in e["lines"]]} for e in blob["entries"]]
native["templates"] = [{"id": t["id"], "lastRun": t.get("lastRun")} for t in blob["recurring"]]
# Un archivo mínimo que la 2.9.1 acepta. Las pruebas lo alteran campo a campo.
assert validate_data(parse_json_exact(json.dumps(VALID))) is None
result["minimal"] = json.dumps(VALID, ensure_ascii=False, separators=(",", ":"))
json.dump(result, sys.stdout, ensure_ascii=False, separators=(",", ":"))
print()
