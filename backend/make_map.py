#!/usr/bin/env python3
"""Regenera el mapa del panel: la tabla `WORLD` de telemetry_sink.py.

Solo hace falta para cambiar el mapa: el monitor no usa este archivo. Los contornos son de
Natural Earth, de dominio público, y se reducen a lo que se ve en el panel:

    curl -LO https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/\
ne_50m_admin_0_countries.geojson
    python3 backend/make_map.py ne_50m_admin_0_countries.geojson

La proyección es Equal Earth, que conserva las superficies: en un mapa de colores, un país no
debe parecer más importante por estar más al norte (Šavrič, Patterson y Jenny, 2018).
"""
import heapq
import json
import math
import os
import re
import sys

SINK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telemetry_sink.py")
CENTER = 11    # meridiano central: el borde pasa por el estrecho de Bering y Rusia queda entera
RADIUS = 370   # el de la Tierra, en unidades del dibujo: sale de casi 2000 de ancho
DETAIL = 5     # superficie de los detalles que se quitan a un contorno
ISLAND = 6     # y de las islas que no se dibujan
SMALL = 62     # un país más pequeño se señala además con un punto
DOT = 16       # radio del punto en una pantalla estrecha, donde más ocupa: tiene que caber

# Las fronteras de Natural Earth son las de hecho. Estas son las que reconoce la ONU: Crimea en
# Ucrania, y Chipre y Somalia enteras. El glaciar de Siachen no tiene código.
CODES = {"CYN": "CY", "SOL": "SO", "KAS": None}
# Lo que viene dentro de un país y es de otro código: (de, código, oeste, sur, este, norte).
TERRITORIES = (
    ("RU", "UA", 32, 44, 37, 46.3), ("FR", "GF", -55, 2, -51, 6),
    ("FR", "GP", -62, 15.8, -61, 16.6), ("FR", "MQ", -61.3, 14.3, -60.7, 15),
    ("FR", "RE", 55, -22, 56, -20), ("FR", "YT", 45, -13.1, 45.4, -12.5),
    ("NO", "SJ", -10, 70.5, 35, 81), ("NL", "BQ", -69, 12, -62.9, 17.8),
    ("AU", "CC", 96, -13, 97, -12), ("AU", "CX", 105, -11, 106, -10),
    ("NZ", "TK", -173, -10, -171, -8))
# Dónde va el punto, si no es en el centro que da Natural Earth: tres que no dibuja, los
# territorios de arriba y Kiribati, que lo tiene en la isla más lejana.
POINTS = {"GI": (-5.35, 36.14), "BV": (3.4, -54.4), "UM": (166.6, 19.3), "KI": (173, 1.4),
          "GP": (-61.5, 16.2), "MQ": (-61, 14.65), "RE": (55.5, -21.1), "YT": (45.15, -12.8),
          "BQ": (-68.3, 12.2), "CC": (96.85, -12.15), "CX": (105.65, -10.45),
          "TK": (-171.8, -9.2)}
# Los nombres son los suyos, menos estos.
NAMES = {
    "AX": "Islas Åland", "BQ": "Caribe neerlandés", "BV": "Isla Bouvet", "CC": "Islas Cocos",
    "CX": "Isla de Navidad", "CZ": "Chequia", "EH": "Sáhara Occidental", "FM": "Micronesia",
    "GF": "Guayana Francesa", "GI": "Gibraltar", "GP": "Guadalupe",
    "MF": "San Martín (Francia)", "MQ": "Martinica", "RE": "Reunión", "RO": "Rumanía",
    "SA": "Arabia Saudí", "SH": "Santa Elena", "SJ": "Svalbard y Jan Mayen",
    "SX": "San Martín (Países Bajos)", "SZ": "Esuatini", "TK": "Tokelau", "TW": "Taiwán",
    "UM": "Islas menores de los Estados Unidos", "YT": "Mayotte"}


def turn(lon):
    """Lo que queda al oeste del borde sigue por el este."""
    return 360 if lon < CENTER - 180 else 0


def project(lon, lat):
    """Equal Earth, con el norte arriba."""
    a1, a2, a3, a4 = 1.340264, -0.081106, 0.000893, 0.003796
    t = math.asin(math.sqrt(3) / 2 * math.sin(math.radians(lat)))
    x = (2 * math.sqrt(3) * math.radians(lon - CENTER) * math.cos(t)
         / (3 * (9 * a4 * t ** 8 + 7 * a3 * t ** 6 + 3 * a2 * t ** 2 + a1)))
    y = a4 * t ** 9 + a3 * t ** 7 + a2 * t ** 3 + a1 * t
    return x * RADIUS, -y * RADIUS


def area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def dissolve(rings):
    """Une los contornos de un código que comparten un lado: Chukotka viene cortada en el
    meridiano 180, y Somalia y Chipre, partidas."""
    edges = dict.fromkeys(e for ring in rings for e in zip(ring, ring[1:] + ring[:1]))
    after = {}
    for a, b in edges:
        if (b, a) not in edges:
            after.setdefault(a, []).append(b)
    out = []
    while after:
        ring = [next(iter(after))]
        while True:
            to = after[ring[-1]].pop()
            if not after[ring[-1]]:
                del after[ring[-1]]
            if to == ring[0]:
                break
            ring.append(to)
        out.append(ring)
    return out


def outlines(features):
    """Los contornos de cada código, en grados, su nombre y su centro."""
    rings, names, labels = {}, {}, {}
    for feature in features:
        p, g = feature["properties"], feature["geometry"]
        code = CODES.get(p["ADM0_A3"], p["ISO_A2_EH"])
        if code is None or code == "AQ":
            continue
        if p["ADM0_A3"] not in CODES:
            names.setdefault(code, p["NAME_ES"])
            labels.setdefault(code, (p["LABEL_X"], p["LABEL_Y"]))
        for polygon in [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]:
            x = sum(q[0] for q in polygon[0]) / len(polygon[0])
            y = sum(q[1] for q in polygon[0]) / len(polygon[0])
            own = next((t[1] for t in TERRITORIES
                        if t[0] == code and t[2] < x < t[4] and t[3] < y < t[5]), code)
            for ring in polygon:
                # Cada uno pasa entero, para no partirlo. Del lado que corta el meridiano 180 solo
                # quedan los extremos, que son los mismos en las dos mitades.
                ring = [(180 if abs(q[0]) > 179.9999 else q[0] + turn(x), q[1]) for q in ring[:-1]]
                ring = [q for i, q in enumerate(ring)
                        if not ring[i - 1][0] == q[0] == ring[(i + 1) % len(ring)][0] == 180]
                rings.setdefault(own, []).append(ring)
    rings = {code: dissolve(group) for code, group in rings.items()}
    return rings, names, labels


def simplify(rings):
    """Visvalingam sobre todos los contornos a la vez: quita el vértice que menos se nota hasta
    llegar a DETAIL. Una frontera es de dos países y tiene que quedar igual en los dos."""
    links = {}
    for ring in rings:
        for a, b in zip(ring, ring[1:] + ring[:1]):
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)

    def size(v):
        return area([v] + sorted(links[v]))
    heap = [(size(v), v) for v in links if len(links[v]) == 2]
    heapq.heapify(heap)
    while heap and heap[0][0] < DETAIL:
        was, v = heapq.heappop(heap)
        if v not in links or was != size(v):
            continue  # quitado, o cambiado al quitar a un vecino
        a, b = links[v]
        if b in links[a]:
            continue  # un triángulo: no se quita más
        del links[v]
        for one, other in ((a, b), (b, a)):
            links[one].remove(v)
            links[one].add(other)
        for one in (a, b):
            if len(links[one]) == 2:
                heapq.heappush(heap, (size(one), one))
    return [[p for p in ring if p in links] for ring in rings]


def path(ring, left, top):
    """Un contorno en órdenes de SVG: enteros y relativos al punto anterior, que ocupan menos."""
    points = []
    for x, y in ring:
        p = (round(x - left), round(y - top))
        if not points or p != points[-1]:
            points.append(p)
    if len(points) < 3:
        return ""
    steps = " ".join("%d %d" % (b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:]))
    return "M%d %dl%sz" % (points[0] + (steps.replace(" -", "-"),))


def main(source):
    with open(source, encoding="utf-8") as f:
        rings, names, points = outlines(json.load(f)["features"])
    names.update(NAMES)
    points.update(POINTS)
    drawn = {}
    for code, group in rings.items():
        shapes = sorted(([project(*p) for p in ring] for ring in group), key=area, reverse=True)
        drawn[code] = [r for i, r in enumerate(shapes) if not i or area(r) >= ISLAND]
    flat = iter(simplify([r for group in drawn.values() for r in group]))
    drawn = {code: [next(flat) for _ in group] for code, group in drawn.items()}
    size = {code: sum(map(area, drawn.get(code, ()))) for code in names}
    dots = {code: project(points[code][0] + turn(points[code][0]), points[code][1])
            for code in names if size[code] < SMALL}
    around = [(x + dx, y + dy) for x, y in dots.values() for dx in (-DOT, DOT) for dy in (-DOT, DOT)]
    xs, ys = zip(*around, *(p for group in drawn.values() for r in group for p in r))
    left, top = min(xs) - 2, min(ys) - 2
    lines = []
    for code in sorted(names, key=lambda c: (-size[c], c)):
        x, y = dots.get(code, (0, 0))
        lines.append("|".join((
            code, names[code], "".join(path(r, left, top) for r in drawn.get(code, ())),
            "%d %d" % (round(x - left), round(y - top)) if code in dots else "")))
    with open(SINK, encoding="utf-8") as f:
        text = f.read()
    new = 'WORLD_SIZE = (%d, %d)\nWORLD = """%s"""\n' % (
        math.ceil(max(xs) - left) + 2, math.ceil(max(ys) - top) + 2, "\n".join(lines))
    text, done = re.subn(r'WORLD_SIZE = .*?\nWORLD = """.*?"""\n', lambda _: new, text, flags=re.S)
    if done != 1:
        raise SystemExit("No encuentro WORLD_SIZE y WORLD en telemetry_sink.py.")
    with open(SINK, "w", encoding="utf-8") as f:
        f.write(text)
    print("%d países, %d con punto, %d bytes" % (len(lines), len(dots), len(new.encode("utf-8"))))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
