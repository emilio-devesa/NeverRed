"""Formato monetario y de datos de NeverRed.

Reglas del formato 2:
- La API y el export siguen usando importes decimales (contrato actual).
- El blob persistido usa enteros de céntimos y `schema_version: 2`.
- La conversión decimal -> céntimos es exacta y rechaza más de dos decimales.

Este módulo no toca la base de datos ni la red: solo transforma estructuras y
valida importes con `Decimal`, para poder compartirlo entre servidor, CLI de
diagnóstico y migración.
"""
import json
import re
from decimal import Decimal, InvalidOperation

SCHEMA_VERSION = 2
CENTS_PER_UNIT = 100
# Máximo por importe: 9.999.999.999.999,99, igual que la app nativa. Cabe exacto
# en el número de coma flotante de JSON, así que ida y vuelta no pierde céntimos.
MAX_CENTS = 999_999_999_999_999
# Solo cifras ASCII y punto decimal: ni exponentes, ni «1_000», ni otros
# alfabetos (D-62). La longitud se limita aquí, antes de convertir (S-13).
AMOUNT_RE = re.compile(r"\A-?[0-9]{1,40}(?:\.[0-9]{1,40})?\Z")
# Un entero JSON legítimo no pasa de 16 cifras. Convertir uno con cientos de
# miles bloquea el intérprete durante segundos (S-13).
MAX_INT_DIGITS = 30
TOO_BIG = "Importe por encima del máximo permitido (9.999.999.999.999,99)."


class AmountError(ValueError):
    """Importe no representable como céntimos exactos."""


def amount_decimal(value):
    """Convierte un importe a Decimal exacto, sin pasar por float.

    Acepta int, float, str y Decimal. Los float se convierten con `str()`, que
    conserva la representación decimal que escribió el cliente (1.005 sigue
    siendo 1.005, no 1.004999...). Rechaza bool, NaN, infinito y texto vacío.
    """
    if isinstance(value, bool):
        raise AmountError("Importe inválido.")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise AmountError("Importe inválido.")
        result = Decimal(str(value))
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise AmountError("Importe vacío.")
        try:
            result = Decimal(text)
        except InvalidOperation:
            raise AmountError("Importe inválido: %r." % (value,))
    else:
        raise AmountError("Importe inválido.")
    if not result.is_finite():
        raise AmountError("Importe inválido.")
    return result


def cents_of(value):
    """Devuelve los céntimos enteros exactos o lanza AmountError.

    Es la puerta de entrada de los importes: formato estricto y tope, ambos
    comprobados sobre el texto y antes de construir ningún entero grande.
    """
    if isinstance(value, (bool, type(None), list, dict)):
        raise AmountError("Importe inválido.")
    if isinstance(value, int) and abs(value) > MAX_CENTS:
        raise AmountError(TOO_BIG)  # sin pasarlo a texto, que también es lento
    text = str(value).strip()
    if not AMOUNT_RE.match(text):
        raise AmountError("Importe inválido: %r." % text[:40])
    amount = Decimal(text)
    if abs(amount) * CENTS_PER_UNIT > MAX_CENTS:
        raise AmountError(TOO_BIG)
    scaled = amount * CENTS_PER_UNIT
    if scaled != scaled.to_integral_value():
        raise AmountError("Importe con más de dos decimales: %s." % amount_text(amount))
    return int(scaled)


def api_amount(cents):
    """Convierte céntimos a número decimal para la API/export.

    El contrato HTTP usa números JSON, igual que 2.8.0. Para importes normales
    el float es el decimal de dos posiciones; el servidor solo usa céntimos
    internamente y valida con Decimal en la entrada.
    """
    if isinstance(cents, bool) or not isinstance(cents, int):
        cents = cents_of(cents)
    return float(Decimal(cents) / CENTS_PER_UNIT)


def amount_text(value):
    """Representación decimal estable para diagnósticos e informes."""
    amount = amount_decimal(value)
    return format(amount.normalize(), "f")


def decimal_places(value):
    """Número de decimales significativos (1.230 -> 2, 0.004 -> 3)."""
    amount = amount_decimal(value)
    if amount == 0:
        return 0
    return max(0, -amount.normalize().as_tuple().exponent)


def _bounded_int(text):
    if len(text) > MAX_INT_DIGITS:
        raise ValueError("Número demasiado largo.")
    return int(text)


def _bounded_decimal(text):
    number = Decimal(text)
    if number.adjusted() > 300:  # como float sería Infinity, que no es JSON
        raise ValueError("Número fuera de rango.")
    return number


def _bounded_float(text):
    number = float(text)
    if number in (float("inf"), float("-inf")):
        raise ValueError("Número fuera de rango.")
    return number


def _no_constant(text):
    raise ValueError("%s no es JSON válido." % text)


def parse_json(text):
    """`json.loads` con límites: un número enorme o no finito es un error."""
    return json.loads(text, parse_int=_bounded_int, parse_float=_bounded_float,
                      parse_constant=_no_constant)


def parse_json_exact(text):
    """JSON con floats como Decimal, para no perder los decimales escritos."""
    return json.loads(text, parse_int=_bounded_int, parse_float=_bounded_decimal,
                      parse_constant=_no_constant)


def schema_version_of(data):
    """Versión del formato: None/1 = legado decimal, 2 = céntimos."""
    if not isinstance(data, dict):
        return None
    version = data.get("schema_version")
    if version is None:
        return 1
    if isinstance(version, bool) or not isinstance(version, int):
        return None
    return version


def _json_ready(value):
    """Convierte Decimal a float solo en campos desconocidos."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return [_json_ready(v) for v in value]
    if isinstance(value, dict):
        return {k: _json_ready(v) for k, v in value.items()}
    return value


def _convert_lines(lines, field):
    if not isinstance(lines, list):
        raise AmountError("Líneas de asiento inválidas.")
    out = []
    for line in lines:
        if not isinstance(line, dict):
            raise AmountError("Línea de asiento inválida.")
        item = {}
        for key, value in line.items():
            if key in ("debit", "credit"):
                try:
                    item[key] = field(value if value is not None else 0)
                except AmountError as exc:
                    raise AmountError("%s: %s" % (key, exc))
            else:
                item[key] = _json_ready(value)
        out.append(item)
    return out


def _convert_items(items, converter):
    if not isinstance(items, list):
        raise AmountError("Lista de asientos inválida.")
    out = []
    for item in items:
        if not isinstance(item, dict):
            raise AmountError("Asiento inválido.")
        out.append({
            **{k: _json_ready(v) for k, v in item.items() if k != "lines"},
            "lines": _convert_lines(item.get("lines", []), converter),
        })
    return out


def api_data_to_blob(data):
    """Convierte una estructura de API (decimal) al blob persistido (céntimos)."""
    if not isinstance(data, dict):
        raise AmountError("Cuerpo JSON inválido.")
    blob = {}
    for key, value in data.items():
        if key == "schema_version":
            continue
        if key in ("entries", "recurring"):
            blob[key] = _convert_items(value, cents_of)
        elif key == "budgets":
            if not isinstance(value, dict):
                raise AmountError("Presupuestos inválidos.")
            blob[key] = {k: cents_of(v) for k, v in value.items()}
        else:
            blob[key] = _json_ready(value)
    blob["schema_version"] = SCHEMA_VERSION
    return blob


def blob_to_api(data):
    """Convierte el blob persistido a la estructura decimal de la API."""
    if not isinstance(data, dict):
        return {}
    version = schema_version_of(data)
    if version not in (1, 2):
        raise AmountError("Versión de formato no soportada.")
    out = {k: v for k, v in data.items() if k != "schema_version"}
    if version != 2:
        return out

    if isinstance(out.get("entries"), list):
        out["entries"] = [
            {
                **{k: v for k, v in item.items() if k != "lines"},
                "lines": _convert_lines(item.get("lines", []), api_amount),
            }
            for item in out["entries"]
            if isinstance(item, dict)
        ]
    if isinstance(out.get("recurring"), list):
        out["recurring"] = [
            {
                **{k: v for k, v in item.items() if k != "lines"},
                "lines": _convert_lines(item.get("lines", []), api_amount),
            }
            for item in out["recurring"]
            if isinstance(item, dict)
        ]
    if isinstance(out.get("budgets"), dict):
        out["budgets"] = {k: api_amount(v) for k, v in out["budgets"].items()}
    return out


def dump_blob(blob):
    """Serialización canónica del blob (orden estable para el ETag)."""
    return json.dumps(blob, ensure_ascii=False, sort_keys=True)
