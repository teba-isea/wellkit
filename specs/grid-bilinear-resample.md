# grid-bilinear-resample

## Alcance y procedencia

Contrato independiente `grid-bilinear-resample/v1`: remuestreo bilineal de los valores de una grilla fuente en los centros explícitos de una grilla destino. Implementación y datos completamente sintéticos derivados de las reglas de esta tarea; sin código, datos, herramientas legacy ni dependencias del proveedor. No se declara paridad con terceros. No incluye reproyección, conversión de unidades, IDW ni resta con remuestreo.

Cubre exclusivamente `TODO.md:33`, cuya línea exacta en la base `8fbb5d2` es:

```text
- [ ] Remuestreo bilineal a los centros de una grilla destino.
```

TODO se conserva sin cambios. Las demás capacidades y cualquier equivalencia con software externo quedan abiertas.

## API y entradas

```python
from petro_methods._kernels.grid.subtract_aligned import GridError
from petro_methods._kernels.grid.resample import resample_bilinear

result = resample_bilinear(source, destination)
```

Ambos argumentos son grillas completas con el formato y las validaciones exactas de [grid-subtract-aligned/v1](grid-subtract-aligned.md): `shape: [ny, nx]`, listas `x`, `y` de centros crecientes y regulares, etiquetas explícitas `crs`, `coordinate_unit`, `value_unit`, y lista `values` por filas. Solo `None` / JSON `null` representa ausencia. Los números se interpretan como binary64; booleanos y cadenas numéricas no son números válidos. Se reutiliza el validador existente sin modificarlo, incluida su tolerancia interna de regularidad y sus rechazos geométricos por desbordamiento.

`destination.values` es obligatorio y se valida por completo, aunque sus valores no participan en la interpolación y se reemplazan en la salida. Puede contener solo `null`. Las etiquetas CRS, unidad de coordenadas y unidad de valores deben coincidir literalmente entre ambas grillas. Exigir la unidad de valores evita etiquetar resultados de la fuente con una unidad destino incompatible. No se exige coincidencia de forma, extensión, centros o resolución.

## Intervalos, pesos y ausencia

Para cada centro destino `(x, y)`:

1. Si alguna coordenada está fuera del intervalo cerrado `[primer centro, último centro]` de la fuente, producir `null`. El dominio es el rango de centros, sin extenderlo hasta bordes de celdas.
2. Si una coordenada coincide exactamente con un centro fuente binary64, usar únicamente ese índice con peso 1 en ese eje. No consultar los vecinos de peso cero.
3. En otro caso, buscar los dos centros reales consecutivos `l < q < r`. Sus pesos son `(r-q)/(r-l)` y `(q-l)/(r-l)`. No reconstruir coordenadas desde origen y paso nominal, no extrapolar ni aplicar tolerancia para trasladar un centro destino.
4. Tomar el producto cartesiano de los índices con soporte de ambos ejes. Si cualquiera de sus valores fuente es `null`, producir `null`. No renormalizar alrededor de huecos. El soporte se decide por las desigualdades geométricas estrictas, antes de calcular pesos: un peso matemáticamente positivo que subdesborda a cero sigue propagando ausencia.
5. Si todos los vecinos requeridos tienen valor, interpolar primero en X para cada fila y luego en Y. La interpolación de cada eje usa `math.fsum(value * weight)`; no usa diferencias de valores que podrían desbordarse al restar extremos de signo opuesto. Cada resultado intermedio debe ser finito. Se calculan ambos pesos desde sus distancias respectivas, sin obtener uno como `1 - otro`.

Un eje de un solo centro tiene soporte exclusivamente en su coordenada exacta; cualquier otra coordenada produce `null`. Con un eje singleton y el otro de varios centros la interpolación es lineal sobre este último. Una fuente 1x1 solo devuelve su celda en su centro exacto. Un centro exacto en ambos ejes usa únicamente esa celda, aunque todas las circundantes sean ausentes.

La aritmética es binary64 y los valores muy pequeños pueden subdesbordarse a cero; esto no cambia el soporte ni el significado de ausencia. No se promete exactitud aritmética real ni conservación integral de volúmenes. El signo de cero no es parte del contrato.

## Validación, salida y errores

Orden obligatorio:

1. Validar completamente `source`, después `destination`, usando exactamente el orden, reglas y códigos de #5. La finitud se valida incluso fuera del dominio o junto a valores ausentes.
2. Comparar `crs`, `coordinate_unit`, `value_unit` en ese orden: `CRS_MISMATCH`, `COORDINATE_UNIT_MISMATCH`, `VALUE_UNIT_MISMATCH`.
3. Interpolar en orden por filas. Un desbordamiento o resultado intermedio no finito rechaza toda la operación con `NON_FINITE_RESULT`, sin salida parcial.

Otros códigos heredados: `INVALID_GRID` para estructura, tipos, metadatos y ejes inválidos; `NON_FINITE_INPUT` para entradas numéricas no finitas o fuera del rango binary64; `NON_FINITE_RESULT` para aritmética geométrica interna no finita con entradas finitas. `GridError` es la misma clase pública de #5, subclase de `ValueError`, con atributo estable `code`.

La salida conserva exactamente la forma, centros, CRS y ambas etiquetas de unidades del destino después de la conversión numérica binary64 ya especificada por #5. Los valores provienen exclusivamente de la fuente. No se modifican entradas ni se comparten listas de salida con ellas. La API previa `subtract_aligned` y todas sus validaciones se conservan.

## Casos y aceptación

[Fixture JSON](cases/grid-bilinear-resample.json): `contract`, `operation`, lista `cases`, cada uno con `id`, `input: {source, destination}` y `expected: {grid: ...}` o `{error: ...}`. Contiene 17 casos sintéticos con constantes esperadas independientes: plano `z=2x+3y+5`, medio paso, resoluciones más fina y más gruesa, límites y exterior X/Y, vecinos de peso cero y positivo, filas/columnas singleton, 1x1, valores grandes opuestos, incompatibilidades y desbordamiento geométrico. Un número JSON legal `1e309` comprueba rechazo finito; el lector estricto rechaza tokens no estándar `NaN` e `Infinity`.

`tests/test_grid_bilinear_resample.py` ejecuta la API pública, compara todos los metadatos y longitudes, comprueba propiedad de listas y ausencia de mutación, y añade regresiones de un ULP, pesos subdesbordados, intervalos reales dentro de la tolerancia heredada y validaciones compartidas. Metadatos, `null` y ceros se comparan exactamente. Valores no cero: finitud y error relativo <= `1e-12`, sin piso absoluto. La prueba de intervalos usa `Fraction` como referencia independiente sobre las coordenadas binary64 reales.

Ejecutar `python -m unittest discover -s tests -v` con paquete instalado. Para verificar distribución, construir wheel sin dependencias nuevas, instalar en un entorno virtual limpio y ejecutar con `python -I` desde fuera del checkout, copiando pruebas y fixtures a ese directorio. Comprobar que `petro_methods.__file__` procede del `site-packages` del entorno limpio. Esta aceptación verifica el contrato sintético y el paquete instalado; no comprueba datos reales, software del proveedor ni capacidades fuera del alcance.
