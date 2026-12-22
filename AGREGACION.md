# Opciones de agregacion en `/agregar`

Texto y codigo sin revisar. Los estadisticos, el ajuste de Poisson, el indice de dispersion y el
umbral de tamaño de grupo son tecnicas estandar (numpy, scipy y control de divulgacion estadistica);
su aplicacion a esta API es propia del repositorio. Sin parametros nuevos y sin `minGrupo`, la
respuesta es la de siempre.

## Parametros

| parametro | efecto |
| --- | --- |
| `grupos=salida,lat` | columnas de tiempo o geografia por las que agrupar; las demas quedan fuera. `grupos=ninguno` da un solo grupo |
| `columnas=importe` | columnas de las que dar estadisticas |
| `exclude=...` | el de siempre: excluye columnas de la clave y de las estadisticas |
| `factor=2` | el de siempre: multiplica la resolucion de tiempo y de geografia |
| `escalaTiempo=1440` | ancho de las cestas de tiempo, en minutos |
| `escalaGeo=600` | ancho de las cestas geograficas, en segundos de arco |
| `estadisticos=media,varianza` | de la lista `media`, `varianza`, `desviacion`, `suma`, `mediana`, `cuantiles`, `minimo`, `maximo`; sustituyen a `avg`, `stdev` y a los ajustes continuos |
| `cuantiles=0.1,0.9` | niveles (por defecto 0.25, 0.5, 0.75) |
| `poisson=1` | ajuste de Poisson a los recuentos por intervalo de tiempo |

`varianza` y `desviacion` son las poblacionales (`ddof=0`), como el `stdev` de siempre. Un parametro
no admisible produce `{"error": ...}`.

```
/agregar/viajes/?grupos=salida&escalaTiempo=1440&columnas=importe&estadisticos=media,cuantiles
/agregar/viajes/?grupos=ninguno&poisson=1&escalaTiempo=60&from=20190301&interval=1440
```

## Reglas

1. **Nada mas fino que la resolucion del administrador.** La resolucion de `/agregar` es el segundo
   valor de `timeDeltas` y de `geoDeltas`. `escalaTiempo` y `escalaGeo` deben ser multiplos enteros
   de ella (y no se combinan con `factor`). Un `factor` menor que 1 se toma como 1.
2. **Los estadisticos pedidos no se calculan sobre columnas de tiempo ni de geografia**: sus
   extremos y cuantiles serian instantes y posiciones sin redondear.
3. **Seleccion de columnas.** Una columna de tiempo o geografia que no se agrupa tampoco tiene
   estadisticas.
4. Las cestas de tiempo se alinean con la epoca unix, de modo que las diarias empiezan a las 00:00
   UTC.

## Ajuste de Poisson

Cuenta filas en intervalos consecutivos de ancho `escalaTiempo` (o la resolucion por `factor`) segun
la primera columna de `tiempo`, incluidos los intervalos vacios. Hay una serie por combinacion de las
columnas geograficas agrupadas. Se publica `lambda` (la media, estimador de maxima verosimilitud),
el indice de dispersion $D=s^2/\bar n$ (con $s^2$ la varianza muestral), el estadistico $(n-1)D$ y su
`p_valor` unilateral contra $\chi^2_{n-1}$: un valor pequeño indica sobredispersion. La aproximacion
$\chi^2$ es pobre cuando $\lambda$ es pequeño. Con ventana (`from` e `interval`) solo entran los
intervalos completos; sin ella, la serie va del primer al ultimo intervalo con datos.

## Tamaño minimo de grupo (opcional)

El administrador lo fija con `PATCH /tabla/{tabla}?minGrupo=5` (entero mayor que 1; `0` lo quita).
Por defecto no hay minimo. `/api/info/` y la respuesta de `/agregar` lo indican. Con $k$ = `minGrupo`:

- **Celda publicable.** Se agrupan las filas por *todas* las columnas de tiempo y geografia a la
  resolucion del administrador, pida lo que pida la consulta. Las celdas con menos de $k$ filas se
  descartan antes de cualquier calculo. Todo grupo publicado es union de celdas de al menos $k$
  filas, asi que cambiar columnas o escala y restar resultados no aisla un grupo menor.
- **Minimo por columna.** Los valores de una columna entran solo si en su celda hay al menos $k$
  numericos y las filas sin valor numerico son cero o al menos $k$.
- **Ventanas.** Entran las celdas temporales contenidas enteras en `[from, from+interval)`, para que
  dos ventanas casi iguales no difieran en una fila.
- **Extremos.** `minimo` y `maximo` se rechazan.
- **Cuantiles.** El de nivel $q$ sobre $n$ valores se publica solo si $n\,\min(q,1-q)\ge k$; en otro
  caso vale `null`. La mediana exige $n\ge 2k$.
- **Ajustes continuos.** `expon`, `weibull_min` y `pareto` se omiten (sus parametros de posicion
  revelan el minimo).
- **Escala.** `factor` debe ser entero, para que las cestas contengan celdas enteras.

El numero de filas descartadas no se publica.

## Limites

- El minimo protege **solo `/agregar`**. `/sample` y `/decalar` siguen publicando filas
  individuales (redondeadas o decaladas), tambien las de celdas pequeñas.
- Sin `minGrupo`, los ajustes continuos de la respuesta de siempre incluyen como posicion el minimo
  sin redondear de cada columna, tambien de tiempos y coordenadas; `avg` y `stdev` se calculan
  igualmente sobre los valores sin redondear.
- Un cuantil publicado sigue siendo (una interpolacion de) valores individuales.
- Comparar respuestas de antes y despues de ampliar la tabla, o de cambiar `minGrupo` o la
  resolucion, puede revelar grupos pequeños. No es privacidad diferencial.
