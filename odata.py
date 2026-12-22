"""Subconjunto de las opciones de consulta de OData sobre /sample y /agregar (CONSULTAS.md)."""
import datetime
import operator
import re
from urllib.parse import parse_qs

from dateutil.parser import parse

OPERADORES = {"eq": operator.eq, "ne": operator.ne, "gt": operator.gt,
              "ge": operator.ge, "lt": operator.lt, "le": operator.le}
FECHA = re.compile(r"\d{4}-\d\d-\d\d(T\d\d:\d\d(:\d\d(\.\d+)?)?)?$")
ANIO = re.compile(r"\d{4}")
TROZO = re.compile(r"\s*('(?:[^']|'')*'|[^\s']+)\s*")


def _literal(texto):
    if texto.startswith("'"):
        return texto[1:-1].replace("''", "'")
    if FECHA.match(texto):
        return parse(texto)
    try:
        return float(texto)
    except ValueError:
        raise ValueError("$filter: literal no admitido: " + texto)


def filtro(texto, campos):
    """Comparaciones 'columna op literal' unidas por 'and', como lista de ternas."""
    trozos, pos = [], 0
    while pos < len(texto):
        m = TROZO.match(texto, pos)
        if not m:
            raise ValueError("$filter: no se entiende " + texto[pos:])
        trozos.append(m.group(1))
        pos = m.end()
    if len(trozos) % 4 != 3 or any(x != "and" for x in trozos[3::4]):
        raise ValueError("$filter admite comparaciones 'columna op literal' unidas por and")
    condiciones = []
    for i in range(0, len(trozos), 4):
        columna, op, literal = trozos[i:i+3]
        if columna not in campos:
            raise ValueError("$filter: columna desconocida: " + columna)
        if op not in OPERADORES:
            raise ValueError("$filter: operadores admitidos: " + " ".join(OPERADORES))
        condiciones.append((columna, OPERADORES[op], _literal(literal)))
    return condiciones


def cumple(linea, condiciones):
    """Una columna ausente o un valor de otro tipo que el literal no cumple la condicion."""
    for columna, op, literal in condiciones:
        if columna not in linea:
            return False
        valor = linea[columna]
        try:
            if isinstance(literal, float):
                valor = float(valor)
            elif isinstance(literal, datetime.datetime):
                if not ANIO.search(str(valor)):     # parse() leeria "11" como un dia del mes
                    return False
                valor = parse(valor)
            else:
                valor = str(valor)
            if not op(valor, literal):
                return False
        except (ValueError, TypeError, OverflowError):
            return False
    return True


class Consulta:
    """select, filtro, top y grupos pedidos con opciones $; None si no se piden."""

    def __init__(self, query_string, campos, admitidas):
        self.select = self.filtro = self.top = self.grupos = None
        for nombre, valores in parse_qs(query_string, keep_blank_values=True).items():
            if not nombre.startswith("$"):
                continue
            if nombre not in admitidas:
                raise ValueError("%s no se admite aqui; opciones: %s" % (nombre, " ".join(admitidas)))
            if len(valores) > 1:
                raise ValueError(nombre + " repetido")
            valor = valores[0].strip()
            if nombre == "$select":
                self.select = [x.strip() for x in valor.split(",") if x.strip()]
                ajenas = [x for x in self.select if x not in campos]
                if ajenas or not self.select:
                    raise ValueError("$select: columnas desconocidas: " + ",".join(ajenas))
            elif nombre == "$filter":
                self.filtro = filtro(valor, campos)
            elif nombre == "$top":
                if not valor.isdigit():
                    raise ValueError("$top es un entero no negativo")
                self.top = int(valor)
            else:
                m = re.match(r"groupby\(\(([^()]*)\)\)$", valor)
                if not m:
                    raise ValueError("$apply admite solo groupby((columna,...))")
                self.grupos = [x.strip() for x in m.group(1).split(",") if x.strip()]
