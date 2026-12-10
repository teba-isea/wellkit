# Comparación y selección explícita de series

## Alcance y casillas

Contrato autónomo de biblioteca estándar Python >=3.11, con fixture sintético
independiente y sin código/datos de proveedor. Base:
`90c0ab2e2f3657cae2ba552038c174ab8b4a7da0`. Completa estas cuatro casillas de
TODO.md sin editarlo:

- L71: `Correlación de series con observaciones emparejadas.`
- L72: `Suma y promedio entre series con columnas explícitas.`
- L73: `Selección de observaciones por posición o fecha sobre una serie ya resuelta.`
- L74: `Cambio absoluto y porcentual entre observaciones.`

No quedan partes pendientes de estas casillas dentro de este contrato. No
implementa otras operaciones de series ni modifica reducciones o calendario.
No introduce dependencias, infraestructura, inferencia de unidades o sesiones.

## Dominio numérico común

Los valores son int/float Python exactos (sin bool ni subclases) o None. Cero es
medido y los negativos son válidos. Rechaza NaN, infinitos, cadenas y enteros
fuera del rango finito float. Null se expresa exclusivamente como None (`null`
en JSON). No reemplaza null por cero ni genera filas. La selección conserva
los valores originales; la aritmética devuelve float. El cliente debe resolver
magnitud, unidades, identidades y fechas antes de invocar estas funciones.

Todas las funciones materializan las salidas, consumen iterables finitos una vez
y no mutan la entrada. No hay resultados parciales ante error. Salvo columnas no
seleccionadas, se validan todos los valores, incluso filas sin pareja, muestras
insuficientes y observaciones no seleccionadas. No hay estado compartido.

## Correlación por clave explícita

```python
from petro_methods._kernels.series.comparison import pearson
r = pearson([("a", 0), ("b", 2), ("c", 4)],
            [("c", 10), ("a", 2), ("b", 6)], min_pairs=3)
assert (r.count, r.coefficient, r.status) == (3, 1.0, "ok")
```

`pearson(left, right, *, min_pairs)` recibe dos iterables de pares `(key, value)`.
Cada clave es str no vacía/no solo espacios, int o datetime.date exactos; no
acepta bool, datetime, subclases u objetos arbitrarios. Claves str se conservan
sin trim, sensibles a mayúsculas. Tipos distintos no se convierten: 1 y "1" son
claves distintas. La clave puede incluir una identidad y fecha en una cadena
resuelta por el cliente. No construye claves compuestas implícitas.

Rechaza cualquier clave duplicada dentro de una entrada, incluso con null. Las
dos entradas se cruzan por igualdad de clave, nunca por posición, proximidad,
fecha implícita o orden. Solo se incluyen claves presentes en ambas entradas
con ambos valores no-null. Cada par completo pesa igual. Las claves de salida
siguen el orden de la entrada izquierda; reordenar la derecha no cambia nada.

`min_pairs` debe ser entero >=2 excluyendo bool. Devuelve `PearsonResult(keys,
coefficient, status)`, dataclass inmutable, con propiedad `count=len(keys)`.
`keys` contiene únicamente claves de pares completos realmente usados, también
en resultados no identificables. Estados:

| status | coefficient | Condición |
| --- | --- | --- |
| insufficient_pairs | None | count < min_pairs, incluidos cero o un par |
| constant_left | None | Varianza izquierda cero, derecha positiva |
| constant_right | None | Varianza derecha cero, izquierda positiva |
| constant_both | None | Ambas varianzas cero |
| ok | float en [-1,1] | Muestra suficiente y dos varianzas positivas |

La insuficiencia se evalúa antes de varianza cero. Para n pares completos,
μx=Σx/n, μy=Σy/n; Sxx=Σ(x−μx)², Syy=Σ(y−μy)²,
Sxy=Σ(x−μx)(y−μy). Pearson r=Sxy/√(Sxx*Syy). No hay inferencia causal, valor p,
intervalo de confianza, interpolación, ponderación o corrección por n. Los
factores población/muestra se cancelan en r. Dos pares distintos pueden dar ±1.
Salida adimensional; cada serie debe tener internamente unidades comparables.

## Suma y promedio entre columnas resueltas

```python
from petro_methods._kernels.series.comparison import combine_columns
rows = [{"oil": 0, "water": 6}, {"oil": None, "water": 4}]
assert combine_columns(rows, columns=["oil", "water"], operation="mean",
                       null_policy="omit", min_points=1) == (3, 4)
```

`combine_columns(rows, *, columns, operation, null_policy, min_points)` recibe
filas Mapping. Cada fila ya representa una observación resuelta con columnas
alineadas por el cliente; no alinea filas entre series. `columns` es iterable
ordenado, no vacío de nombres str únicos, no vacíos ni solo espacios. No acepta
una cadena como contenedor de nombres. Conserva orden de filas; evalúa columnas
en el orden explícito. Operaciones son `sum` y `mean`; la suma exacta hace que el
resultado sea independiente de la permutación de columnas, aunque su selección
se mantiene explícita. Columnas extra se ignoran sin validar sus valores.

Cada columna solicitada debe existir en toda fila; ausencia es un error, distinta
de None explícito. `null_policy="omit"` excluye null; `"propagate"` produce None
si hay cualquier null seleccionado. `min_points` es entero positivo, sin bool,
y cuenta solo columnas seleccionadas no-null. Si no alcanza el mínimo, devuelve
None. Todas null producen None incluso para suma. El promedio divide por número
de columnas no-null; no usa denominador fijo ni ponderaciones. Devuelve tupla de
float/None con una salida por fila, o () si no hay filas. Las columnas deben
representar la misma magnitud/unidad; resultado conserva esa unidad.

## Selección de una serie ya resuelta

```python
from datetime import date
from petro_methods._kernels.series.selection import select_positions, select_dates
at = date(2024, 1, 1)
rows = [(at, 0), (at, None)]
assert select_positions(rows, positions=[1, 0, 7], missing="null") == (
    (at, None), (at, 0), None)
assert select_dates(rows, dates=[at], duplicates="all", missing="raise") == (
    ((at, 0), (at, None)),)
```

Ambas funciones reciben pares `(datetime.date, value)`, con fechas exactas,
ordenadas no decrecientemente. Rechazan datetime, cadenas, None y secuencias
fuera de orden. Una fecha repetida conserva cada observación y el orden original;
no se resuelve la duplicidad automáticamente. No procesa zonas horarias, horas,
meses implícitos, intervalos ni fechas aproximadas. Los selectores se ejecutan en
el orden solicitado, admitiendo repeticiones, sin reordenar la entrada.

`select_positions(observations, *, positions, missing)` usa índices base cero,
enteros no negativos sin bool. No admite índices negativos, rangos o slices.
Devuelve tupla con observaciones `(date, value)` seleccionadas. Un índice >= n
produce error con `missing="raise"`, o None con `missing="null"`. El None de
ausencia se distingue de una observación existente `(date, None)`; no inventa
una fecha. El orden posicional incluye observaciones null y fechas duplicadas.

`select_dates(observations, *, dates, duplicates, missing)` hace igualdad exacta
con cada date solicitado. Devuelve **una tupla de coincidencias por consulta**,
incluso cuando hay una sola coincidencia. Con `duplicates="all"` conserva todas;
`"first"`/`"last"` selecciona la primera/última, incluyendo valor null; `"raise"`
rechaza múltiples coincidencias **en fechas consultadas**, sin rechazar duplicados
que no se consultan. Si no hay coincidencias, `missing="raise"` falla y
`"empty"` produce (). Una fecha ausente queda distinta de una presente con null.
Entrada y consultas vacías son válidas; una consulta sobre entrada vacía sigue
la política de ausencia. No rellena huecos.

## Cambio entre dos observaciones explícitas

`observation_change(*, base, current)` recibe valores de dos observaciones elegidas
explícitamente por el cliente. Puede encadenarse con la selección anterior; no
supone adyacencia o dirección temporal. Devuelve dataclass inmutable
`Change(absolute, percentage, status)`:

- Si cualquiera es None: ambos resultados None, status `missing`.
- Si base=0 (incluido −0.0): absolute=current−base, percentage=None, `zero_base`.
  También 0→0 tiene porcentaje indefinido; no inventa 0% o infinito.
- En otro caso: absolute=current−base, percentage=100*(current−base)/base, `ok`.

«Absoluto» significa diferencia en unidades originales, **con signo**, no valor
absoluto matemático. Porcentaje usa denominador **firmado**, no |base|. Ejemplos:
−10→−5 da +5 y −50%; −10→−15 da −5 y +50%; −10→10 da +20 y −200%;
10→0 da −10 y −100%. Con bases negativas el signo porcentual no expresa por sí
solo mejora o deterioro. El cambio absoluto conserva unidad y el porcentaje es
adimensional expresado como porcentaje de cambio, sin anualización ni tasa temporal.
Las dos observaciones deben ser comparables en magnitud/unidad.

## Aritmética, errores y límites

Se usa Fraction para preservar int exactos y floats binarios recibidos, sin
convertir primero int a float, evitando pérdida por cancelación y centros grandes.
Pearson calcula el cuadrado de r exactamente y toma raíz con Decimal a 80 dígitos
antes de convertir a float, asignando el signo de Sxy. No necesita que covarianza
o varianzas intermedias sean representables en float. No se garantiza redondeo
correcto en todos los casos límite de raíz; se admite redondeo/subdesbordamiento
normal de salidas float. Si una diferencia, suma o porcentaje excede float finito,
la llamada entera falla con `result_out_of_range`; no devuelve resultados parciales
ni satura a infinito. Ejemplos: suma de dos 1e308 o cambio −1e308→1e308.
Pearson sí admite escalas ±1e308 y ±1e−300 sin desbordar intermediarios.
El coste de aritmética racional puede ser alto; no se ofrece API streaming.

SeriesError con texto estable para dominio numérico y opciones:
`invalid_value`, `result_out_of_range`, `invalid_key`, `duplicate_key`,
`invalid_min_pairs`, `invalid_columns`, `invalid_operation`, `invalid_null_policy`,
`invalid_min_points`, `mapping_required`, `missing_column`, `date_required`,
`unordered_observations`, `invalid_missing_policy`, `invalid_duplicates_policy`,
`invalid_position`, `position_absent`, `date_absent`, `duplicate_date`.
Opciones se validan antes de consumir filas (columns se materializa primero).
Selección valida toda la serie antes de consultas; Pearson valida izquierda y
derecha antes de decidir cobertura. Iterables rotos, no iterables y filas mal
formadas conservan su error Python original. Los constructores dataclass son
contenedores, sin validación adicional de instancias construidas manualmente.

## Oráculos y validación

[cases/series-comparison.json](cases/series-comparison.json) contiene expectativas
sintéticas constantes, sin generar resultados mediante la implementación. Incluye
claves desordenadas, cero, null, ausencias, duplicados, negativos y denominador cero.
`tests/test_series_comparison.py` usa API pública, Pearson contra la identidad
independiente de momentos brutos `(nΣxy−ΣxΣy)/sqrt((nΣx²−(Σx)²)(nΣy²−(Σy)²))`
en casos pequeños, permutaciones de la entrada derecha y cambios contra Decimal.
Prueba magnitudes extremas, incrementos enteros pequeños sobre centros grandes,
rechazos por desbordamiento e integración selección→cambio.

La evidencia del PR distingue suite desde fuente (`PYTHONPATH=src`) de suite
completa instalada: wheel sin dependencias, venv nuevo sin site-packages del
sistema, copia externa de tests y fixtures, y `python -I` desde fuera del checkout.
También verifica que ambos módulos importan desde el venv y no desde la fuente.
El PR registra SHA exacto, versión Python y hash del wheel. No se ha cotejado con
software proveedor, otras versiones de Python o sistemas operativos.
