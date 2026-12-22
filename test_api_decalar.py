"""PATCH y /decalar de la API con falcon, peewee y pyhash sustituidos por maquetas
(no hace falta servidor ni base de datos).

Ejecutar con: python3 -m unittest test_api_decalar -v
"""
import datetime
import importlib
import json
import sys
import types
import unittest
from unittest import mock


MODULOS = ("SampleApi", "agrega", "agregacion", "aplicacion", "auth", "decala", "enlaces", "flujos", "info", "lotes", "mapas",
           "modelos", "muestra", "odata", "tabla")


class Cualquiera(mock.MagicMock):
    pass


class DoesNotExist(Exception):
    pass


def modulo(nombre, **attrs):
    m = types.ModuleType(nombre)
    m.__dict__.update(attrs)
    return m


def carga_api():
    campo = Cualquiera
    falcon = modulo("falcon", API=Cualquiera(), before=lambda f: (lambda c: c))
    nombres = dict(Model=object, CharField=campo, ForeignKeyField=campo, TimestampField=campo,
                   DateTimeField=campo, IntegerField=campo, SQL=campo, fn=Cualquiera(),
                   DoesNotExist=DoesNotExist)
    maquetas = {
        "apispec": modulo("apispec", APISpec=Cualquiera()),
        "falcon": falcon,
        "falcon_swagger_ui": modulo("falcon_swagger_ui", register_swaggerui_app=Cualquiera()),
        "falcon_apispec": modulo("falcon_apispec", FalconPlugin=Cualquiera()),
        "falcon_cors": modulo("falcon_cors", CORS=Cualquiera()),
        "crypt": modulo("crypt"),
        "numpy": modulo("numpy"),
        "scipy": modulo("scipy"),
        "scipy.stats": modulo("scipy.stats"),
        "dateutil": modulo("dateutil"),
        "dateutil.parser": modulo("dateutil.parser", parse=datetime.datetime.fromisoformat),
        "ciso8601": modulo("ciso8601", parse_datetime=datetime.datetime.fromisoformat),
        "pyhash": modulo("pyhash", city_64=lambda: (lambda b, s: 7)),
        "peewee": modulo("peewee", **nombres),
        "playhouse": modulo("playhouse"),
        "playhouse.postgres_ext": modulo("playhouse.postgres_ext", PostgresqlExtDatabase=Cualquiera(),
                                         ArrayField=campo, BinaryJSONField=campo, JSONField=campo),
    }
    with mock.patch.dict(sys.modules, maquetas):
        for nombre in MODULOS:
            sys.modules.pop(nombre, None)
        importlib.import_module("SampleApi")
        return types.SimpleNamespace(**{n: sys.modules[n] for n in MODULOS})


class Api(unittest.TestCase):
    def setUp(self):
        self.api = carga_api()
        self.tablas = {}
        for nombre, semilla in (("viajes", "aa"), ("pagos", "bb")):
            t = Cualquiera()
            t.name, t.estado = nombre, "activa"
            t.info = {"baseSeed": semilla, "timeDeltas": [60, 600, 4096], "geoDeltas": [20, 20, 20]}
            t.blurDict = {"hora": "tiempo"}
            t.lines.count.return_value = 2
            t.lines.limit.side_effect = lambda n: [
                types.SimpleNamespace(line={"hora": h}) for h in ("2019-03-31T01:59:00", "2019-03-31T03:01:00", "x")]
            self.tablas[nombre] = t
        Sheet = Cualquiera()
        Sheet.name = mock.Mock(__eq__=lambda s, o: o)

        def get(nombre):
            if nombre not in self.tablas:
                raise DoesNotExist
            return self.tablas[nombre]
        Sheet.get.side_effect = get
        self.api.tabla.Sheet = self.api.decala.Sheet = Sheet
        self.api.tabla.UploadLog = Cualquiera()

    def llama(self, metodo, tabla, **params):
        resp = types.SimpleNamespace(body=None)
        req = types.SimpleNamespace(params=params)
        extra = ("admin",) if metodo == "on_patch" else ()
        recurso = self.api.tabla.Table() if metodo == "on_patch" else self.api.decala.Decala()
        getattr(recurso, metodo)(req, resp, tabla, *extra)
        return json.loads(resp.body)

    def test_mapa_actual_por_defecto(self):
        r = self.llama("on_get", "viajes")
        self.assertEqual(r["mapa"]["version"], "cityhash-4096-v0")
        self.assertEqual(len(r["data"]), 3)
        self.assertIsNotNone(r["data"][2]["hora"])

    def test_mapa_acotado_y_familia(self):
        self.llama("on_patch", "viajes", mapa="acotado", M="600", delta="100")
        a = self.llama("on_get", "viajes")
        self.assertEqual((a["mapa"]["M"], a["mapa"]["delta"]), (600, 100))
        t = [datetime.datetime.fromisoformat(x["hora"]) for x in a["data"][:2]]
        self.assertLessEqual(abs((t[1] - t[0]).total_seconds() - 62 * 60), 200)
        self.assertIsNone(a["data"][2]["hora"])
        self.llama("on_patch", "pagos", familia="viajes")
        b = self.llama("on_get", "pagos")
        self.assertEqual(a["data"], b["data"])
        self.assertEqual(a["mapa"], b["mapa"])

    def test_errores_no_guardan(self):
        for params in (dict(mapa="acotado", M="10", delta="5"), dict(familia="nada"),
                       dict(familia="viajes", delta="1"),
                       dict(familia=["viajes", "pagos"])):
            self.assertIn("error", self.llama("on_patch", "pagos", **params))
        self.tablas["pagos"].save.assert_not_called()
        self.assertEqual(self.tablas["pagos"].info["baseSeed"], "bb")


if __name__ == "__main__":
    unittest.main()
