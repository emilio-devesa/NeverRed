"""Veredictos del validador de la 2.9.1 (backend/auth.py) sobre asientos y libros.

Uso interno de scripts/generate-fixtures.sh. Cada caso tiene un solo defecto.
"""
import json
import sys

sys.path.insert(0, sys.argv[1])
from auth import validate_data  # noqa: E402

ACCOUNTS = [
    {"id": "banco", "type": "Activo", "name": "Banco"},
    {"id": "comida", "type": "Gasto", "name": "Comida"},
]


def line(account, debit, credit):
    """Importes en céntimos, para compararlos tal cual con la app nativa."""
    return {"account": account, "debit": debit, "credit": credit}


def legacy(lines):
    return [{"accountId": l["account"], "debit": l["debit"] / 100, "credit": l["credit"] / 100}
            for l in lines]


OK = [line("comida", 1250, 0), line("banco", 0, 1250)]
LINES = {
    "correcto": OK,
    "sin líneas": [],
    "una línea": OK[:1],
    "cuenta desconocida": [line("otra", 1250, 0), line("banco", 0, 1250)],
    "importe negativo": [line("comida", -1250, 0), line("banco", 0, -1250)],
    "debe y haber en una línea": [line("comida", 1250, 1250), line("banco", 0, 1250)],
    "línea sin importe": OK + [line("banco", 0, 0)],
    "descuadrado por un céntimo": [line("comida", 1250, 0), line("banco", 0, 1249)],
    "todo al debe": [line("comida", 1250, 0), line("banco", 1250, 0)],
    "misma cuenta en ambos lados": [line("banco", 1250, 0), line("banco", 0, 1250)],
}
DATES = ["2026-12-15", "2024-02-29", "2023-02-29", "2026-02-30", "2026-04-31", "2026-13-01",
         "2026-00-10", "2026-01-00", "0000-01-01", "0001-01-01", "9999-12-31", "2026-1-1",
         "15/12/2026", ""]
IDS = ["a", "A1_.:-", "x" * 64, "x" * 65, "", "con espacio", "ñ", "a/b", "a\"b"]
DAYS = [-1, 0, 1, 28, 29, 31]


def entry(**changes):
    return {"id": "e1", "n": 1, "date": "2026-12-15", "desc": "x", "lines": legacy(OK), **changes}


def verdict(**data):
    return validate_data({"accounts": ACCOUNTS, "entries": [], **data})


def template(day):
    return {"id": "r1", "desc": "x", "day": day, "lines": legacy(OK)}


json.dump({
    "source": "v2.9.1 backend/auth.py",
    "entries": [{"name": name, "lines": lines, "error": verdict(entries=[entry(lines=legacy(lines))])}
                for name, lines in LINES.items()],
    "dates": [{"text": d, "valid": verdict(entries=[entry(date=d)]) is None} for d in DATES],
    "identifiers": [{"text": i, "valid": verdict(entries=[entry(id=i)]) is None} for i in IDS],
    "templateDays": [{"day": d, "valid": verdict(recurring=[template(d)]) is None} for d in DAYS],
}, sys.stdout, ensure_ascii=False, separators=(",", ":"))
print()
