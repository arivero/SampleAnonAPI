"""Politica de ENLACES.md, una prueba por regla, contra la API completa."""
import json
import unittest

import arnes_pruebas as ap

CSV = "id;salida\n1;2019-03-01 10:00:05\n2;2019-03-01 10:17:00"


def parchea(tabla, query="", admin=True):
    estado, _, texto = ap.pide("PATCH", "/tabla/" + tabla, query, admin=admin)
    return json.loads(texto) if estado == "200 OK" else estado


def decala(tabla, query=""):
    return json.loads(ap.pide("GET", "/decalar/%s/" % tabla, query)[2])


def ident(tabla):
    return decala(tabla)["mapa"]["id"]


def horas(tabla):
    return [f["salida"] for f in decala(tabla)["data"]]


class Politica(unittest.TestCase):
    def setUp(self):
        ap.reinicia()
        for t in ("a", "b", "c"):
            ap.sube(t, CSV, tiempo="salida", linea="id")
            parchea(t, "mapa=acotado&M=600&delta=100")

    def test_solo_el_administrador_enlaza(self):
        antes = ident("b")
        self.assertEqual(parchea("b", "familia=a", admin=False), "401 Unauthorized")
        self.assertEqual(ident("b"), antes)
        self.assertEqual(horas("b"), [f["salida"] for f in decala("b", "seed=a")["data"]])
        self.assertEqual(decala("b", "seed=a")["mapa"]["id"], antes)

    def test_origen_cerrado_o_borrado(self):
        parchea("a", "enlazable=no")
        self.assertIn("error", parchea("b", "familia=a"))
        parchea("a", "enlazable=si")
        parchea("b", "familia=a")
        parchea("a", "enlazable=no")
        self.assertIn("error", parchea("c", "familia=b"))     # misma semilla que a
        self.assertIn("error", parchea("b", "enlazable=quizas"))
        borrado = json.loads(ap.pide("DELETE", "/tabla/c", admin=True)[2])["savedName"]
        self.assertIn("error", parchea("b", "familia=" + borrado))

    def test_se_copian_semilla_y_mapa_en_el_momento(self):
        parchea("a", "mapa=acotado&M=900&delta=50&timeDeltas=2&minGrupo=3")
        info = parchea("b", "familia=a")["info"]
        origen = parchea("a")["info"]
        self.assertEqual((info["baseSeed"], info["mapa"]), (origen["baseSeed"], origen["mapa"]))
        self.assertNotEqual(info["timeDeltas"], origen["timeDeltas"])
        self.assertNotIn("minGrupo", info)
        self.assertEqual(horas("a"), horas("b"))
        parchea("a", "mapa=acotado&M=600&delta=100")          # no se propaga
        self.assertEqual(decala("b")["mapa"]["M"], 900)

    def test_identificador_publico(self):
        info = {t["tabla"]: t["mapa"] for t in json.loads(ap.pide("GET", "/api/info/")[2])}
        self.assertEqual(info["a"], decala("a")["mapa"])
        self.assertEqual(len(info["a"]["id"]), 16)
        self.assertNotEqual(info["a"]["id"], info["b"]["id"])
        parchea("b", "familia=a")
        self.assertEqual(ident("a"), ident("b"))

    def test_rotar_una_tabla_la_separa(self):
        parchea("b", "familia=a")
        antes, publicado = ident("a"), horas("a")
        r = parchea("b", "rotar=tabla")
        self.assertEqual(r["rotadas"], {"b": {"id_anterior": antes, "id_nuevo": ident("b")}})
        self.assertNotEqual(ident("b"), antes)
        self.assertEqual((ident("a"), horas("a")), (antes, publicado))
        self.assertNotEqual(horas("b"), publicado)

    def test_rotar_la_familia_la_mantiene(self):
        parchea("b", "familia=a")
        antes, ajena = ident("a"), ident("c")
        r = parchea("b", "rotar=familia")
        self.assertEqual(set(r["rotadas"]), {"a", "b"})
        self.assertEqual(ident("a"), ident("b"))
        self.assertNotEqual(ident("a"), antes)
        self.assertEqual(ident("c"), ajena)

    def test_despues_de_rotar(self):
        antes, semilla = ident("a"), parchea("a")["info"]["baseSeed"]
        parchea("a", "rotar=tabla")
        # la semilla anterior no queda guardada ni el identificador anterior se sirve
        for comando in ("list", "log", "info"):
            texto = ap.pide("GET", "/api/%s/" % comando, admin=True)[2]
            self.assertNotIn(semilla, texto, comando)
        self.assertNotIn(antes, ap.pide("GET", "/api/info/")[2])
        log = ap.pide("GET", "/api/log/", admin=True)[2]
        self.assertIn("rotar semilla", log)
        self.assertIn(antes, log)

    def test_solo_rotacion_manual_y_explicita(self):
        antes = ident("a")
        parchea("a", "descripcion=x")
        self.assertEqual(ident("a"), antes)
        for q in ("rotar=todo", "rotar=tabla&familia=b", "rotar=tabla&delta=1"):
            self.assertIn("error", parchea("a", q), q)
        self.assertEqual(ident("a"), antes)


if __name__ == "__main__":
    unittest.main()
