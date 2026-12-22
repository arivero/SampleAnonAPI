"""Arnes para probar la API completa con falcon y peewee reales sobre un PostgreSQL temporal.

El servidor de pruebas vive en un directorio temporal, escucha solo en un socket local y se
borra al terminar. pyhash no compila en entornos actuales y se sustituye por un hash
determinista (ver PRUEBAS.md).
"""
import atexit
import glob
import hashlib
import importlib
import io
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
CLAVE = "clave-de-pruebas"
FRONTERA = "XXfronteraXX"
_api = None


def _ejecutable(nombre):
    ruta = shutil.which(nombre)
    candidatos = sorted(glob.glob("/usr/lib/postgresql/*/bin/" + nombre))
    return ruta or (candidatos[-1] if candidatos else None)


def _arranca_postgres():
    initdb, pg_ctl, createdb = map(_ejecutable, ("initdb", "pg_ctl", "createdb"))
    if not (initdb and pg_ctl and createdb):
        raise unittest.SkipTest("no hay binarios de PostgreSQL")
    base = tempfile.mkdtemp(prefix="pg")
    datos = os.path.join(base, "d")
    callado = dict(check=True, stdout=subprocess.DEVNULL)
    subprocess.run([initdb, "-D", datos, "-U", "ayto", "--auth=trust", "-E", "UTF8",
                    "--locale=C", "--no-sync"], **callado)
    subprocess.run([pg_ctl, "-D", datos, "-w", "-l", os.path.join(base, "log"), "-o",
                    "-k %s -c listen_addresses='' -c fsync=off" % base, "start"], **callado)

    def para():
        subprocess.run([pg_ctl, "-D", datos, "-m", "immediate", "stop"], stdout=subprocess.DEVNULL)
        shutil.rmtree(base, ignore_errors=True)
    atexit.register(para)
    for variable in ("PGPORT", "PGPASSWORD", "PGSERVICE", "PGHOSTADDR"):
        os.environ.pop(variable, None)
    os.environ["PGHOST"] = base
    subprocess.run([createdb, "-h", base, "-U", "ayto", "movilidad"], **callado)


def _hash_de_pruebas():
    def city_64():
        return lambda dato, seed="": int.from_bytes(
            hashlib.sha256(str(seed).encode() + dato).digest()[:8], "big")
    modulo = types.ModuleType("pyhash")
    modulo.city_64 = city_64
    return modulo


def modulos_del_repo():
    return [m for m in list(sys.modules.values())
            if os.path.dirname(os.path.abspath(getattr(m, "__file__", None) or "/")) == AQUI]


def carga_api():
    """Importa SampleApi contra el PostgreSQL temporal (una vez por proceso)."""
    global _api
    if _api is None:
        try:
            import falcon
            import peewee  # noqa: F401
            import psycopg2  # noqa: F401
            import cgi, crypt  # noqa: F401,E401
        except ImportError as e:
            raise unittest.SkipTest("falta una dependencia: %s" % e)
        if not hasattr(falcon, "API"):
            raise unittest.SkipTest("se necesita falcon 1.4")
        os.environ["TZ"] = "UTC"
        time.tzset()
        _arranca_postgres()
        sys.modules["pyhash"] = _hash_de_pruebas()
        sys.modules.pop("SampleApi", None)
        _api = importlib.import_module("SampleApi")
        for m in modulos_del_repo():
            if hasattr(m, "sha512hexdigestedAdmin"):
                m.sha512hexdigestedAdmin = hashlib.sha512(CLAVE.encode()).hexdigest()
    return _api


def reinicia():
    """Tablas vacias y aleatoriedad reproducible."""
    api = carga_api()
    api.db.connect(reuse_if_open=True)
    modelos = [api.Lines, api.UploadLog, api.Sheet]
    api.db.drop_tables(modelos)
    api.db.create_tables(modelos, safe=False)
    api.db.close()
    import crypt
    import secrets
    contador = [0]

    def token_hex(n=32):
        contador[0] += 1
        return ("%02x" % contador[0]) * n
    secrets.token_hex = token_hex
    crypt.mksalt = lambda *a, **k: "$1$salsalsa"
    random.seed(0)


def pide(metodo, ruta, query="", admin=False, cuerpo=None, tipo=None):
    """Devuelve (estado, content-type, texto). Una excepcion no capturada da estado = su nombre."""
    from base64 import b64encode
    from falcon import testing
    api = carga_api()
    cabeceras = {}
    if admin:
        clave = CLAVE if admin is True else admin
        cabeceras["Authorization"] = "Basic " + b64encode(("yo:" + clave).encode()).decode()
    if tipo:
        cabeceras["Content-Type"] = tipo
    env = testing.create_environ(method=metodo, path=ruta, query_string=query, headers=cabeceras,
                                 body=cuerpo or b"")
    env["wsgi.input"] = io.BytesIO(cuerpo or b"")   # como un servidor WSGI real
    inicio = {}

    def responde(estado, cabeceras_respuesta, exc_info=None):
        inicio.update(estado=estado, tipo=dict(cabeceras_respuesta).get("content-type"))
    try:
        trozos = api.app(env, responde)
        texto = b"".join(trozos).decode("utf-8")
    except Exception as e:
        api.db.close()
        return (type(e).__name__, None, "")
    return (inicio["estado"], inicio["tipo"], texto)


def sube(tabla, csv, admin=True, **campos):
    formulario = dict(geo="", tiempo="", linea="", ids="", ignore="")
    formulario.update(campos)
    partes = []
    for nombre, valor in formulario.items():
        partes.append('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                      % (FRONTERA, nombre, valor))
    partes.append('--%s\r\nContent-Disposition: form-data; name="fileName"; filename="t.csv"\r\n'
                  'Content-Type: text/csv\r\n\r\n%s\r\n--%s--\r\n' % (FRONTERA, csv, FRONTERA))
    return pide("POST", "/tabla/" + tabla, admin=admin, cuerpo="".join(partes).encode(),
                tipo="multipart/form-data; boundary=" + FRONTERA)
