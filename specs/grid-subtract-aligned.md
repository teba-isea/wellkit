# grid-subtract-aligned

## Estado y alcance

Contrato v1 implementado para resta celda a celda `a - b` de dos grillas rectangulares regulares alineadas. API Python independiente, sin dependencias nuevas; aceptación con casos completamente sintéticos. No se declara paridad con software de terceros.

No hay reproyección, remuestreo, conversión de unidades, recorte, unión de extensiones ni alineación automática.

## Entradas

Cada caso del [JSON](cases/grid-subtract-aligned.json) tiene `id`, `description`, `input: {a, b}` y `expected`. Ambas grillas tienen exactamente estos campos:

| Campo | Contrato |
| --- | --- |
| `shape` | `[ny, nx]`, dos enteros estrictamente positivos; los booleanos no son enteros válidos. |
| `x` | `nx` coordenadas de centros de columna, números finitos, estrictamente crecientes. |
| `y` | `ny` coordenadas de centros de fila, números finitos, estrictamente crecientes. La primera fila tiene el Y menor. |
| `crs` | Identificador explícito de CRS, cadena no vacía sin espacios exteriores; comparación literal. |
| `coordinate_unit` | Unidad de ambas coordenadas, cadena no vacía sin espacios exteriores. |
| `value_unit` | Unidad del valor, cadena no vacía sin espacios exteriores. |
| `values` | Vector de `nx * ny` números finitos o `null`, por filas: índice `row * nx + column`. |

Todas las cantidades numéricas se interpretan como IEEE 754 binary64. Los booleanos, cadenas numéricas y valores fuera de su rango finito se rechazan. El JSON estricto no admite tokens `NaN` o `Infinity`; un adaptador que los reciba en memoria debe rechazarlos igualmente. No hay sentinelas numéricos para ausencia: solo `null`. `0` y `-99999` son datos válidos.

Para cada eje con al menos dos centros, el primer paso `axis[1] - axis[0]` debe ser finito. Con tres o más centros se usa el paso de extremos `s = (axis[-1] - axis[0]) / (n - 1)` y se compara cada centro con `e = axis[0] + i * s`. El intervalo de extremos, el producto y la suma deben ser finitos. La tolerancia absoluta interna es:

```text
t = min(s / 4, max(1e-12 * s,
                  2 * max(ulp(axis[0]), ulp(axis[-1]), ulp(e))))
abs(axis[i] - e) <= t
```

`ulp` es la separación binary64 dada por `math.ulp`. El paso de extremos evita acumular el error del primer paso; el término de dos ULP admite redondeo de coordenadas con origen grande, y el límite de un cuarto de paso evita absorber desviaciones grandes respecto de la celda. Es una política numérica explícita, no una inferencia de precisión física. Una irregularidad dentro de este umbral es indistinguible bajo este contrato. Por ejemplo, `[500000, 500000.1, 500000.2]` es regular; desplazar solo su centro intermedio `1e-5` se rechaza. Un eje de un solo centro es válido y no necesita paso.

Esta tolerancia solo comprueba regularidad interna: **entre grillas las coordenadas binary64 deben ser exactamente iguales**, incluso con un desplazamiento de un solo ULP. No se deducen equivalencias entre identificadores de CRS o de unidades.

## Reglas y validación

1. Validar forma, campos y tipos de `a`, después de `b`: `INVALID_GRID` ante campo faltante, extra, longitud incorrecta, eje no creciente o irregular, unidad vacía o tipo inválido. Rechazar números de entrada no finitos con `NON_FINITE_INPUT`. La finitud se comprueba antes de usar un número en aritmética o comparación geométrica.
2. Comparar, en este orden, `shape`, `crs`, `coordinate_unit`, `value_unit`, `x`, `y`; rechazar la primera incompatibilidad con el código de la tabla siguiente. No aplicar tolerancia geométrica entre operandos.
3. Para cada posición, si cualquiera de los operandos es `null`, la salida es `null`. En otro caso, restar `a.values[i] - b.values[i]`. Si un resultado no es finito, rechazar la operación completa con `NON_FINITE_RESULT`. Nunca ocultar un resultado no finito mediante `null` ni devolver una salida parcial.

Se validan todas las entradas antes de propagar `null`: un dato no finito se rechaza aunque su pareja sea ausente. El cero de salida se compara como cero, sin distinguir el signo de IEEE 754. Los operandos no se modifican.

## Salidas y rechazos

El resultado satisfactorio de un caso es `expected: {grid: ...}`: conserva exactamente `shape`, `x`, `y`, `crs`, `coordinate_unit` y `value_unit` de `a`, con el vector de diferencias. El resultado de rechazo es `expected: {error: "CODE"}` y no tiene grilla.

| Código | Condición |
| --- | --- |
| `INVALID_GRID` | Estructura, tipos, ejes o metadatos inválidos. |
| `NON_FINITE_INPUT` | Valor o coordenada no finitos al interpretarse como binary64. |
| `SHAPE_MISMATCH` | Diferentes dimensiones. |
| `CRS_MISMATCH` | Diferentes cadenas de CRS. |
| `COORDINATE_UNIT_MISMATCH` | Diferentes unidades de coordenadas. |
| `VALUE_UNIT_MISMATCH` | Diferentes unidades de valor. |
| `X_MISMATCH` | Centros X distintos. |
| `Y_MISMATCH` | Centros Y distintos. |
| `NON_FINITE_RESULT` | Desbordamiento de resta o cálculo geométrico interno no finito con entradas finitas. |

Los casos originales de rechazo aíslan una sola condición. Dentro de cada grilla se revisan: campos; forma; longitudes X, Y y valores; metadatos CRS, unidad de coordenadas y unidad de valor; tipos y finitud de todos los números en X, Y y valores; geometría X y luego Y. Se termina de validar `a` antes de comenzar `b`. Las incompatibilidades entre grillas se revisan solo después de validar ambas.

## Casos sintéticos y aceptación

El archivo JSON usa `contract: "grid-subtract-aligned/v1"`, `operation: "subtract"` y una lista `cases`; no es un formato de intercambio de producción. Cada pareja es completa e independiente, sin archivos, semillas ni servicios externos. Los CRS y las unidades son etiquetas explícitas en estos datos sintéticos; no se usan transformaciones.

El caso rectangular tiene tres columnas y dos filas (`shape: [2, 3]`): `[7, null, -99999, 0, null, 0] - [2, 3, 0, -2, 1, null]` produce `[5, null, -99999, 2, null, null]`. Otros casos cubren diferencias pequeñas positivas y negativas, cancelación, cero, una celda, ausencia total, geometría incompatible aun por un desplazamiento pequeño y desbordamientos.

La prueba de aceptación carga el JSON con un lector estricto, ejecuta la entrada pública de resta para cada `input` y compara el código o la grilla completa. Se conservan los 37 casos originales y se agregan tres regresiones de precisión. Metadatos, ceros y `null` se comparan exactamente. Para valores esperados distintos de cero, exigir `abs(actual - expected) <= 1e-12 * abs(expected)` y finitud; no usar un piso absoluto que convierta diferencias pequeñas en cero. Los valores esperados son constantes del archivo, no resultados recalculados por la implementación bajo prueba.

## API pública y ejecución

```python
from petro_methods._kernels.grid.subtract_aligned import GridError, subtract_aligned

try:
    result = subtract_aligned(a, b)  # dict de grilla, listas nuevas
except GridError as exc:
    print(exc.code)  # código estable de rechazo; subclase de ValueError
```

`a` y `b` son diccionarios con listas para `shape`, `x`, `y` y `values`, y números Python `int` o `float` (sin booleanos). La API convierte coordenadas y valores a binary64 antes de operar. Nunca modifica ni comparte listas con las entradas; el rechazo no devuelve salida parcial. No ofrece adaptador de archivos ni carga JSON automática. Para cargar un caso, usar `json.loads(text, parse_constant=reject_constant)`, donde `reject_constant(token)` lanza `ValueError`: esto rechaza los tokens no estándar `NaN`, `Infinity` y `-Infinity`, mientras un número JSON válido `1e309` llega como infinito a la validación y produce `NON_FINITE_INPUT`. `null` llega como `None` y conserva su significado de ausencia.

Pruebas: `python -m unittest discover -s tests -v` con el paquete instalado. `tests/test_grid_subtract_aligned.py` ejecuta todos los casos por la API pública y prueba además precedencia, no mutación, tipos inválidos, no finitos en memoria, igualdad exacta X/Y por un ULP y regularidad de ambos ejes. La aceptación no verifica reproyección, remuestreo, equivalencias semánticas de metadatos ni datos reales.

## Fuentes y decisiones

Contrato y datos completamente sintéticos derivados de las reglas de esta tarea. Sin fuentes externas utilizadas ni código, datos o dependencia del proveedor. Las decisiones de vector por filas, centros explícitos, comparación geométrica exacta, ausencia con `null`, tolerancia interna acotada y rechazo total están definidas aquí para una implementación independiente.
