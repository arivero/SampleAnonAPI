"""Caracterizacion del comportamiento HTTP de la API.

caracterizacion.json se genero con el SampleApi.py de un solo fichero (commit 14149d3),
antes de dividirlo en modulos. Regenerar solo ante un cambio de comportamiento deliberado:

    REGENERAR=1 .venv/py39/bin/python -m unittest test_caracterizacion
"""
import json
import math
import os
import re
import unittest

import arnes_pruebas as ap

DORADO = os.path.join(ap.AQUI, "caracterizacion.json")

VIAJES = """id;usuario;salida;llegada;lat;lon;importe;DNI
1;ana;2019-03-01 10:00:05;2019-03-01 10:07:00;41.65012;-0.88001;1.5;11
2;ana;2019-03-01 10:00:40;2019-03-01 10:09:30;41.65013;-0.88002;2.5;12
3;luis;2019-03-01 10:01:10;2019-03-01 10:21:00;41.65014;-0.88003;3;13
4;eva;2019-03-01 11:15:00;2019-03-01 11:30:00;41.66010;-0.89001;4;14
5;eva;2019-03-01 12:40:00;malo;41.66011;-0.89002;x;15
6;luis;2019-03-02 09:00:00;2019-03-02 09:05:00;41.65015;-0.88004;6;16"""
CAMPOS = dict(geo="lat,lon", tiempo="salida,llegada", linea="id", ids="usuario", ignore="DNI")


def escenario():
    """Secuencia fija de peticiones: (nombre, (estado, tipo, cuerpo))."""
    ap.reinicia()
    g = lambda ruta, q="", **k: ap.pide("GET", ruta, q, **k)
    p = lambda tabla, q="", **k: ap.pide("PATCH", "/tabla/" + tabla, q, **dict(dict(admin=True), **k))
    yield "sin_auth", ap.pide("GET", "/tabla/viajes")
    yield "mala_clave", ap.pide("GET", "/tabla/viajes", admin="otra")
    yield "get_inexistente", g("/tabla/viajes", admin=True)
    yield "post", ap.sube("viajes", VIAJES, **CAMPOS)
    yield "post_otra", ap.sube("pagos", VIAJES, **CAMPOS)
    yield "post_ampliar", ap.sube("viajes", VIAJES.split("\n")[0] + "\n"
                                  "7;eva;2019-03-02 09:30:00;2019-03-02 09:45:00;41.65016;-0.88005;7;17", **CAMPOS)
    yield "get_csv", g("/tabla/viajes", admin=True)
    yield "sample_borrador", g("/sample/viajes/")
    yield "agrega_borrador", g("/agregar/viajes/")
    yield "decala_borrador", g("/decalar/viajes/")
    yield "patch_inexistente", p("nada")
    # falcon 1.4 convierte "1,60" en lista y el codigo falla: se registra tal cual
    yield "patch_comas", p("viajes", "timeDeltas=1,60")
    yield "patch_activa", p("viajes", "descripcion=viajes%20de%20prueba&timeDeltas=1&geoDeltas=20")
    yield "patch_pagos", p("pagos")
    yield "patch_mapa_malo", p("pagos", "mapa=acotado&M=10&delta=5")
    yield "sample", g("/sample/viajes/")
    yield "sample_ventana", g("/sample/viajes/", "from=2019-03-01T10:00:30&interval=80")
    yield "sample_cero", g("/sample/viajes/", "sample=0")
    yield "sample_inexistente", g("/sample/nada/")
    yield "agrega", g("/agregar/viajes/")
    yield "agrega_exclude_uno", g("/agregar/viajes/", "exclude=llegada")
    yield "agrega_exclude_varios", g("/agregar/viajes/", "exclude=llegada,lat,lon,id&factor=24")
    yield "agrega_ventana", g("/agregar/viajes/", "from=2019-03-01T09:00&interval=130&factor=0.5")
    yield "decala_actual", g("/decalar/viajes/")
    yield "patch_acotado", p("viajes", "mapa=acotado&M=600&delta=100")
    yield "decala_acotado", g("/decalar/viajes/", "from=2019-03-01T00:00&interval=1440")
    yield "patch_familia", p("pagos", "familia=viajes")
    yield "decala_familia", g("/decalar/pagos/")
    yield "info", g("/api/info/")
    yield "list", g("/api/list/", admin=True)
    yield "comando_raro", g("/api/otro/", admin=True)
    yield "delete", ap.pide("DELETE", "/tabla/pagos", admin=True)
    yield "delete_inexistente", ap.pide("DELETE", "/tabla/pagos", admin=True)
    yield "log", g("/api/log/", admin=True)
    yield "info_tras_borrar", g("/api/info/")
    yield "no_ruta", g("/nada")
    yield "swagger", g("/static/swagger.json")
    yield "browser", g("/browser/")[:1] + (None, "")


def normaliza(nombre, estado, tipo, texto):
    if nombre == "log":
        texto = re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+", "FECHA", texto)
    try:
        cuerpo = json.loads(texto)
    except ValueError:
        cuerpo = texto
    return {"estado": estado, "tipo": tipo, "cuerpo": cuerpo}


class Caracterizacion(unittest.TestCase):
    maxDiff = None

    def igual(self, esperado, obtenido, donde):
        """Igualdad exacta salvo en reales (tolerancia para los ajustes de scipy)."""
        if isinstance(esperado, float) and isinstance(obtenido, float):
            self.assertTrue(math.isclose(esperado, obtenido, rel_tol=1e-6, abs_tol=1e-9)
                            or (math.isnan(esperado) and math.isnan(obtenido)),
                            (donde, esperado, obtenido))
        elif isinstance(esperado, dict):
            self.assertEqual(list(esperado), list(obtenido), donde)
            for k in esperado:
                self.igual(esperado[k], obtenido[k], donde + "/" + k)
        elif isinstance(esperado, list):
            self.assertEqual(len(esperado), len(obtenido), donde)
            for i, (a, b) in enumerate(zip(esperado, obtenido)):
                self.igual(a, b, "%s/%d" % (donde, i))
        else:
            self.assertEqual(esperado, obtenido, donde)

    def test_mismas_respuestas(self):
        obtenido = {n: normaliza(n, *r) for n, r in escenario()}
        if os.environ.get("REGENERAR"):
            with open(DORADO, "w", encoding="utf-8") as fh:
                json.dump(obtenido, fh, indent=1, ensure_ascii=False)
                fh.write("\n")
        with open(DORADO, encoding="utf-8") as fh:
            esperado = json.load(fh)
        self.assertEqual(list(esperado), list(obtenido))
        for nombre in esperado:
            with self.subTest(nombre):
                self.igual(esperado[nombre], obtenido[nombre], nombre)


if __name__ == "__main__":
    unittest.main()
