# Decalaje temporal con desplazamiento acotado

Texto y codigo sin revisar. La interpolacion lineal entre nodos, las cotas bi-Lipschitz y la
inversion de las cotas son resultados elementales y estandar. Lo propio de este repositorio es
su aplicacion a `/decalar`: la opcion `mapa=acotado`, los metadatos y el clasificador de esperas.
El analisis de partida esta en el ticket #3.

## Mapa actual

`move()` usa nodos cada $M=4096$ segundos, $f(kM)=kM+u_k$ con $u_k$ entero en $[-M/2, M/2-1]$, e
interpola linealmente. La pendiente esta en $[1/M, 2-1/M]$. Un intervalo real de $M$ segundos puede
publicarse como 1 segundo (dos nodos consecutivos con $u=M/2-1$ y $u=-M/2$). Sigue siendo el mapa
por defecto, sin cambios.

## Mapa acotado

Con separacion $M>0$, amplitud $0\le\delta<M/2$, $k=\lfloor t/M\rfloor$ y $p=t/M-k$:

$$
f(t)=t+(1-p)\,u_k+p\,u_{k+1},\qquad |u_k|\le\delta .
$$

El suelo es el matematico, de modo que vale para $t<0$. En $p\to 1$ el valor tiende a
$f((k+1)M)$, luego $f$ es continua.

**Desplazamiento.** $f(t)-t$ es una combinacion convexa de $u_k$ y $u_{k+1}$, luego $|f(t)-t|\le\delta$.

**Pendiente.** Dentro de una celda $f'=1+(u_{k+1}-u_k)/M$. Con $a=2\delta/M<1$ queda
$1-a\le f'\le 1+a$, con igualdad para $u$ alternando entre $-\delta$ y $\delta$.

**Esperas.** Sean $d=t_2-t_1\ge 0$ y $d'=f(t_2)-f(t_1)$. Integrando la pendiente,
$(1-a)\,d\le d'\le(1+a)\,d$; restando los desplazamientos, $|d'-d|\le 2\delta$. Las dos cotas juntas son

$$
|d'-d|\le 2\delta\,\min(1,d/M).
$$

Despejando $d$:

$$
I(d')=\left[\max\left(0,\;d'-2\delta,\;\frac{d'}{1+a}\right),\;\min\left(d'+2\delta,\;\frac{d'}{1-a}\right)\right].
$$

**El intervalo es exacto en el peor caso** (sobre todos los mapas y pares de instantes, con $\delta$
alcanzable por los nodos). Para $d<M$ se toma $t_1,t_2$ en una misma celda con pendiente extrema.
Para $M\le d\le 2M$ se toma $t_1$ en un nodo con $u=-\delta$ y $t_2$ en una celda contigua cuyos dos
nodos valen $\delta$; para $d$ mayor, en cualquier celda posterior con esa propiedad. Los signos
opuestos dan el otro extremo, y los valores intermedios de $u$ cubren el resto. Con la semilla
concreta de una tabla el intervalo es valido y en general holgado.

**Umbral de transbordo** $\tau$ (sobre la espera real):

- `dentro`: $\sup I(d')\le\tau$.
- `fuera`: $\inf I(d')>\tau$.
- `indeterminado`: en los demas casos.

```python
from decalaje import clasifica, intervalo_lag, RESOLUCION
clasifica(600, 1800, M=4096, delta=1024, resolucion=RESOLUCION)   # 'dentro'
intervalo_lag(600, 4096, 1024)                                    # (400, 1200)
```

Las fechas publicadas se redondean al microsegundo, asi que $d'$ tiene un error de hasta
`RESOLUCION` = 1 microsegundo; el clasificador ensancha el intervalo si se le pasa ese valor.
El redondeo puede igualar dos instantes muy proximos: el orden publicado es no decreciente.

## Uso

```
PATCH /tabla/{tabla}?mapa=acotado&M=4096&delta=1024
PATCH /tabla/{otra}?familia={tabla}
PATCH /tabla/{tabla}?mapa=actual
```

Por defecto $M=4096$ y $\delta$ es la parte entera de $M/4$: pendientes en $[1/2, 3/2]$ (cociente maxima/minima igual a 3),
y para $d'\le M/2$ el intervalo es $[2d'/3,\,2d']$. `M` y `delta` se dan en segundos enteros; los
desplazamientos de nodo son enteros en $[-\delta,\delta]$, derivados con HMAC-SHA256 de la semilla.
`delta=0` publica los instantes reales; con $M<4$ el valor por defecto de `delta` es 0.
Si se da `M` sin `delta`, `delta` vuelve a su valor por defecto para ese $M$.

`familia` copia la semilla y el mapa de otra tabla (orden PATCH de administrador), para que las
tablas enlazadas usen el mismo mapa. Es una copia: un cambio posterior en una de las dos se ve en
que el `id` del mapa deja de coincidir. La respuesta de `/decalar` y de `/api/info/` incluye `mapa`
con `version`, `id`, `M`, `delta`, `desplazamiento_max` y `pendiente`, sin la semilla.

## Alcance de las cotas

- El mapa acotado opera sobre la hora escrita en los datos (las fechas con zona horaria, en UTC).
  Las cotas se refieren a diferencias de esa hora. Si los datos estan en hora local, el tiempo
  fisico transcurrido difiere en el salto del cambio de hora.
- Las cotas suponen que las dos fechas comparadas son del mismo tipo: ambas con zona horaria o
  ambas sin ella. En una columna que los mezcle, las diferencias entre unas y otras no estan acotadas
  respecto al tiempo fisico.
- El mapa actual opera sobre segundos unix y publica en hora local del servidor; las diferencias
  entre las cadenas publicadas pueden incluir ademas el salto del cambio de hora.
- Con mapa acotado, una fecha ilegible se publica como `null` (con el mapa actual se sigue
  sustituyendo por 1975-01-01).

## Lo que no se garantiza

Son garantias de utilidad cientifica. No dan privacidad diferencial ni resistencia a la
reconstruccion:

- cada instante publicado dista como mucho $\delta$ del real (mas el redondeo al microsegundo);
- dentro de una celda el mapa es afin y conserva las proporciones entre esperas;
- los filtros `from` e `interval` actuan sobre las fechas reales, y `/sample` publica las mismas
  filas con la hora redondeada: combinando consultas se puede acotar el instante real;
- cambiar el mapa de una tabla ya publicada permite cruzar las dos versiones.

La politica de permisos y de rotacion de semillas esta en [ENLACES.md](ENLACES.md).

## Otras familias monotonas

Para la integral de cuadrados propuesta en el ticket hace falta una pendiente acotada tambien
inferiormente, por ejemplo $f'(t)=c+\left(\sum_j b_j\sin(\omega_j t+\phi_j)\right)^2$ con $c>0$,
que cumple $c\le f'\le c+\left(\sum_j|b_j|\right)^2$. No esta implementada.

## Pruebas

```
python3 -m unittest test_decalaje      # enumeracion exacta de casos pequeños, unos 40 s
python3 -m unittest test_api_decalar   # PATCH y /decalar con maquetas, sin base de datos
```
