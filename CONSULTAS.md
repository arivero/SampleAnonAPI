# Estandar de consulta: opciones de URL de OData

Texto y codigo sin revisar. Decision del ticket #4: la API adopta la **sintaxis de opciones de
consulta de OData 4.01** (con `$apply` de la extension de agregacion) como estandar, en un
subconjunto pequeño añadido a los parametros actuales, que siguen igual.

## Comparacion de las cuatro opciones del ticket

| criterio | REST sencillo (actual) | busqueda facetada | DSL de ES / parser Lucene-Solr | OData |
| --- | --- | --- | --- | --- |
| especificacion publicada | ninguna | es un patron de interfaz, sin norma unica | documentacion de cada producto | norma OASIS |
| cabe en un GET legible | si | si | el DSL va en un cuerpo JSON; la sintaxis Lucene si cabe | si |
| filtrar y elegir columnas | con parametros propios | filtrar por valores de faceta | si | `$filter`, `$select` |
| agrupar y agregar | con parametros propios | recuentos por faceta | muy completo (`aggregations`; facetas en Solr) | `$apply` |
| superficie a implementar y vigilar | minima | pequeña | grande: texto, puntuacion, anidamiento | pequeña si se toma un subconjunto |
| control de privacidad | facil | facil | cada tipo de consulta es una via de fuga | facil con gramatica cerrada |
| encaje con datos tabulares con tiempo y lugar | bueno | parcial: faltan rangos y estadisticos | pensado para documentos y texto | bueno |

**Por que OData.** Los datos son tablas con columnas, y OData define filtro, seleccion y agrupacion
sobre tablas con nombres estables en la propia URL. Admite un subconjunto cerrado, que se analiza
con pocas lineas, sin dependencias nuevas, y donde cada operacion admitida puede revisarse frente a
las reglas de [AGREGACION.md](AGREGACION.md). El REST actual es comodo pero cada extension inventa
nombres; las facetas resuelven la navegacion por categorias, una parte del problema; el DSL de ES y
el parser de Lucene estan orientados a busqueda de texto y arrastran una superficie mucho mayor.

Referencias: [OData 4.01, convenciones de URL](https://docs.oasis-open.org/odata/odata/v4.01/odata-v4.01-part2-url-conventions.html),
[extension de agregacion](http://docs.oasis-open.org/odata/odata-data-aggregation-ext/v4.0/odata-data-aggregation-ext-v4.0.html).

## Subconjunto implementado

**Alcance de la conformidad:** solo se toma la sintaxis de la URL. No hay `$metadata`, documento de
servicio, `@odata.context` ni el formato de respuesta o de error de OData; el servidor no es un
servicio OData conforme.

| opcion | `/sample` | `/agregar` | significado |
| --- | --- | --- | --- |
| `$select=a,b` | si | si | columnas devueltas; en `/agregar` equivale a `columnas` |
| `$filter=...` | si | si | comparaciones unidas por `and` |
| `$top=n` | si | no | como mucho n filas (tope 3600), aplicado despues de filtrar |
| `$apply=groupby((a,b))` | no | si | equivale a `grupos`; `groupby(())` da un solo grupo |

`$filter`:

```
filtro     = comparacion *( " and " comparacion )
comparacion = columna SP ( eq | ne | gt | ge | lt | le ) SP literal
literal    = numero | 'cadena' ('' para la comilla) | AAAA-MM-DD[Thh:mm[:ss]]
```

Las fechas se escriben sin zona (OData exige zona en `DateTimeOffset`). Una columna ausente o un
valor de otro tipo que el literal no cumple la condicion, tambien con `ne`. Los nombres de columna
con espacios no se pueden usar. No hay `or`, `not`, parentesis, funciones ni `$orderby`, `$skip`,
`$count`; cualquier otra opcion `$` da `{"error": ...}`. `/decalar` ignora las opciones `$`.

```
curl -k -G "https://HOST/sample/viajes/" --data-urlencode '$select=salida,importe' \
     --data-urlencode '$filter=importe gt 2 and salida ge 2019-03-01' --data-urlencode '$top=100'
curl -k -G "https://HOST/agregar/viajes/" --data-urlencode '$apply=groupby((salida))'
```

## Reglas de privacidad del subconjunto

1. `$filter` compara con valores **redondeados**: en `/sample`, los publicados; en `/agregar`, los de
   la resolucion de agregacion del administrador. No se puede preguntar por un instante o una
   posicion mas finos.
2. En `/agregar` con `$filter`, las columnas de tiempo y geografia no tienen estadisticas (el filtro
   puede dejar una sola fila).
3. Con `minGrupo`, el `$filter` de `/agregar` solo admite columnas de tiempo y geografia, que dejan
   cada celda entera dentro o fuera; las demas permitirian restar consultas y aislar filas.
