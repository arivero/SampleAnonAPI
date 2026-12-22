"""Decalaje temporal con desplazamiento acotado. Derivacion en DECALAJE.md.

Solo usa la biblioteca estandar. El mapa anterior sigue siendo move() en SampleApi.py.

    f(t) = t + (1-p)*u_k + p*u_{k+1},   k = floor(t/M),  p = t/M - k,  |u_k| <= delta < M/2
"""
import datetime
import hashlib
import hmac
from fractions import Fraction
from functools import lru_cache
from math import floor

VERSION_ACOTADO = "nodos-hmac-sha256-v1"
VERSION_ACTUAL = "cityhash-4096-v0"   # move() de SampleApi.py

M_DEFECTO = 4096
# delta = M/4 da pendientes en [1/2, 3/2]: el cociente maxima/minima es 3
DELTA_DEFECTO = 1024

# las fechas publicadas se redondean al microsegundo (0.5 us por extremo)
RESOLUCION = Fraction(1, 10**6)

_EPOCA = datetime.datetime(1970, 1, 1)
_MICRO = datetime.timedelta(microseconds=1)


def comprueba(M, delta):
    if not (M > 0 and 0 <= 2 * delta < M):
        raise ValueError("se requiere M > 0 y 0 <= delta < M/2")


@lru_cache(maxsize=65536)
def desplazamiento(seed, k, delta):
    """Desplazamiento entero u_k del nodo k, en [-floor(delta), floor(delta)]."""
    n = floor(delta)
    h = hmac.new(seed.encode("utf-8"), str(k).encode("ascii"), hashlib.sha256).digest()
    return int.from_bytes(h, "big") % (2 * n + 1) - n


def interpola(t, M, nodo):
    """f(t) para desplazamientos nodo(k) dados. Exacto si t es int o Fraction."""
    t, M = Fraction(t), Fraction(M)
    k = floor(t / M)          # suelo matematico, vale para t < 0
    p = t / M - k
    return t + (1 - p) * nodo(k) + p * nodo(k + 1)


def mueve(t, seed, M=M_DEFECTO, delta=DELTA_DEFECTO):
    """Instante t (segundos) decalado, como Fraction."""
    comprueba(M, delta)
    return interpola(t, M, lambda k: desplazamiento(seed, k, delta))


def decala_fecha(fecha, seed, M=M_DEFECTO, delta=DELTA_DEFECTO):
    """Decala un datetime.

    Una fecha sin zona horaria se trata como hora civil (sin consultar la zona del
    servidor), de modo que las diferencias entre fechas publicadas cumplen las cotas
    respecto a las diferencias entre las originales. Una fecha con zona se pasa a UTC.
    """
    zona = None
    if fecha.utcoffset() is not None:
        fecha = fecha.astimezone(datetime.timezone.utc)
        zona = datetime.timezone.utc
        fecha = fecha.replace(tzinfo=None)
    t = Fraction((fecha - _EPOCA) // _MICRO, 10**6)
    movida = _EPOCA + round(mueve(t, seed, M, delta) * 10**6) * _MICRO
    return movida.replace(tzinfo=zona)


def intervalo_lag(d_pub, M, delta, resolucion=0):
    """Intervalo [min, max] de la espera real d dada la publicada d_pub = f(t2)-f(t1), t2 >= t1.

    resolucion es el error maximo de d_pub (RESOLUCION para fechas publicadas por la API).
    Devuelve Fractions.
    """
    comprueba(M, delta)
    d_pub, M, delta, e = map(Fraction, (d_pub, M, delta, resolucion))
    if d_pub < -e:
        raise ValueError("espera publicada negativa: invierta el orden de las fechas")

    def inferior(x):
        return max(0, x - 2 * delta, x * M / (M + 2 * delta))

    def superior(x):
        return min(x + 2 * delta, x * M / (M - 2 * delta))

    return inferior(max(0, d_pub - e)), superior(max(0, d_pub + e))


def clasifica(d_pub, tau, M, delta, resolucion=0):
    """'dentro' (d <= tau seguro), 'fuera' (d > tau seguro) o 'indeterminado'."""
    bajo, alto = intervalo_lag(d_pub, M, delta, resolucion)
    if alto <= tau:
        return "dentro"
    if bajo > tau:
        return "fuera"
    return "indeterminado"


def identificador(version, seed, M, delta):
    """Identifica el mapa (version, semilla, M, delta) sin revelar la semilla."""
    msg = "id|%s|%s|%s" % (version, M, delta)
    return hmac.new(seed.encode("utf-8"), msg.encode("ascii"), hashlib.sha256).hexdigest()[:16]


def metadatos(mapa, seed):
    """Datos no secretos para interpretar la distorsion. mapa es info['mapa'] o None."""
    if not mapa or mapa["tipo"] == "actual":
        M = 4096
        return {"tipo": "actual", "version": VERSION_ACTUAL,
                "id": identificador(VERSION_ACTUAL, seed, M, M // 2),
                "M": M, "desplazamiento_max": M // 2,
                "pendiente": [1 / M, 2 - 1 / M],
                "escala": "segundos unix (zona horaria del servidor)"}
    M, delta = mapa["M"], mapa["delta"]
    return {"tipo": "acotado", "version": VERSION_ACOTADO,
            "id": identificador(VERSION_ACOTADO, seed, M, delta),
            "M": M, "delta": delta, "desplazamiento_max": delta,
            "pendiente": [1 - 2 * delta / M, 1 + 2 * delta / M],
            "escala": "hora civil; las fechas con zona, en UTC",
            "resolucion_espera": float(RESOLUCION),
            "intervalo_espera": "[max(0, d-2*delta, d/(1+2*delta/M)), min(d+2*delta, d/(1-2*delta/M))]"}


def configura(actual, tipo=None, M=None, delta=None):
    """Nueva configuracion info['mapa'] a partir de la anterior y los parametros de PATCH."""
    actual = actual or {"tipo": "actual"}
    tipo = tipo or actual["tipo"]
    if tipo == "actual":
        if M or delta:
            raise ValueError("M y delta solo se aplican a mapa=acotado")
        return {"tipo": "actual"}
    if tipo != "acotado":
        raise ValueError("mapa debe ser 'actual' o 'acotado'")
    nuevo_M = int(M) if M else actual.get("M", M_DEFECTO)
    if delta:
        nuevo_delta = int(delta)
    elif M:
        nuevo_delta = nuevo_M // 4
    else:
        nuevo_delta = actual.get("delta", nuevo_M // 4)
    comprueba(nuevo_M, nuevo_delta)
    return {"tipo": "acotado", "M": nuevo_M, "delta": nuevo_delta}
