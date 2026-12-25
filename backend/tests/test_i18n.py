#!/usr/bin/env python3
"""Textos del servidor en los diez idiomas (U-33).

La app traduce lo que le responde el servidor con sus tablas (`js/i18n`): un
texto que falte ahí se ve en español. Aquí se leen todos del código, así que uno
nuevo no se puede quedar sin traducir.
"""
import ast
import json
import os
import re
import sys
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
import config  # noqa: E402

TABLES = {lang: json.loads((BACKEND.parent / "js" / "i18n" / (lang + ".json"))
                           .read_text(encoding="utf-8")) for lang in config.LANGS[1:]}

# Módulos cuyas respuestas lee la app.
MODULES = sorted(p.name for p in BACKEND.glob("routes_*.py")) + [
    "accounts.py", "auth.py", "market.py", "server.py", "static.py"]

# Respuestas a peticiones mal escritas, que un navegador no puede hacer.
NOT_SHOWN = {
    "Cabeceras HTTP no válidas.",
    "Transfer-Encoding no admitido: indica Content-Length.",
    "Content-Length no válido.",
}

# Lo que no es un texto fijo. La app valida antes con las mismas reglas, y son sus
# textos los que se ven; los del contrato de telemetría no se enseñan nunca.
VARIABLE = {
    ("market.py", "text"): "viene de failure_message, que también se revisa",
    ("routes_data.py", "err"): "validate_data: lo explica antes js/core/document.mjs",
    ("routes_data.py", "str(exc)"): "importes: igual que el anterior",
    ("routes_telemetry.py", "err"): "contrato de telemetría",
}


def constants(tree):
    """Textos de los nombres del módulo: DATA_UNREADABLE = "…"."""
    return {n.targets[0].id: n.value.value for n in tree.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
            and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}


def source(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        return "%s(%s)" % (source(node.func), ", ".join(source(a) for a in node.args))
    return type(node).__name__


def shown(name):
    """(línea, texto o None, expresión) de cada `error`, `notice` o plantilla."""
    tree = ast.parse((BACKEND / name).read_text(encoding="utf-8"))
    names = constants(tree)
    for node in ast.walk(tree):
        values = []
        if isinstance(node, ast.Dict):
            values = [v for k, v in zip(node.keys, node.values)
                      if isinstance(k, ast.Constant) and k.value in ("error", "notice")]
        elif isinstance(node, ast.Call) and "text_with" in (
                getattr(node.func, "id", ""), getattr(node.func, "attr", "")):
            values = node.args[:1]
        elif isinstance(node, ast.FunctionDef) and node.name == "failure_message":
            values = [t.elts[1] for t in ast.walk(node)
                      if isinstance(t, ast.Tuple) and len(t.elts) == 2]
        for value in values:
            for part in ([value.body, value.orelse] if isinstance(value, ast.IfExp) else [value]):
                text = part.value if isinstance(part, ast.Constant) else names.get(source(part))
                yield part.lineno, text, source(part)


class TextosDelServidorTest(unittest.TestCase):
    def test_todos_estan_en_las_tablas(self):
        seen, wrong = set(), []
        for name in MODULES:
            for line, text, expression in shown(name):
                where = "%s:%d" % (name, line)
                if text is None:
                    if (name, expression) not in VARIABLE:
                        wrong.append("%s: usa config.text_with si lleva datos" % where)
                    continue
                seen.add(text)
                if text not in NOT_SHOWN and any(text not in t for t in TABLES.values()):
                    wrong.append("%s: falta en js/i18n «%s»" % (where, text))
        self.assertFalse(wrong, "\n" + "\n".join(wrong))
        # El barrido encuentra de verdad: un texto fijo, un nombre y dos plantillas.
        for text in ("Sesión no válida.", "No se encontró el ticker {symbol} en Alpha Vantage.",
                     "Cuota de la API: reintenta en {seconds} s."):
            self.assertIn(text, seen)
        self.assertTrue([t for t in seen if t.startswith("Los datos guardados en el servidor están dañados")])
        self.assertLessEqual(NOT_SHOWN, seen, "ya no existe: quítalo de NOT_SHOWN")
        self.assertGreater(len(seen), 60)

    def test_plantillas_con_sus_datos(self):
        body = config.text_with("Cuota de la API: reintenta en {seconds} s.", seconds=7)
        self.assertEqual(body["error"], "Cuota de la API: reintenta en 7 s.")  # como siempre
        self.assertEqual(body["i18n"], {"text": "Cuota de la API: reintenta en {seconds} s.",
                                        "params": {"seconds": 7}})
        body = config.text_with("Alpha Vantage no tiene precios válidos de {symbol}.", "notice", symbol="AAPL")
        self.assertEqual((body["notice"], "error" in body),
                         ("Alpha Vantage no tiene precios válidos de AAPL.", False))
        # Las traducciones conservan los datos: sin ellos, el aviso no diría cuál.
        for name in MODULES:
            for line, text, _ in shown(name):
                holes = set(re.findall(r"\{\w+\}", text or ""))
                for lang, table in TABLES.items() if holes else ():
                    self.assertEqual(set(re.findall(r"\{\w+\}", table[text])), holes,
                                     "%s:%d %s" % (name, line, lang))


if __name__ == "__main__":
    unittest.main()
