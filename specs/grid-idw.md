# grid-idw

## Alcance y procedencia

Contrato `grid-idw/v1`: interpolación por distancia inversa de muestras puntuales finitas en los centros de una grilla destino. Se define explícitamente el algoritmo matemático público de media ponderada por inversa de potencia de distancia, con datos sintéticos y sin dependencias nuevas. No incluye reproyección, resolución de CRS, distancias geodésicas, ajuste de superficies ni inferencia física del soporte.

Base: `1f1ff34f0507157eccc594bf9d37cd812e4d4897`. Cubre exclusivamente `TODO.md:34`, cuya línea exacta es:

```text
- [ ] Interpolación por distancia inversa (IDW), con reglas de vecindad y radio explícitas.
```

La casilla y todos los módulos previos se conservan sin cambios. Las demás capacidades permanecen abiertas.

## API, coordenadas y metadatos

```python
from petro_methods.spatial import IDW, GridGeometry, Sample, SampleSet, interpolate

source = SampleSet(
    samples=(Sample(x=0, y=0, value=0), Sample(x=2, y=0, value=2), Sample(x=0, y=2, value=2)),
    crs="LOCAL", coordinate_unit="m", value_unit="u",
)
destination = GridGeometry(x=(0.5,), y=(0.5,), crs="LOCAL", coordinate_unit="m")
result = interpolate(source, destination, IDW(power=2.0, radius=None, min_neighbors=1, max_neighbors=None))
```

La API pública devuelve un `Grid` con el `value_unit` de `SampleSet`.
El núcleo valida el formato de los fixtures que se describe a continuación.

`source` tiene exactamente `crs`, `coordinate_unit`, `value_unit` y `samples`. Las etiquetas son cadenas no vacías, sin espacios exteriores. `samples` es una lista, posiblemente vacía, de diccionarios con exactamente `x`, `y`, `value`: números Python `int` o `float` finitos, sin booleanos. No se aceptan muestras con valor ausente: deben omitirse explícitamente antes de llamar a la API. `null`, cadenas numéricas, campos extra y tipos incorrectos son errores. La API no descarta muestras inválidas.

`destination` es una grilla completa con las mismas reglas y validación de [grid-subtract-aligned/v1](grid-subtract-aligned.md), reutilizadas sin modificar aquel módulo. Incluye `shape: [ny,nx]`, ejes regulares de centros crecientes `x`, `y`, las tres etiquetas y `values` por filas. `destination.values` se valida y luego se reemplaza; puede ser una lista de `null`.

Todas las coordenadas deben estar **ya resueltas en el mismo marco cartesiano**, con X e Y en unidades homogéneas. Las etiquetas CRS y unidades se comparan literalmente; no se interpretan para validar la proyección. El llamador debe garantizar esa precondición. La API no convierte longitud/latitud en distancia métrica, ni considera grados como metros. El radio usa la misma unidad de coordenadas.

La salida conserva exactamente los metadatos y geometría destino después de la interpretación binary64 definida por el contrato de grilla. También se exige coincidencia de `value_unit` para no etiquetar resultados con otra unidad. Los valores destino no influyen en la interpolación. No se modifican entradas ni se comparten listas de salida con ellas.

## Opciones y soporte

| Opción | Regla |
| --- | --- |
| `power` | Número finito estrictamente positivo, obligatorio en `IDW`. El núcleo lo recibe como `exponent`. |
| `radius` | `None` (sin límite) o número finito >= 0; **límite inclusivo** `distance <= radius`. Cero solo admite coincidencia exacta. |
| `min_neighbors` | Entero estricto >= 1; por defecto 1. |
| `max_neighbors` | `None` (sin límite) o entero estricto >= `min_neighbors`. |

Las distancias son euclídeas: `hypot(sample.x - x, sample.y - y)`, con diferencias y resultado binary64 finitos. Se calculan todas las distancias para cada centro antes de aplicar radio, coincidencia exacta o mínimo. Una distancia desbordada produce error aunque esa muestra quedara fuera del radio o hubiera una muestra exacta.

Las coordenadas duplicadas en las muestras se rechazan globalmente con `DUPLICATE_SAMPLE`, incluso si los valores coinciden o las muestras están fuera del radio. La detección ocurre después de convertir todos los números a binary64; `0` y `-0.0` coinciden. No se deduplican ni promedian implícitamente.

Para cada centro:

1. Filtrar distancias por radio inclusivo y ordenar por `(distancia, x, y)` creciente, sobre valores binary64 reales. Así, ante empates se prefiere menor X y luego menor Y, independientemente del orden de entrada. No se aplica tolerancia al radio, a empates ni a coincidencias.
2. Si existe una muestra de distancia cero, devolver exactamente su valor. La coincidencia exacta **prevalece sobre el mínimo de vecinos**, incluso si el mínimo es mayor que el número total de muestras. La validación completa anterior sigue siendo obligatoria.
3. Tomar hasta `max_neighbors` muestras de la lista ordenada, sin ampliar el cupo para incluir empates. Si quedan menos de `min_neighbors`, devolver `null`.
4. En otro caso, aplicar la media IDW normalizada descrita abajo.

Solo falta de soporte devuelve `null`. Una lista vacía produce `null` en todos los centros. No se fabrica una muestra ni se sustituye un error por ausencia. El soporte se define exclusivamente por radio y conteo, no por envolvente convexa: con radio ilimitado, todas las muestras finitas son candidatas incluso fuera de su envolvente. Para limitar el alcance debe suministrarse un radio; no se afirma validez física fuera de los datos.

## Fórmula y estabilidad numérica

Para distancias positivas seleccionadas `d_i`, exponente `p > 0` y valores `v_i`, la definición real es:

```text
f = sum(v_i * d_i**(-p)) / sum(d_i**(-p))
```

No se calculan esas potencias directas, ni se elevan diferencias al cuadrado. Se usa `hypot` para distancia y se normalizan pesos respecto de `d_min`:

```text
w_i = exp(p * log(d_min / d_i))
```

Cada peso está entre 0 y 1 y al menos uno es exactamente 1. Si el cociente binary64 `d_min / d_i` subdesborda a cero, se calcula su logaritmo como `log(d_min) - log(d_i)`; esto conserva pesos significativos para exponentes pequeños. Un producto logarítmico que desborda hacia negativo representa un peso despreciable y se convierte en cero por `exp(-inf)`; no es un error geométrico ni ausencia. Un peso que subdesborda sigue contando como vecino del soporte geométrico.

Para evitar desbordamiento de sumas de valores grandes se usa `scale = max(abs(v_i))`, suma compensada `math.fsum`, y:

```text
f = (fsum((v_i / scale) * w_i) / fsum(w_i)) * scale
```

Si todos los valores son cero, devolver cero. La suma de pesos es positiva. El resultado debe ser finito o se rechaza la operación completa. Es una política binary64, no una promesa de aritmética real exacta: términos muy pequeños pueden redondearse o subdesbordarse; la cancelación extrema puede perder precisión relativa. No cambia el soporte ni introduce `null`. El signo de cero no forma parte del contrato. IDW no reproduce en general un plano affine; la aceptación usa un plano en una configuración simétrica calculable a mano, donde sí se conoce su valor central.

## Orden de validación y errores

1. Validar estructura y etiquetas de `source`; después estructura, tipos y finitud de cada muestra en orden de entrada (`x`, `y`, `value`). Luego detectar duplicados.
2. Validar completamente `destination` con el validador existente, con su orden, tolerancias de regularidad interna y códigos intactos.
3. Validar tipos y finitud de `exponent`, luego `radius` si existe; después positividad y restricciones de conteos. Los booleanos no son números ni enteros válidos.
4. Comparar etiquetas en orden `crs`, `coordinate_unit`, `value_unit`.
5. Evaluar centros por filas, con el Y menor primero. Un error rechaza toda la operación, sin salida parcial.

| Código | Condición |
| --- | --- |
| `INVALID_SAMPLES` | Estructura, etiquetas o tipos inválidos en fuente/muestras. |
| `DUPLICATE_SAMPLE` | Dos muestras coinciden en coordenadas binary64. |
| `INVALID_GRID` | Destino inválido según el contrato de grillas. |
| `INVALID_OPTIONS` | Tipo, rango o relación entre opciones inválidos. |
| `NON_FINITE_INPUT` | Número de entrada no finito o fuera del rango binary64. |
| `CRS_MISMATCH` | Etiquetas CRS distintas. |
| `COORDINATE_UNIT_MISMATCH` | Etiquetas de unidad de coordenadas distintas. |
| `VALUE_UNIT_MISMATCH` | Etiquetas de unidad de valores distintas. |
| `NON_FINITE_RESULT` | Geometría interna, distancia o resultado no finitos con entradas finitas. |

Todos los rechazos usan la clase existente `GridError(ValueError)` y su atributo estable `code`. No se normalizan etiquetas ni se ocultan datos inválidos por filtros de vecinos.

## Aceptación sintética

[Fixture](cases/grid-idw.json): `contract`, `operation`, lista `cases` con `id`, `input: {source, destination, options}` y `expected: {grid: ...}` o `{error: ...}`. Los 20 casos tienen expectativas independientes: plano simétrico, dos puntos con potencias 1 y 2 (40/3 y 12), constante rectangular, radio inclusivo, exclusión, mínimo/cupo, vacío, exacta, empates X/Y, duplicados, no finitos, distancia desbordada, valores grandes y cancelación.

El lector JSON estricto rechaza `NaN`/`Infinity`; el número JSON legal `1e309` comprueba `NON_FINITE_INPUT`. La prueba ejecuta la entrada pública y compara metadatos, listas, `null` y ceros exactamente; los otros valores deben ser finitos con error relativo <= `1e-12`, sin piso absoluto. Regresiones adicionales verifican todas las permutaciones de empates, radio por un ULP, muestra exacta, metadatos, no mutación, tipos, orden de errores, magnitudes 1e-200/1e200 y exponentes extremos. Un cálculo independiente con `Decimal` a 80 dígitos comprueba el peso relativo entre distancias `5e-324` y `1e308` para exponente 0.001, cuyo cociente directo subdesborda.

Verificación de distribución: construir wheel sin dependencias nuevas, instalar en un venv limpio y ejecutar `python -I -m unittest discover -s tests -v` desde fuera del checkout con copias de tests y fixtures. Comprobar que la importación procede del `site-packages` de ese venv. El SHA exacto y los resultados se registran en el PR. Esto verifica el contrato sintético y la API distribuida; quedan sin verificar datos reales, validez de proyecciones suministradas y precisión física del soporte.
