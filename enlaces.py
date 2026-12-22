"""Politica de tablas enlazadas y rotacion de semillas (ENLACES.md)."""
import secrets

import decalaje

ALCANCES = ("tabla", "familia")


def borrada(t):
    return t.estado == "borrada" or "_DELETED_" in t.name


def comprueba_origen(origen, todas):
    """ValueError si no se puede copiar la semilla de 'origen'. El cierre de una tabla alcanza a
    todas las que comparten su semilla."""
    if borrada(origen):
        raise ValueError("no existe la tabla familia " + origen.name)
    semilla = origen.info["baseSeed"]
    for t in [origen] + [x for x in todas if not borrada(x) and x.info.get("baseSeed") == semilla]:
        if t.info.get("enlazable") is False:
            raise ValueError("la semilla de %s no es enlazable" % origen.name)


def identificador(info):
    return decalaje.metadatos(info.get("mapa"), info.get("baseSeed", ""))["id"]


def rota(tabla, alcance, todas):
    """Semilla nueva para la tabla, o para todas las que la comparten. Modifica su info sin
    guardar; devuelve ternas (tabla, id_anterior, id_nuevo). La semilla anterior se descarta."""
    vieja = tabla.info.get("baseSeed")
    afectadas = [tabla]
    if alcance == "familia":
        afectadas += [x for x in todas if x.id != tabla.id and not borrada(x)
                      and x.info.get("baseSeed") == vieja]
    nueva = secrets.token_hex(12)
    cambios = []
    for t in afectadas:
        info = t.info
        antes = identificador(info)
        info["baseSeed"] = nueva
        t.info = info
        cambios.append((t, antes, identificador(info)))
    return cambios
