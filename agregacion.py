"""Opciones de /agregar: columnas, escalas, estadisticos, Poisson y minimo de grupo.

Reglas y limites en AGREGACION.md.
"""
import datetime
from collections import Counter, defaultdict
from math import ceil, floor

import numpy
import scipy.stats
from dateutil.parser import parse

ESTADISTICOS = ("media", "varianza", "desviacion", "suma", "mediana", "cuantiles", "minimo", "maximo")
EXTREMOS = ("minimo", "maximo")
CUANTILES_DEFECTO = (0.25, 0.5, 0.75)
MAX_INTERVALOS = 1000000


class Rechazo(ValueError):
    """Peticion no admisible cuyo mensaje puede publicarse (no contiene datos de la tabla)."""


def lista(valor):
    """Parametro de falcon (cadena o lista si lleva comas) como lista."""
    if valor is None:
        return None
    if isinstance(valor, str):
        valor = valor.split(",")
    return [x for x in valor if x]


def cubo_geo(valor, ancho):
    """Inicio de la celda, en segundos de arco."""
    coord = int(float(valor) * 60 * 60)
    return coord - coord % ancho


def fecha_de(valor):
    try:
        return parse(valor)
    except Exception:
        return parse("1975-01-01 00:00:00.000")


def cubo_tiempo(segundos, ancho):
    return segundos - segundos % ancho


def _multiplo(params, nombre, base, unidad):
    """Ancho pedido (en unidades de 'unidad' segundos), multiplo entero de la resolucion base."""
    texto = params[nombre]
    try:
        ancho = int(texto) * unidad
    except (TypeError, ValueError):
        raise ValueError(nombre + " debe ser un entero")
    if ancho < base or ancho % base:
        raise ValueError("%s debe ser un multiplo de la resolucion del administrador (%s)"
                         % (nombre, base // unidad if base % unidad == 0 else base / unidad))
    return ancho


class Opciones:
    """Lee y valida los parametros de una peticion. ValueError si no son admisibles."""

    def __init__(self, params, tabla, consulta=None):
        info = tabla.info
        self.blur = tabla.blurDict
        self.k = int(info.get("minGrupo") or 0)
        factor = float(params.get("factor", "1.0"))
        if not factor >= 1.0:
            factor = 1.0
        base_t, base_g = int(info["timeDeltas"][1]), int(info["geoDeltas"][1])
        self.base_tiempo, self.base_geo = base_t, base_g
        escalas = [n for n in ("escalaTiempo", "escalaGeo") if n in params]
        if escalas and "factor" in params:
            raise ValueError("factor no se combina con escalaTiempo ni escalaGeo")
        if self.k and factor != floor(factor):
            raise ValueError("con minGrupo el factor debe ser entero")
        self.ancho_tiempo = int(base_t * factor)
        self.ancho_geo = int(base_g * factor)
        if "escalaTiempo" in params:
            self.ancho_tiempo = _multiplo(params, "escalaTiempo", base_t, 60)
        if "escalaGeo" in params:
            self.ancho_geo = _multiplo(params, "escalaGeo", base_g, 1)

        self.grupos = lista(params.get("grupos"))
        if self.grupos == ["ninguno"]:
            self.grupos = []
        ajenas = [x for x in self.grupos or [] if x not in self.blur]
        if ajenas:
            raise ValueError("grupos solo admite columnas de tiempo o geografia: " + ",".join(ajenas))
        self.columnas = lista(params.get("columnas"))
        ajenas = [x for x in self.columnas or [] if x not in tabla.fields]
        if ajenas:
            raise ValueError("columnas desconocidas: " + ",".join(ajenas))

        self.filtro = None
        if consulta:
            if consulta.grupos is not None:
                if self.grupos is not None:
                    raise ValueError("$apply no se combina con grupos")
                self.grupos = consulta.grupos
                if any(x not in self.blur for x in self.grupos):
                    raise ValueError("$apply agrupa solo por columnas de tiempo o geografia")
            if consulta.select is not None:
                if self.columnas is not None:
                    raise ValueError("$select no se combina con columnas")
                self.columnas = consulta.select
            self.filtro = consulta.filtro
            if self.k and any(c not in self.blur for c, _, _ in self.filtro or []):
                raise ValueError("con minGrupo, $filter solo admite columnas de tiempo o geografia")

        self.pedidos = lista(params.get("estadisticos"))
        cuantiles = lista(params.get("cuantiles"))
        if cuantiles is not None:
            self.pedidos = self.pedidos or []
            if "cuantiles" not in self.pedidos:
                self.pedidos.append("cuantiles")
        ajenos = [x for x in self.pedidos or [] if x not in ESTADISTICOS]
        if ajenos:
            raise ValueError("estadisticos admite: " + ",".join(ESTADISTICOS))
        try:
            self.cuantiles = [float(q) for q in cuantiles] if cuantiles else list(CUANTILES_DEFECTO)
        except ValueError:
            raise ValueError("cuantiles son numeros entre 0 y 1")
        if not all(0 <= q <= 1 for q in self.cuantiles):
            raise ValueError("cuantiles son numeros entre 0 y 1")
        if self.k and any(x in EXTREMOS for x in self.pedidos or []):
            raise ValueError("con minGrupo no se publican extremos")

        self.poisson = params.get("poisson", "") in ("1", "si", "true")
        if self.poisson and "tiempo" not in self.blur.values():
            raise ValueError("poisson necesita una columna de tiempo")

        self.nuevas = bool(self.k or escalas or self.poisson or self.pedidos is not None
                           or self.grupos is not None or self.columnas is not None
                           or self.filtro is not None)

    def agrupa(self, columna):
        return self.grupos is None or columna in self.grupos

    def con_estadistica(self, columna):
        if columna in self.blur:
            #los estadisticos pedidos nunca se calculan sobre tiempos o coordenadas sin redondear
            #tampoco con $filter, que puede dejar una sola fila
            if self.pedidos is not None or self.filtro or not self.agrupa(columna):
                return False
        return self.columnas is None or columna in self.columnas


def redondeada(linea, opciones):
    """La linea con tiempos y coordenadas a la resolucion del administrador (para $filter)."""
    vista = dict(linea)
    for x, tipo in opciones.blur.items():
        if x in linea:
            if tipo == "geo":
                vista[x] = cubo_geo(linea[x], opciones.base_geo) / 3600
            else:
                c = cubo_tiempo(fecha_de(linea[x]).timestamp(), opciones.base_tiempo)
                vista[x] = datetime.datetime.fromtimestamp(c).isoformat()
    return vista


def _numerico(valor):
    try:
        float(valor)
        return True
    except (TypeError, ValueError):
        return False


def celda(fila, opciones):
    """Celda mas fina publicable: todas las columnas de tiempo y geografia a la resolucion del
    administrador, sea cual sea la seleccion de la peticion."""
    clave = [cubo_tiempo(fila.fechaBase.timestamp(), opciones.base_tiempo)]
    for x in sorted(opciones.blur):
        if x in fila.line:
            if opciones.blur[x] == "geo":
                clave.append((x, cubo_geo(fila.line[x], opciones.base_geo)))
            else:
                clave.append((x, cubo_tiempo(fecha_de(fila.line[x]).timestamp(), opciones.base_tiempo)))
    return tuple(clave)


def suprime(filas, opciones):
    """Filas de celdas con al menos k filas.

    Devuelve (filas, ocultas), donde ocultas[i] son las columnas de la fila i que no entran en
    las estadisticas: en su celda menos de k filas tienen valor numerico, o menos de k (pero
    alguna) carecen de el.
    """
    k = opciones.k
    celdas = defaultdict(list)
    for fila in filas:
        celdas[celda(fila, opciones)].append(fila)
    ocultas_de = {}
    for grupo in celdas.values():
        if len(grupo) < k:
            continue
        cuenta = Counter(c for fila in grupo for c, v in fila.line.items()
                         if c in opciones.blur or _numerico(v))
        ocultas = {c for c, n in cuenta.items() if n < k or 0 < len(grupo) - n < k}
        for fila in grupo:
            ocultas_de[id(fila)] = ocultas
    quedan = [f for f in filas if id(f) in ocultas_de]
    return quedan, [ocultas_de[id(f)] for f in quedan]


def en_ventana(filas, inicio, final, ancho):
    """Filas cuya celda temporal cae entera en [inicio, final); final puede ser None."""
    dentro = []
    for fila in filas:
        c = cubo_tiempo(fila.fechaBase.timestamp(), ancho)
        if c >= inicio.timestamp() and (final is None or c + ancho <= final.timestamp()):
            dentro.append(fila)
    return dentro


def estadisticos(serie, pedidos, cuantiles, k=0):
    """Los estadisticos pedidos de una serie no vacia. Con k>0, un cuantil q solo se publica si
    n*min(q,1-q) >= k."""
    serie = numpy.asarray(serie)
    n = len(serie)
    res = {"count": n}

    def cuantil(q):
        if k and n * min(q, 1 - q) < k - 1e-9:
            return None
        return numpy.quantile(serie, q).item()

    for nombre in pedidos:
        if nombre == "media":
            res[nombre] = numpy.mean(serie).item()
        elif nombre == "varianza":
            res[nombre] = numpy.var(serie).item()
        elif nombre == "desviacion":
            res[nombre] = numpy.std(serie).item()
        elif nombre == "suma":
            res[nombre] = numpy.sum(serie).item()
        elif nombre == "minimo":
            res[nombre] = numpy.min(serie).item()
        elif nombre == "maximo":
            res[nombre] = numpy.max(serie).item()
        elif nombre == "mediana":
            res[nombre] = cuantil(0.5)
        elif nombre == "cuantiles":
            res[nombre] = {str(q): cuantil(q) for q in cuantiles}
    return res


def ajusta_poisson(conteos):
    """Ajuste de maxima verosimilitud (lambda = media) e indice de dispersion var/media."""
    conteos = numpy.asarray(conteos, dtype=float)
    n = len(conteos)
    lam = conteos.mean().item()
    res = {"intervalos": n, "total": int(conteos.sum()), "lambda": lam,
           "dispersion": None, "chi2": None, "p_valor": None}
    if n > 1 and lam > 0:
        d = conteos.var(ddof=1).item() / lam
        res["dispersion"] = d
        res["chi2"] = (n - 1) * d
        res["p_valor"] = scipy.stats.chi2.sf((n - 1) * d, n - 1).item()
    return res


def series_poisson(filas, opciones, excluida, inicio=None, final=None):
    """Recuento de filas por intervalo consecutivo de la primera columna de tiempo (fechaBase),
    una serie por combinacion de columnas geograficas agrupadas."""
    ancho = opciones.ancho_tiempo
    geo = [x for x, tipo in opciones.blur.items()
           if tipo == "geo" and opciones.agrupa(x) and not excluida(x)]
    cuentas = defaultdict(Counter)
    for fila in filas:
        clave = ",".join(str(cubo_geo(fila.line[x], opciones.ancho_geo) / 3600)
                         for x in geo if x in fila.line)
        cuentas[clave][int(fila.fechaBase.timestamp() // ancho)] += 1
    vistos = [i for c in cuentas.values() for i in c]
    if not vistos:
        return {}
    #con ventana, solo intervalos enteros dentro de ella
    primero = ceil(inicio.timestamp() / ancho) if inicio else min(vistos)
    ultimo = floor(final.timestamp() / ancho) - 1 if final else max(vistos)
    if ultimo - primero + 1 > MAX_INTERVALOS:
        raise Rechazo("demasiados intervalos: use una escalaTiempo mayor o una ventana")
    series = {}
    for clave, c in cuentas.items():
        conteos = [c[i] for i in range(primero, ultimo + 1)]
        if sum(conteos) > 0:
            series[clave] = dict(ajusta_poisson(conteos), ancho_segundos=ancho)
    return series
