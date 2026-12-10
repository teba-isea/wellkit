# Líneas de corriente de una superposición radial plana

## Alcance y estado

Casilla candidata exacta: «Líneas de corriente de un barrido productor–inyector»:
**parcial**. Se implementa un modelo geométrico autónomo de fuentes y sumideros
puntuales en un plano isotrópico, acotado por un rectángulo y discos de parada.
No se afirma equivalencia con ningún motor externo ni se completa la casilla.
No hay frentes temporales, reparto de caudales, contornos de patrón, métricas de
campo, anisotropía, geodesia, pérdidas, factores volumétricos ni selección temporal
de tasas. No se calculan velocidad física o tiempo de tránsito. Ninguna otra
casilla queda completa. No hay datos reales, coeficientes ajustados ni dependencias.

## Derivación autónoma

Para un punto fuente de intensidad q, imponer un flujo radial formal constante
q a través de cada círculo da `2*pi*r*F_r = q`, luego `F_r = q/(2*pi*r)`.
Su dirección vectorial es `(q/(2*pi))*(p-p_i)/|p-p_i|²`. q positivo emite;
q negativo absorbe. Superponer linealmente estos campos define este modelo.
El factor común positivo `1/(2*pi)` no cambia las curvas integrales, por lo que
se evalúa:

```
F(p) = sum_i q_i * (p-p_i) / |p-p_i|²
T(p) = F(p) / |F(p)|
dp/ds = T(p)
```

s es longitud geométrica del camino, sin significado de tiempo. No se identifica
F con una velocidad de poros: faltan espesor, porosidad y un modelo físico de
movilidad. Las intensidades se reciben ya resueltas en una misma unidad, sin
reconstruir volúmenes, producción neta ni multiplicadores.

Otra derivación equivalente es el gradiente del potencial
`Phi(p) = sum_i q_i*log(|p-p_i|)`. Cada potencial es armónico fuera de su punto
singular. Este modelo no impone un borde impermeable: el rectángulo solamente
limita el trazado, y todos los pozos activos influyen incluso si están fuera de él.
No hay corte de vecinos por radio.

## API y unidades

Importar de `petro_methods._kernels.patterns.streamlines`:

```python
from petro_methods._kernels.patterns.streamlines import RadialWell, trace_streamlines

result = trace_streamlines(
    [RadialWell("I", 0, 0, 100), RadialWell("P", 10, 0, -100)],
    coordinate_space="projected", length_unit="m", rate_unit="m3/day",
    bounds=(-5, -5, 20, 5), seed_count=1, seed_radius=1,
    step=2, stop_radius=.5, max_steps=20, cancellation_tolerance=1e-12,
)
line, = result.lines
assert line.points == ((1, 0), (3, 0), (5, 0), (7, 0), (9, 0), (9.5, 0))
assert (line.termination, line.target_id) == ("producer_reached", "P")
```

`RadialWell(well_id, x, y, rate)` es inmutable. Identidad no vacía ni solo
espacios; se conserva literalmente. Números int/float finitos de Python, sin
bool, convertidos a float. Identidades únicas por llamada. Coordenadas
coincidentes de identidades distintas son válidas y contribuyen por separado.
Tasa cero es inactiva: no emite semillas, no contribuye ni captura líneas.

Todos los argumentos nombrados salvo `cancel` son obligatorios:

- `coordinate_space="projected"`: afirma que el llamador ya proyectó todas las
  coordenadas en el mismo sistema cartesiano apropiado. No hay campos lat/lon,
  transformación ni detección numérica de coordenadas geográficas mal etiquetadas.
- `length_unit`: exactamente `m`, `km` o `ft` (pie internacional), común a x/y,
  bounds, seed_radius, step y stop_radius. No admite grados.
- `rate_unit`: exactamente `m3/day` o `bbl/day`, común a todas las tasas.
  No convierte números al cambiar etiquetas. Un factor positivo común en todos
  los caudales no cambia las curvas; cambiar las proporciones sí las cambia.
- `bounds=(xmin,ymin,xmax,ymax)`: números finitos, ancho y alto positivos.
  Los bordes son inclusivos. Los pozos no tienen que estar dentro del rectángulo.
- `seed_count`: entero de 1 a 1024 por fuente activa.
- `seed_radius > stop_radius > 0`: longitudes finitas explícitas.
- `step > 0`: longitud finita de cada segmento Euler, salvo recorte por evento.
- `max_steps`: entero de 1 a 100000 por línea. El presupuesto planeado
  `numero_fuentes * seed_count * max_steps` no puede superar 1000000.
- `cancellation_tolerance`: número finito en [0,1). Declara cuándo la anulación
  relativa de contribuciones hace que la dirección sea demasiado débil.
- `cancel=None`: opcional, callable sin argumentos que devuelve bool exactamente.
  No hay hilos, señales ni recursos externos administrados por esta función.

Se copian los iterables de pozos y límites. Los pozos se ordenan por identidad
antes de sumar y sembrar; no se modifica ninguna entrada. Sin fuentes positivas
se devuelve resultado vacío, incluso si hay sumideros. No se exige balance
fuente/sumidero; líneas pueden salir del rectángulo.

## Semillas, integración y eventos

Para cada fuente se generan semillas `p_i + seed_radius*(cos(a),sin(a))`, con
`a=2*pi*k/seed_count`, `k=0,...,seed_count-1`. La primera sale sobre +x; las
restantes se distribuyen antihorariamente. No se siembra sobre el punto singular.
No hay selección aleatoria, ponderación de semillas por caudal ni inferencia de
reparto a partir del número de líneas.

En cada iteración, en este orden:

1. Consultar cancelación, incluso antes de comprobar la semilla.
2. Terminar si el punto está fuera de bounds.
3. Terminar si está dentro o sobre un disco stop_radius de un pozo activo.
   Si varios discos ya lo contienen, gana la menor identidad lexicográfica.
4. Terminar si ya se hicieron max_steps intentos de avance.
5. Evaluar la dirección radial. Antes de sumar se dividen todos los caudales
   por `max(abs(q_i))`, un factor común que preserva la dirección y evita
   desbordamiento por una escala absoluta de caudal grande. Cada contribución
   se evalúa como `(q_i/scale)/r * (dx/r,dy/r)`; se usa `math.fsum` por componente.
   Sea A la suma de magnitudes de esas contribuciones: si `|F|==0` o
   `|F| <= cancellation_tolerance*A`, terminar por estancamiento.
6. Proponer el segmento recto `p + step*T(p)` (Euler explícito de primer orden).
   Calcular analíticamente el primer cruce del segmento con todos los discos y
   el rectángulo; cortar en el primero, sin saltar por encima de un sumidero.
   En empate exacto gana un pozo sobre el borde; entre pozos gana su identidad.
   Un contacto tangencial con un disco también termina.
7. Si no hay evento y la suma flotante no cambia el punto, terminar por falta
   de progreso. En otro caso contar un paso y guardar el nuevo punto si difiere
   del anterior. Si hubo evento, terminar inmediatamente.

Los discos de fuentes también terminan líneas: son exclusiones de singularidad,
no productores. Un punto a distancia exactamente cero nunca se evalúa en F.
Los eventos se detectan sobre el segmento **numérico**, no sobre la curva exacta:
un paso grande puede capturar un disco que la solución continua esquivaría.
Se debe estudiar convergencia bajando el paso para un caso de uso concreto.

## Salida, cancelación y errores

`StreamlineResult(lines, cancelled, length_unit, rate_unit)` y sus líneas son
registros inmutables. `lines` es tupla ordenada por fuente y luego seed_index;
cada `Streamline` tiene `source_id`, `seed_index`, `points` (tupla de pares),
`termination`, `target_id` y `steps`. Los puntos empiezan en la semilla, no en el
pozo. `steps` cuenta avances intentados aceptados, incluido recorte de longitud
cero por evento; nunca supera max_steps. Una línea conserva como mínimo su
semilla, aunque esté fuera de bounds. La salida conserva las unidades declaradas.

| termination | Significado |
| --- | --- |
| producer_reached | Disco de un sumidero alcanzado; target_id del sumidero |
| source_encounter | Disco de una fuente alcanzado; target_id de la fuente |
| boundary | Segmento alcanza el borde rectangular; target_id=None |
| outside_bounds | Semilla fuera del rectángulo; cero pasos |
| stagnation | Campo nulo o anulado según tolerancia relativa |
| max_steps | Presupuesto de pasos de esa línea agotado |
| no_progress | Paso no cambia coordenadas por precisión float |
| cancelled | Callback solicita terminar la llamada |

Si `cancel()` devuelve True, se conservan las líneas completas anteriores y se
agrega la línea actual terminada con `cancelled`; no se generan más semillas ni
líneas. `result.cancelled=True`. No es una excepción ni se presenta el prefijo
como un trazado completo. Con cero fuentes no se consulta callback y cancelled
es False. Los argumentos se validan antes de consultar cancelación. Una excepción
propia del callback se propaga sin convertirla ni entregar un prefijo.

`StreamlineError(ValueError)` expone `.code`; errores de entrada o aritmética no
devuelven salida parcial. Omitir argumentos obligatorios produce TypeError.

| code | Condición |
| --- | --- |
| invalid_identity | Identidad no válida |
| invalid_number | Coordenada o tasa no válida |
| invalid_coordinate_space | Declaración diferente de projected |
| invalid_unit | Unidad no admitida |
| invalid_input | Pozos o bounds no iterables |
| invalid_well | Elemento diferente de RadialWell |
| duplicate_well | Identidad repetida |
| invalid_bounds | Rectángulo no finito, mal formado o degenerado |
| invalid_limit | Cantidad, pasos o presupuesto planeado fuera del límite |
| invalid_setting | Radio, paso o tolerancia no válidos |
| invalid_cancel | Callback no callable o resultado diferente de bool |
| nonfinite_result | Aritmética fuera del rango float o singularidad no resuelta |

## Verificación y límites numéricos

Fixture portable: `specs/cases/pattern-streamlines.json`. Par sintético de igual
intensidad +100/-100 en (0,0)/(10,0). En el eje `0<x<10`,
`Fx=100/x + 100/(10-x)>0` y `Fy=0`: la trayectoria es horizontal. Semilla x=1,
paso 2, radio de captura .5: puntos 1,3,5,7,9,9.5, cinco pasos. También se prueba
paso 50: debe detenerse en 9.5 sin saltar el sumidero.

Fuera del eje, en y>0, la función de corriente independiente
`psi=atan2(y,x)-atan2(y,x-10)` debe permanecer constante en la curva exacta:
su gradiente es perpendicular a F, por derivación directa. Para dos unidades de
longitud trazada desde la semilla superior, los pasos .02/.01/.005 producen
errores máximos de psi aproximadamente .0021835/.0010952/.0005485 radianes.
Las pruebas exigen reducción de error cercana a la mitad por refinamiento y
error final menor que .0006. Esto valida el orden de Euler en este caso, sin
prometer una tolerancia global para configuraciones arbitrarias.

Otras pruebas de API: cuatro semillas y fuente radial aislada, simetría del par,
traslación y rotación, conversión manual coherente m/km/ft, escala común de tasas,
anulación exacta y relativa, ausencia de fuentes, tasas cero, discos singulares,
bordes, presupuesto, falta de progreso, cancelación con prefijo y entrada inválida.
El caso horizontal se compara exactamente; transformaciones usan tolerancias
absolutas declaradas por prueba (1e-14 a 1e-11 según escala).

Aritmética float de doble precisión, sin predicados exactos ni control adaptativo
del error. Tasas con razones extremas pueden perder contribuciones por underflow;
traslaciones grandes pueden perder resolución. Desbordamientos de distancias,
productos o intersecciones se rechazan aun si existiría solución con más precisión.
Semillas trigonométricas fuera de +x tienen redondeo normal de sin/cos.
No se demuestra precisión para cualquier conjunto de pozos, separatriz o punto
casi singular. Unidades y coordenadas mal etiquetadas no son detectables.

Ejecutar la suite con `python -m unittest discover -s tests` tras instalar el
paquete. Los fixtures son archivos del repositorio, no recursos de ejecución.
La validación de distribución instala el wheel sin dependencias en un venv
limpio y ejecuta la suite copiada fuera del checkout con Python `-I`.
