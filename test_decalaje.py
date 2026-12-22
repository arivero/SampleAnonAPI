"""Pruebas de decalaje.py. Ejecutar con: python3 -m unittest test_decalaje -v

Las comprobaciones enumeran todos los desplazamientos de nodo en casos pequeños,
con fracciones exactas y sin usar las formulas que comprueban.
"""
import ast
import datetime
import itertools
import os
import unittest
from fractions import Fraction as F

import decalaje as dc

AQUI = os.path.dirname(os.path.abspath(__file__))
CASOS = [(5, 2), (6, 1), (4, 1)]   # (M, delta)
CELDAS = 4                          # nodos 0..4
PASOS = 3                           # puntos por segundo


def mapas(M, delta):
    """Todos los mapas sobre [0, CELDAS*M), muestreados en una rejilla."""
    rejilla = [F(i, PASOS) for i in range(CELDAS * M * PASOS)]
    for u in itertools.product(range(-delta, delta + 1), repeat=CELDAS + 1):
        yield rejilla, [dc.interpola(t, M, u.__getitem__) for t in rejilla], u


class Cotas(unittest.TestCase):
    def test_interpolacion_en_nodos_y_dentro(self):
        u = {0: 2, 1: -2}
        self.assertEqual(dc.interpola(0, 5, u.get), 2)
        self.assertEqual(dc.interpola(F(5, 4), 5, u.get), F(5, 4) + 1)

    def test_extremos_exactos(self):
        """Fuerza bruta: el maximo de |d'-d| es 2*delta*min(1,d/M) y la pendiente es extrema."""
        for M, delta in CASOS:
            peor = {}
            pendientes = set()
            for t, f, _ in mapas(M, delta):
                for i in range(len(t)):
                    self.assertLessEqual(abs(f[i] - t[i]), delta)
                for i in range(len(t) - 1):
                    pendientes.add((f[i + 1] - f[i]) * PASOS)
                for n in range(1, (CELDAS - 1) * M * PASOS):
                    m = max(abs((f[i + n] - f[i]) - F(n, PASOS)) for i in range(len(t) - n))
                    peor[n] = max(m, peor.get(n, 0))
            self.assertEqual(min(pendientes), 1 - F(2 * delta, M))
            self.assertEqual(max(pendientes), 1 + F(2 * delta, M))
            for n, m in peor.items():
                self.assertEqual(m, 2 * delta * min(1, F(n, PASOS) / M), (M, delta, n))

    def test_intervalo_es_exacto(self):
        """I(d') contiene toda espera real posible y sus extremos se alcanzan."""
        for M, delta in CASOS:
            # d'=d+2*delta*min(1,d/M)*s con s en [-1,1]: conjunto de d compatibles con d'
            fino = [F(i, 420) for i in range(0, 420 * 3 * M)]
            for d_pub in (F(1, 3), F(1), F(M, 2), F(M), F(2 * M)):
                bajo, alto = dc.intervalo_lag(d_pub, M, delta)
                compatible = lambda d: abs(d_pub - d) <= 2 * delta * min(1, d / M)
                self.assertTrue(compatible(bajo) and compatible(alto))
                for d in fino:
                    self.assertEqual(compatible(d), bajo <= d <= alto, (M, delta, d_pub, d))

    def test_clasificador_nunca_se_equivoca(self):
        for M, delta in CASOS:
            vistos = set()
            for t, f, _ in mapas(M, delta):
                for i in range(0, len(t), 4):
                    for j in range(i, len(t), 5):
                        d, d_pub = t[j] - t[i], f[j] - f[i]
                        bajo, alto = dc.intervalo_lag(d_pub, M, delta)
                        self.assertTrue(bajo <= d <= alto)
                        for tau in (2, M):
                            c = dc.clasifica(d_pub, tau, M, delta)
                            vistos.add(c)
                            if c != "indeterminado":
                                self.assertEqual(c, "dentro" if d <= tau else "fuera")
            self.assertEqual(vistos, {"dentro", "fuera", "indeterminado"})

    def test_fronteras_del_clasificador(self):
        # M=4096, delta=1024: para d' <= M/2 el intervalo es [2d'/3, 2d']
        self.assertEqual(dc.intervalo_lag(600, 4096, 1024), (400, 1200))
        self.assertEqual(dc.clasifica(600, 1200, 4096, 1024), "dentro")
        self.assertEqual(dc.clasifica(600, 1199, 4096, 1024), "indeterminado")
        self.assertEqual(dc.clasifica(600, 400, 4096, 1024), "indeterminado")  # inf == tau
        self.assertEqual(dc.clasifica(600, 399, 4096, 1024), "fuera")
        # esperas largas: manda d' +- 2*delta
        self.assertEqual(dc.intervalo_lag(100000, 4096, 1024), (97952, 102048))
        self.assertEqual(dc.intervalo_lag(0, 4096, 1024), (0, 0))
        self.assertEqual(dc.clasifica(600, 1200, 4096, 1024, dc.RESOLUCION), "indeterminado")
        self.assertRaises(ValueError, dc.intervalo_lag, -1, 4096, 1024)
        self.assertEqual(dc.intervalo_lag(600, 4096, 0), (600, 600))

    def test_parametros_invalidos(self):
        for M, delta in [(0, 0), (-4, 1), (4, 2), (4, -1)]:
            self.assertRaises(ValueError, dc.mueve, 0, "s", M, delta)


class MapaConSemilla(unittest.TestCase):
    def test_desplazamientos(self):
        us = [dc.desplazamiento("abc", k, 3) for k in range(-300, 300)]
        self.assertEqual(set(us), set(range(-3, 4)))
        self.assertEqual(dc.mueve(-200 * 7, "abc", 7, 3), -200 * 7 + us[100])

    def test_cotas_muchas_celdas_y_negativos(self):
        M, delta = 100, 49
        ts = [F(i * 37, 3) - 3000 for i in range(500)]
        fs = [dc.mueve(t, "semilla", M, delta) for t in ts]
        for t, f in zip(ts, fs):
            self.assertLessEqual(abs(f - t), delta)
        for (t1, f1), (t2, f2) in itertools.combinations(list(zip(ts, fs))[::7], 2):
            self.assertTrue((1 - F(98, 100)) * (t2 - t1) <= f2 - f1 <= (1 + F(98, 100)) * (t2 - t1))
        # continuidad en los nodos, tambien en t<0
        e = F(1, 10**9)
        for k in range(-20, 20):
            salto = dc.mueve(k * M + e, "semilla", M, delta) - dc.mueve(k * M - e, "semilla", M, delta)
            self.assertLessEqual(salto, 2 * e * (1 + F(98, 100)))
            self.assertGreater(salto, 0)

    def test_fechas(self):
        base = datetime.datetime(1969, 12, 31, 20, 0, 0, 123456)
        fechas = [base + datetime.timedelta(seconds=613 * i) for i in range(60)]
        pub = [dc.decala_fecha(x, "s") for x in fechas]
        for i in range(len(fechas)):
            for j in range(i, len(fechas)):
                d = F((fechas[j] - fechas[i]) // dc._MICRO, 10**6)
                dp = F((pub[j] - pub[i]) // dc._MICRO, 10**6)
                bajo, alto = dc.intervalo_lag(dp, 4096, 1024, dc.RESOLUCION)
                self.assertTrue(bajo <= d <= alto)
        zona = datetime.timezone(datetime.timedelta(hours=2))
        con_zona = dc.decala_fecha(base.replace(tzinfo=zona), "s")
        self.assertEqual(con_zona.utcoffset(), datetime.timedelta(0))
        self.assertLessEqual(abs(con_zona - base.replace(tzinfo=zona)), datetime.timedelta(seconds=1024))

    def test_identificador_y_metadatos(self):
        m = {"tipo": "acotado", "M": 4096, "delta": 1024}
        a = dc.metadatos(m, "secreta")
        self.assertEqual(a["pendiente"], [0.5, 1.5])
        self.assertNotIn("secreta", str(a))
        self.assertEqual(a["id"], dc.metadatos(dict(m), "secreta")["id"])
        self.assertNotEqual(a["id"], dc.metadatos(m, "otra")["id"])
        self.assertNotEqual(a["id"], dc.metadatos(dict(m, delta=1), "secreta")["id"])
        viejo = dc.metadatos(None, "secreta")
        self.assertEqual((viejo["version"], viejo["desplazamiento_max"]), (dc.VERSION_ACTUAL, 2048))

    def test_configura(self):
        self.assertEqual(dc.configura(None, "acotado"), {"tipo": "acotado", "M": 4096, "delta": 1024})
        self.assertEqual(dc.configura(None, "acotado", "600"), {"tipo": "acotado", "M": 600, "delta": 150})
        previo = {"tipo": "acotado", "M": 600, "delta": 10}
        self.assertEqual(dc.configura(previo, "", "", "20"), {"tipo": "acotado", "M": 600, "delta": 20})
        self.assertEqual(dc.configura(previo, "actual"), {"tipo": "actual"})
        for args in [(None, "otro"), (None, "", "600"), (None, "acotado", "600", "300"), (None, "acotado", "x")]:
            self.assertRaises(ValueError, dc.configura, *args)


class MapaActual(unittest.TestCase):
    def test_propiedades_de_move(self):
        """Ejecuta move() tal como esta en SampleApi.py con un hash elegido."""
        with open(os.path.join(AQUI, "SampleApi.py"), encoding="utf-8") as fh:
            arbol = ast.parse(fh.read())
        nodo = [n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name == "move"]
        import sys
        M = 4096
        u = {M: M // 2 - 1, 2 * M: -M // 2}
        entorno = {"sys": sys,
                   "hasher": lambda b, seed: u.get(int.from_bytes(b, sys.byteorder), 0) + M // 2}
        exec(compile(ast.Module(body=nodo, type_ignores=[]), "SampleApi.py", "exec"), entorno)
        move = entorno["move"]
        # un intervalo real de M segundos se publica como 1 segundo
        self.assertEqual(move(2 * M) - move(M), 1)
        self.assertEqual(move(M, multiplo=10), M + M // 2 - 1)  # el argumento se ignora


if __name__ == "__main__":
    unittest.main()
