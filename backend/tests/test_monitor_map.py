"""Mapa del mundo de «Idioma y país».

Ejecutar: python3 backend/tests/test_monitor_map.py
"""
import datetime
import http.client
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest

_tmpdir = tempfile.mkdtemp()
os.environ.setdefault("NEVERRED_SINK_DB", os.path.join(_tmpdir, "sink.db"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import make_map  # noqa: E402
import telemetry_sink as sink  # noqa: E402

# Los de la ISO 3166-1, menos la Antártida, y Kosovo, que las tablas de países dan como XK.
CODES = """AD AE AF AG AI AL AM AO AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR
BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE
EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN
HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK
LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF
NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD
SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ
UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW""".split()


# Los que no tienen costa, ni en el mar Caspio, y se ven sin punto o casi.
INLAND = """AD AF AM AT BF BI BO BT BW BY CF CH CZ ET HU KG LA LS LU MD MK ML MN MW NE NP PY RS RW SK
SS SZ TD TJ UG UZ XK ZM ZW""".split()


def tearDownModule():
    shutil.rmtree(_tmpdir, ignore_errors=True)


def rings(path):
    """Los contornos de un país, en puntos."""
    out = []
    for x, y, steps in re.findall(r"M(\d+) (\d+)l([-\d ]+)z", path):
        ring, steps = [(int(x), int(y))], [int(n) for n in re.findall(r"-?\d+", steps)]
        for dx, dy in zip(steps[::2], steps[1::2]):
            ring.append((ring[-1][0] + dx, ring[-1][1] + dy))
        out.append(ring)
    return out


class EscalaTest(unittest.TestCase):
    def test_tramos(self):
        self.assertEqual(sink.map_scale(1), [(1, 1, 5)])
        self.assertEqual(sink.map_scale(3), [(1, 1, 1), (2, 2, 3), (3, 3, 5)])
        self.assertEqual(sink.map_scale(243), [(1, 3, 1), (4, 9, 2), (10, 27, 3), (28, 81, 4),
                                               (82, 243, 5)])

    def test_cada_recuento_cae_en_un_tramo_y_el_maximo_es_el_mas_caliente(self):
        for most in list(range(1, 300)) + [1000, 99999, 10 ** 6]:
            scale = sink.map_scale(most)
            self.assertEqual((scale[0][0], scale[-1][1], scale[-1][2]), (1, most, 5), most)
            for (_low, top, level), (low, _top, after) in zip(scale, scale[1:]):
                self.assertEqual(low, top + 1, most)
                self.assertLess(level, after, most)
            self.assertTrue(all(low <= top and 1 <= level for low, top, level in scale), most)


class TablaTest(unittest.TestCase):
    """WORLD, tal como la escribe make_map.py."""

    def test_estan_todos_los_paises_y_caben_en_el_dibujo(self):
        width, height = sink.WORLD_SIZE
        world = [line.split("|") for line in sink.WORLD.split("\n")]
        self.assertEqual(sorted(line[0] for line in world), CODES)
        self.assertEqual(len({line[1] for line in world}), len(CODES))
        for code, name, path, dot in world:
            self.assertRegex(name, r"^[A-Z][\w ()-]+$", code)
            self.assertTrue(path or dot, code)
            self.assertEqual("".join(make_map.path(r, 0, 0) for r in rings(path)), path, code)
            points = [p for ring in rings(path) for p in ring]
            points += [tuple(map(int, dot.split()))] if dot else []
            for x, y in points:
                self.assertTrue(0 < x < width and 0 < y < height, code)

    def test_una_frontera_es_la_misma_para_los_dos_paises(self):
        """Si no, entre dos países quedarían huecos o uno taparía al otro."""
        sides = {}
        for line in sink.WORLD.split("\n"):
            code, _name, path, _dot = line.split("|")
            sides[code] = {frozenset(s) for r in rings(path) for s in zip(r, r[1:] + r[:1])}
        for code in INLAND:
            others = set().union(*(s for c, s in sides.items() if c != code))
            self.assertTrue(sides[code] and sides[code] <= others, code)

    def test_los_grandes_debajo_y_los_pequenos_con_punto(self):
        order = [line.split("|")[0] for line in sink.WORLD.split("\n")]
        self.assertEqual(order[0], "RU")
        for under, over in (("ZA", "LS"), ("IT", "SM"), ("FR", "AD")):
            self.assertLess(order.index(under), order.index(over))
        dots = {line.split("|")[0] for line in sink.WORLD.split("\n") if not line.endswith("|")}
        self.assertLessEqual({"AD", "GI", "KI", "LU", "MC", "MT", "PR", "SG", "VA"}, dots)
        self.assertFalse({"ES", "PT", "BE", "CR", "UY"} & dots)


class MapaTest(unittest.TestCase):
    def test_mapa_y_lista(self):
        world, listing = sink.country_views([("ES", 12), ("Desconocido", 4), ("AD", 1), ("AQ", 1),
                                             ("MX", 2)])
        self.assertRegex(world, r"<path class=m5 data-p=ES d='M[^']+'><title>España: "
                                r"12 instalaciones \(60 %\)</title></path>")
        self.assertIn("<title>México: 2 instalaciones (10 %)</title>", world)
        # Andorra no se vería: lleva además un punto, por encima de los países.
        self.assertEqual(re.findall(r"<circle class=(m\d) data-p=(\w\w)", world), [("m1", "AD")])
        self.assertIn("<title>Andorra: 1 instalación (5 %)</title></circle></svg>", world)
        self.assertRegex(world, r"<path class=m0 d='M[^']+'><title>Francia: sin instalaciones<")
        self.assertEqual(world.count("<path "),
                         sum(line.split("|")[2] != "" for line in sink.WORLD.split("\n")))
        self.assertIn("aria-label='Mapa del mundo con las instalaciones activas del periodo por "
                      "país. Donde más: España (12), México (2), Andorra (1). Están todos en la "
                      "lista.'", world)
        # La leyenda dice qué es cada color, y la lista usa los mismos.
        self.assertEqual(re.findall(r"<i class=(m\d)></i>([^<]+)<", world),
                         [("m1", "1–2"), ("m2", "3"), ("m3", "4"), ("m4", "5–7"), ("m5", "8–12"),
                          ("m0", "ninguna")])
        self.assertEqual(re.findall(r"<div class=row( data-p=\w\w tabindex=0)?><span class=name>([^<]+)"
                                    r"</span><span class=bar><i class=(\w+) style='width:([\d.]+)%'>"
                                    r"</i></span><span class=num>(\d+)</span>", listing),
                         [(" data-p=ES tabindex=0", "España", "m5", "60.0", "12"),
                          ("", "Desconocido", "off", "20.0", "4"),
                          (" data-p=MX tabindex=0", "México", "m1", "10.0", "2"),
                          ("", "AQ", "off", "5.0", "1"),
                          (" data-p=AD tabindex=0", "Andorra", "m1", "5.0", "1")])
        # Cada fila y su país se señalan uno al otro.
        for code in ("ES", "MX", "AD"):
            self.assertIn(".geo:has(.row[data-p=%s]:is(:hover,:focus)) svg.mapa [data-p=%s]{opacity:1}"
                          % (code, code), world)
            self.assertIn(".geo:has(svg.mapa [data-p=%s]:hover) .row[data-p=%s]{opacity:1;"
                          % (code, code), world)
        self.assertNotIn("data-p=FR", world)

    def test_sin_paises_que_dibujar_no_hay_mapa(self):
        self.assertEqual(sink.country_views([])[0], "")
        world, listing = sink.country_views([("Desconocido", 2)])
        self.assertEqual(world, "")
        self.assertIn("<span class=name>Desconocido</span>", listing)

    def test_un_codigo_raro_no_entra_en_la_pagina_sin_escapar(self):
        world, listing = sink.country_views([("ES", 1), ("<b>", 1)])
        self.assertNotIn("<b>", world + listing)
        self.assertIn("<span class=name>&lt;b&gt;</span>", listing)


class PanelTest(unittest.TestCase):
    """El panel servido: el mapa va antes de los datos y no pide nada a nadie."""

    @classmethod
    def setUpClass(cls):
        sink.init_db()
        con = sink.db()
        today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        for iid, country in (("a" * 32, "ES"), ("b" * 32, "ES"), ("c" * 32, "GI"), ("d" * 32, None)):
            con.execute("INSERT INTO sink_batches (install_id, day, hour, event, count, version,"
                        " platform, updated_at) VALUES (?,?,'10','idioma_es',1,'2.22.0','macOS',0)",
                        (iid, today))
            if country:
                con.execute("INSERT INTO sink_countries VALUES (?,?,0)", (iid, country))
        con.commit()
        con.close()
        cls.srv = sink.SinkServer(("127.0.0.1", 0), sink.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def test_antes_de_los_datos_y_sin_pedir_nada(self):
        con = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        con.request("GET", "/")
        html = con.getresponse().read().decode()
        con.close()
        self.assertIn(sink.MAP_CSS, html)
        for theme, colors in ((sink.THEME_DARK, sink.MAP_COLORS),
                              (sink.THEME_LIGHT, sink.MAP_COLORS_LIGHT)):
            self.assertIn("".join("--m%d:%s;" % pair for pair in enumerate(colors)), theme)
            self.assertIn(theme, html)
        section = html[html.index("<h2>Idioma y país</h2>"):]
        section = section[:section.index("</details>")]
        self.assertLess(section.index("<svg class='chart mapa'"),
                        section.index("<h3>Idioma de la interfaz</h3>"))
        self.assertIn("<title>España: 2 instalaciones (67 %)</title>", section)
        self.assertRegex(section, "<circle class=m1 data-p=GI ")
        self.assertIn("Sin país todavía: 1.", section)
        self.assertNotRegex(section, r"(src|url\(|https?:|<script)")


class GeneradorTest(unittest.TestCase):
    """make_map.py, con un mundo inventado."""

    def test_una_frontera_queda_igual_en_los_dos_paises(self):
        border = [(100, 0), (101, 4), (100, 8), (130, 150), (100, 200)]
        west = [(0, 0)] + border + [(0, 200)]
        east = [(200, 200)] + border[::-1] + [(200, 0)]
        one, two = make_map.simplify([west, east])
        kept = [(100, 0), (100, 8), (130, 150), (100, 200)]  # el saliente de 1 no se nota
        self.assertEqual([p for p in one if p[0] >= 100], kept)
        self.assertEqual([p for p in two if p[0] < 200], kept[::-1])

    def test_une_lo_que_viene_partido(self):
        west = [(0, 0), (10, 0), (10, 10), (0, 10)]
        east = [(10, 0), (20, 0), (20, 10), (10, 10)]
        far = [(50, 50), (60, 50), (60, 60)]
        rings = make_map.dissolve([west, east, far])
        self.assertEqual(sorted(len(r) for r in rings), [3, 6])
        self.assertEqual(sum(map(make_map.area, rings)), 250)

    def test_escribe_la_tabla_del_monitor(self):
        def country(code, name, *rings, iso3=None):
            return {"properties": {"ADM0_A3": iso3 or code * 2, "ISO_A2_EH": code, "NAME_ES": name,
                                   "LABEL_X": rings[0][0][0], "LABEL_Y": rings[0][0][1]},
                    "geometry": {"type": "MultiPolygon",
                                 "coordinates": [[r + r[:1]] for r in rings]}}

        def box(west, south, east, north):
            return [(west, south), (west, north), (east, north), (east, south)]
        world = {"features": [
            country("RU", "Rusia", [(40, 50), (40, 50.3), (40, 70), (180, 70), (180, 50)],
                    box(-179.99995, 50, -170, 70), box(33, 45, 36, 46)),
            country("UA", "Ucrania", box(24, 47, 40, 50.3)),
            country("FI", "Finlandia", box(24, 50.3, 40, 70)),
            country("CY", "Chipre", box(33, 34, 34, 35)),
            country("-99", "Norte de Chipre", box(33, 35, 34, 35.5), iso3="CYN"),
            country("AQ", "Antártida", box(-170, -80, 170, -70)),
            country("AD", "Andorra", box(1.4, 42.4, 1.6, 42.6))]}
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        source, target = os.path.join(folder, "mundo.json"), os.path.join(folder, "sink.py")
        with open(source, "w", encoding="utf-8") as f:
            json.dump(world, f)
        with open(target, "w", encoding="utf-8") as f:
            f.write('antes = 1\nWORLD_SIZE = (0, 0)\nWORLD = """"""\ndespués = 2\n')
        old = make_map.SINK, make_map.NAMES, sys.stdout
        self.addCleanup(lambda: (setattr(make_map, "SINK", old[0]),
                                 setattr(make_map, "NAMES", old[1]),
                                 setattr(sys, "stdout", old[2])))
        make_map.SINK, make_map.NAMES = target, {"GI": "Gibraltar"}
        with open(os.devnull, "w") as sys.stdout:
            make_map.main(source)
        with open(target, encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("antes = 1\nWORLD_SIZE = (") and
                        text.endswith('"""\ndespués = 2\n'))
        lines = [line.split("|") for line in text.split('"""')[1].split("\n")]
        self.assertEqual([line[0] for line in lines], ["RU", "FI", "UA", "CY", "AD", "GI"])
        drawn = {line[0]: rings(line[2]) for line in lines}
        # Crimea, en Ucrania; Chipre, de una pieza; y Rusia, entera y toda al este.
        self.assertEqual({code: len(r) for code, r in drawn.items()},
                         {"RU": 1, "FI": 1, "UA": 2, "CY": 1, "AD": 1, "GI": 0})
        ys = [y for _x, y in drawn["CY"][0]]
        self.assertGreater(max(ys) - min(ys), 8)
        self.assertGreater(min(drawn["RU"][0])[0], min(drawn["UA"][0])[0])
        # Donde se juntan tres no se quita el punto, aunque para uno sea una recta.
        self.assertTrue(set(drawn["RU"][0]) & set(drawn["FI"][0]) & set(drawn["UA"][0]))
        self.assertEqual([line[0] for line in lines if line[3]], ["CY", "AD", "GI"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
