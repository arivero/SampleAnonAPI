# Tablas enlazadas y rotacion de semillas

Texto y codigo sin revisar. Politica del ticket #5 sobre quien comparte la semilla de `/decalar`.
La rotacion de claves es practica habitual; las reglas concretas son propias de esta API.

Dos tablas estan **enlazadas** cuando comparten semilla. Con el mismo mapa, sus instantes publicados
se pueden comparar entre si; eso permite estudiar trasbordos y tambien cruzar registros.

## Reglas

1. **Quien enlaza.** Solo el administrador, con `PATCH /tabla/{destino}?familia={origen}`. El usuario
   publico no puede elegir semilla (el parametro `seed` de `/decalar` no existe).
2. **Que origen.** Cualquier tabla no borrada, salvo que se haya cerrado con `?enlazable=no` (por
   defecto es enlazable). El cierre alcanza a todas las tablas con esa semilla; no deshace enlaces ya
   hechos. La marca pertenece a la
   tabla: si una tabla cerrada se enlaza a otra con `familia`, queda cerrada la semilla de toda esa
   familia; si sale de ella con `rotar=tabla`, la semilla anterior vuelve a ser enlazable salvo que
   otra tabla la cierre.
3. **Que se copia.** La semilla y el mapa (`tipo`, `M`, `delta`), como estan en ese momento. No se
   copian datos, redondeos, `minGrupo` ni `enlazable`, y los cambios posteriores del origen no se
   propagan.
4. **Cuando se rota.** Las semillas son permanentes hasta que el administrador las rota; no hay
   rotacion automatica, porque cada version nueva de datos ya publicados debilita la proteccion.
   Rotar ante sospecha de que la semilla o el mapa se han reconstruido o filtrado.
   - `?rotar=tabla`: semilla nueva solo para esa tabla, que sale de su familia.
   - `?rotar=familia`: una misma semilla nueva para todas las tablas no borradas que compartian la
     anterior. Es la opcion ante una filtracion.
5. **Datos ya publicados.** No se pueden retirar: quien los descargo los conserva. El servidor
   descarta la semilla anterior y sirve a partir de entonces solo la nueva version; el registro
   (`/api/log/`) guarda los identificadores anterior y nuevo. Copiar otra semilla con `familia` sobre
   una tabla ya publicada, o cambiar su mapa, tiene los mismos efectos.
6. **Identificador de version.** `/decalar` y `/api/info/` publican `mapa.id` (16 cifras
   hexadecimales, HMAC de version, `M` y `delta` con la semilla). Dos respuestas son comparables solo
   si tienen el mismo `id`; al rotar o cambiar el mapa, cambia.

```
curl -k -X PATCH "https://HOST/tabla/viajes?enlazable=no"   -H "Authorization: Basic ...."
curl -k -X PATCH "https://HOST/tabla/viajes?rotar=familia"  -H "Authorization: Basic ...."
```

Como todo `PATCH`, estas llamadas dejan la tabla indicada en estado `activa` salvo que se pase
`estado=`. Las demas tablas de la familia conservan su estado.

## Limites

- Quien tenga dos versiones de la misma fila (antes y despues de rotar) dispone de dos
  desplazamientos del mismo instante y puede acotarlo mejor.
- Una tabla borrada conserva su semilla en la base de datos; no se puede usar como origen.
- La rotacion afecta a los tiempos. El ruido que `/decalar` suma a las coordenadas no usa la semilla:
  cambia en cada peticion, y promediando muchas respuestas se estima la posicion con mas precision
  que la resolucion del administrador.
