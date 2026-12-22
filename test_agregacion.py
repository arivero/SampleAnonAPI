"""Reglas de agregacion de AGREGACION.md, una prueba por regla, contra la API completa."""
import json
import unittest

import arnes_pruebas as ap

CABECERA = "id;salida;lat;importe\n"
# cuatro viajes en una celda, uno solo en otra, tres en una tercera
FILAS = [
    "1;2019-03-01 10:00:05;41.65012;1",
    "2;2019-03-01 10:10:00;41.65012;2",
    "3;2019-03-01 10:20:00;41.65012;3",
    "4;2019-03-01 10:30:00;41.65012;10",
    "5;2019-03-01 11:15:00;41.70000;777",
    "6;2019-03-01 13:00:00;41.65012;4",
    "7;2019-03-01 13:05:00;41.65012;5",
    "8;2019-03-01 13:10:00;41.65012;x",
]


def prepara(patch=""):
    ap.reinicia()
    ap.sube("viajes", CABECERA + "\n".join(FILAS), geo="lat", tiempo="salida", linea="id")
    ap.pide("PATCH", "/tabla/viajes", "timeDeltas=6&geoDeltas=6&" + patch, admin=True)


def agrega(query=""):
    estado, _, texto = ap.pide("GET", "/agregar/viajes/", query)
    assert estado == "200 OK", estado
    return json.loads(texto)


def totales(r):
    return sorted(g["total"] for g in r["data"].values())


def importes(r):
    return [g["importe"] for g in r["data"].values() if "importe" in g]


class SinMinimo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prepara()

    def test_estadisticos_numpy(self):
        r = agrega("grupos=ninguno&columnas=importe&estadisticos=media,varianza,mediana,minimo,maximo,suma"
                   "&cuantiles=0.25,0.75")
        g = r["data"][""]["importe"]
        self.assertEqual((g["count"], g["minimo"], g["maximo"], g["suma"]), (7, 1, 777, 802))
        self.assertAlmostEqual(g["media"], 802 / 7, places=3)
        self.assertEqual(g["mediana"], 4)
        self.assertEqual(g["cuantiles"], {"0.25": 2.5, "0.75": 7.5})
        self.assertAlmostEqual(g["varianza"], sum((x - 802 / 7) ** 2 for x in (1, 2, 3, 10, 777, 4, 5)) / 7, delta=1)

    def test_seleccion_de_columnas(self):
        r = agrega("grupos=lat")
        self.assertEqual(totales(r), [1, 7])
        for g in r["data"].values():
            self.assertNotIn("salida", g)
        self.assertEqual(totales(agrega("grupos=ninguno")), [8])
        r = agrega("columnas=importe")
        self.assertTrue(all(set(g) <= {"total", "importe"} for g in r["data"].values()))

    def test_estadisticos_no_usan_tiempos_ni_coordenadas_sin_redondear(self):
        r = agrega("estadisticos=minimo,cuantiles")
        self.assertTrue(all(set(g) <= {"total", "id", "importe"} for g in r["data"].values()))

    def test_escalas_superiores(self):
        self.assertEqual(totales(agrega("grupos=salida")), [1, 3, 4])
        self.assertEqual(totales(agrega("grupos=salida&escalaTiempo=1440")), [8])
        self.assertEqual(totales(agrega("grupos=lat&escalaGeo=36000")), [8])

    def test_nada_mas_fino_que_el_administrador(self):
        for q in ("escalaTiempo=30", "escalaTiempo=90", "escalaGeo=30", "escalaGeo=61", "escalaTiempo=a",
                  "escalaTiempo=120&factor=2", "grupos=importe", "columnas=nada", "estadisticos=moda",
                  "cuantiles=2"):
            self.assertIn("error", agrega(q), q)
        self.assertEqual(totales(agrega("grupos=salida&factor=0.01")), [1, 3, 4])

    def test_poisson_por_tiempo(self):
        s = agrega("grupos=salida&poisson=1")["poisson"][""]
        # horas 10..13: 4, 1, 0, 3
        self.assertEqual((s["intervalos"], s["total"], s["lambda"]), (4, 8, 2.0))
        self.assertAlmostEqual(s["dispersion"], (4 + 1 + 4 + 1) / 3 / 2)
        self.assertAlmostEqual(s["chi2"], 3 * s["dispersion"])
        self.assertTrue(0 < s["p_valor"] < 1)
        self.assertEqual(len(agrega("poisson=1")["poisson"]), 2)     # una serie por celda geografica
        s = agrega("grupos=ninguno&poisson=1&from=2019-03-01T10:30&interval=180")["poisson"][""]
        self.assertEqual((s["intervalos"], s["total"]), (2, 1))       # solo horas enteras: 11 y 12


class ConMinimo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prepara("minGrupo=3")

    def test_grupos_pequenos_suprimidos_con_cualquier_columna_y_escala(self):
        for q in ("", "grupos=salida", "grupos=lat", "grupos=ninguno", "factor=240",
                  "grupos=ninguno&escalaTiempo=1440", "exclude=salida"):
            r = agrega(q)
            self.assertEqual(sum(totales(r)), 7, q)          # la fila sola no entra en ninguna
            self.assertEqual(r["minGrupo"], 3)
            self.assertNotIn("777", json.dumps(r))
        suma = agrega("grupos=ninguno&columnas=importe&estadisticos=suma")["data"][""]["importe"]
        self.assertEqual((suma["count"], suma["suma"]), (4, 16))  # 13h: solo 2 numeros

    def test_minimo_por_columna(self):
        g = agrega("grupos=salida")["data"]["2019-03-01T13:00:00"]
        self.assertEqual(g["total"], 3)
        self.assertNotIn("importe", g)

    def test_sin_extremos_ni_ajustes_continuos(self):
        self.assertIn("error", agrega("estadisticos=minimo"))
        self.assertIn("error", agrega("estadisticos=maximo"))
        for g in importes(agrega()):
            self.assertEqual(set(g), {"count", "avg", "stdev"})

    def test_cuantiles_exigen_k_valores_a_cada_lado(self):
        g = agrega("grupos=ninguno&columnas=importe&cuantiles=0,0.5,0.75,1")["data"][""]["importe"]
        self.assertEqual(g["cuantiles"], {"0.0": None, "0.5": None, "0.75": None, "1.0": None})
        from agregacion import estadisticos
        g = estadisticos(range(10), ["cuantiles", "mediana"], [0.1, 0.3, 0.7, 0.9], k=3)
        self.assertEqual([g["cuantiles"][q] is None for q in ("0.1", "0.3", "0.7", "0.9")],
                         [True, False, False, True])
        self.assertEqual(g["mediana"], 4.5)

    def test_factor_fraccionario_rechazado(self):
        self.assertIn("error", agrega("factor=1.5"))

    def test_ventana_no_corta_celdas(self):
        base = agrega("grupos=ninguno&from=2019-03-01T10:00&interval=600")
        cortada = agrega("grupos=ninguno&from=2019-03-01T10:00:30&interval=600")
        self.assertEqual(totales(base), [7])
        self.assertEqual(totales(cortada), [3])              # la celda de las 10 sale entera
        self.assertEqual(agrega("from=2019-03-01T10:00&interval=30")["data"], {})

    def test_poisson_sobre_filas_publicables(self):
        s = agrega("grupos=ninguno&poisson=1")["poisson"][""]
        self.assertEqual((s["total"], s["intervalos"]), (7, 4))

    def test_info_publica_el_minimo(self):
        self.assertEqual(json.loads(ap.pide("GET", "/api/info/")[2])[0]["minGrupo"], 3)


class Administrador(unittest.TestCase):
    def test_errores_sin_datos_de_la_tabla(self):
        ap.reinicia()
        ap.sube("viajes", CABECERA + "1;2019-03-01 10:00:05;41,65012;1", geo="lat", tiempo="salida", linea="id")
        ap.pide("PATCH", "/tabla/viajes", "minGrupo=3", admin=True)
        estado, _, texto = ap.pide("GET", "/agregar/viajes/")
        self.assertNotIn("41,65012", texto)

    def test_estadisticos_en_doble_precision(self):
        ap.reinicia()
        ap.sube("viajes", CABECERA + "1;2019-03-01 10:00:05;41.6;16777217\n2;2019-03-01 10:00:06;41.6;16777217",
                geo="lat", tiempo="salida", linea="id")
        ap.pide("PATCH", "/tabla/viajes", "", admin=True)
        g = agrega("grupos=ninguno&columnas=importe&estadisticos=suma,maximo")["data"][""]["importe"]
        self.assertEqual((g["suma"], g["maximo"]), (33554434, 16777217))

    def test_minimo_opcional_y_reversible(self):
        prepara()
        self.assertNotIn("minGrupo", agrega())
        self.assertNotIn("minGrupo", json.loads(ap.pide("GET", "/api/info/")[2])[0])
        for malo in ("1", "-2", "x"):
            self.assertIn("error", ap.pide("PATCH", "/tabla/viajes", "minGrupo=" + malo, admin=True)[2])
        ap.pide("PATCH", "/tabla/viajes", "minGrupo=3", admin=True)
        self.assertEqual(sum(totales(agrega())), 7)
        ap.pide("PATCH", "/tabla/viajes", "minGrupo=0", admin=True)
        self.assertEqual(sum(totales(agrega())), 8)


if __name__ == "__main__":
    unittest.main()
