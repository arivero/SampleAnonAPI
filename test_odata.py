"""Subconjunto de OData de CONSULTAS.md, una prueba por regla, contra la API completa."""
import json
import unittest
from urllib.parse import quote

import arnes_pruebas as ap
import odata
from test_agregacion import prepara


def pide(recurso, **opciones):
    consulta = "&".join("%s=%s" % (quote(k, safe="$"), quote(v, safe="(),"))
                        for k, v in opciones.items())
    estado, _, texto = ap.pide("GET", "/%s/viajes/" % recurso, consulta)
    assert estado == "200 OK", estado
    return json.loads(texto)


def dolar(recurso, **opciones):
    """pide con las claves select, filter, top, apply como opciones $."""
    return pide(recurso, **{"$" + k if k in ("select", "filter", "top", "apply", "orderby") else k: v
                            for k, v in opciones.items()})


class Muestra(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prepara()

    def test_select(self):
        r = dolar("sample", select="salida,importe")
        self.assertEqual(r["numlines"], 8)
        self.assertEqual({k for f in r["data"] for k in f}, {"salida", "importe"})

    def test_filter_sobre_valores_publicados(self):
        def n(texto):
            return dolar("sample", filter=texto)["numlines"]
        self.assertEqual(n("importe gt 4"), 3)            # 'x' no es un numero
        self.assertEqual(n("importe eq 'x'"), 1)
        self.assertEqual(n("importe ge 2 and importe le 4"), 3)
        self.assertEqual(n("salida lt 2019-03-01T11:00:00"), 4)
        # /sample redondea a 6 minutos: el instante exacto no se puede consultar
        self.assertEqual(n("salida eq 2019-03-01T10:00:05"), 0)
        self.assertEqual(n("salida eq 2019-03-01T10:00:00"), 1)

    def test_top(self):
        self.assertEqual(dolar("sample", top="3")["numlines"], 3)
        self.assertEqual(dolar("sample", top="0")["numlines"], 0)
        self.assertEqual(dolar("sample", top="2", filter="importe gt 1")["numlines"], 2)

    def test_lo_que_no_se_admite_da_error(self):
        for o in (dict(orderby="id"), dict(apply="groupby((lat))"), dict(select="nada"), dict(top="-1"),
                  dict(filter="importe gt 1 or id eq 2"), dict(filter="nada eq 1"),
                  dict(filter="importe like 1"), dict(filter="importe eq null"),
                  dict(filter="importe eq 'a")):
            self.assertIn("error", dolar("sample", **o), o)


class Agregacion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prepara()

    def test_apply_y_select(self):
        r = dolar("agregar", apply="groupby((lat))", select="importe")
        self.assertEqual(r["data"], pide("agregar", grupos="lat", columnas="importe")["data"])
        self.assertEqual(sorted(g["total"] for g in r["data"].values()), [1, 7])

    def test_filter_redondeado_y_sin_estadisticas_de_tiempo_ni_geo(self):
        r = dolar("agregar", filter="id eq 5")
        (g,) = r["data"].values()
        self.assertEqual(g["total"], 1)
        self.assertFalse({"salida", "lat"} & set(g))
        self.assertEqual(dolar("agregar", filter="salida eq 2019-03-01T10:00:05")["data"], {})
        r = dolar("agregar", filter="salida eq 2019-03-01T10:00:00", apply="groupby(())")
        self.assertEqual(r["data"][""]["total"], 4)

    def test_no_se_mezcla_con_su_equivalente(self):
        self.assertIn("error", dolar("agregar", apply="groupby((lat))", grupos="lat"))
        self.assertIn("error", dolar("agregar", select="importe", columnas="importe"))
        self.assertIn("error", dolar("agregar", apply="groupby((importe))"))
        self.assertIn("error", dolar("agregar", apply="aggregate(importe with sum as s)"))
        self.assertIn("error", dolar("agregar", top="1"))


class ConMinimo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prepara("minGrupo=3")

    def test_filter_solo_por_tiempo_y_geografia(self):
        self.assertIn("error", dolar("agregar", filter="id ne 2"))
        r = dolar("agregar", filter="salida ne 2019-03-01T10:00:00", apply="groupby(())")
        self.assertEqual(r["data"][""]["total"], 3)
        self.assertEqual(dolar("agregar", filter="lat gt 41.68")["data"], {})


class NumeroNoEsFecha(unittest.TestCase):
    def test_numero_no_es_fecha(self):
        self.assertFalse(odata.cumple({"importe": "11"}, odata.filtro("importe gt 2000-01-01", ["importe"])))


if __name__ == "__main__":
    unittest.main()
