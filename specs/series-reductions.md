# Reducciones explícitas de una serie

## Alcance y trazabilidad

Especificación autónoma, biblioteca estándar Python >=3.11, sin datos ni código
de proveedores y sin dependencias nuevas. Completa las siguientes casillas de
TODO.md en la base `a5a886e8363ad74e67a4edd9e935a30c05f994af`, sin modificar TODO,
índice, README, configuración de construcción ni CI:

- Línea 67: `Suma y promedio móviles sobre ventanas explícitas.`
- Línea 68: `Reducciones por período: suma, promedio, extremos y primer/último valor.`
- Línea 69: `Reducciones acumuladas y reinicio explícito de acumuladores.`
- Línea 70: `Medidas de dispersión sobre series: varianza, desviación estándar y desviación absoluta.`

Las cuatro están completas dentro del contrato descrito; ninguna queda parcial.
No implementa otras casillas de series, ni paridad con software de terceros.

## Entrada y API pública

```python
from petro_methods._kernels.series.reductions import (
    reduce_values, moving_reduce, reduce_periods, cumulative_reduce,
)

options = dict(operation="sum", min_points=1, null_policy="omit")
assert moving_reduce([0, None, 4, -2], windows=[(0, 2), (1, 4)], **options) == (0, 2)
assert cumulative_reduce([0, None, 4, -2], reset_before=[3], **options) == (0, 0, 4, -2)
assert reduce_values([0, 2, 4], operation="variance", min_points=2,
                     null_policy="omit", normalization="sample", center="mean") == 4
```

Cada llamada representa **una sola serie**, una magnitud y una unidad comparable,
resueltas por el cliente. No recibe identidades ni combina columnas, pozos o series.
No comprueba dimensiones. Suma, media, extremos, primer/último valor y desviaciones
conservan la unidad; varianza usa su cuadrado. No pondera por duración o exposición.
Los iterables finitos se consumen una vez sin mutarlos; salidas materializadas.

Valores: int/float Python exactos (no bool ni subclases), finitos y dentro del
rango float de entrada, o `None`. Admite negativos y cero medido; rechaza NaN,
infinitos, cadenas y enteros fuera de rango. Los enteros se conservan exactamente
para el cálculo; no se redondean primero a float. Null solo se representa por None
(`null` en JSON). No hay coerción, interpolación ni relleno.

Todas las funciones requieren `operation`, `min_points` y `null_policy` explícitos:

- `min_points`: entero positivo, excluido bool; cuenta solo valores no null.
- `null_policy="omit"`: omite None dentro del conjunto seleccionado.
- `null_policy="propagate"`: cualquier None en el conjunto produce None.

Si no alcanza el mínimo, devuelve None. Incluso la suma vacía/all-null devuelve
None, nunca cero artificial. Valida valores de toda la entrada, incluso fuera de
ventanas solicitadas o en conjuntos insuficientes. Una entrada inválida falla sin
resultados parciales. No incluye diagnóstico de cobertura porcentual.

## Operaciones y fórmulas

`reduce_values(values, *, operation, min_points, null_policy,
normalization=None, center=None)` devuelve float o None. Las operaciones básicas
son `sum`, `mean`, `min`, `max`, `first`, `last`. Primer/último seleccionan el
primer/último **valor no null** bajo omit; propagate sigue la regla anterior.
No ordena valores para decidir primer/último. Todas las ocurrencias pesan igual.

Las operaciones de dispersión también están disponibles en períodos y acumulados:

| operation | normalization obligatorio | center obligatorio | Fórmula |
| --- | --- | --- | --- |
| variance | population o sample | mean | Σ(x−μ)² / n o Σ(x−μ)² / (n−1) |
| stddev | population o sample | mean | raíz de la varianza anterior |
| absolute_deviation | population | mean o median | Σ\|x−c\| / n |

μ=Σx/n. `median` ordena solo para calcular el centro; para n par toma la media
de los dos valores centrales. La desviación absoluta es la **media** de las
distancias absolutas al centro declarado, no mediana de distancias (MAD).
No admite corrección muestral para esa operación. Muestra requiere al menos dos
valores válidos, además de min_points; devuelve None con uno. Población de un
valor y muestra constante suficiente tienen dispersión cero válida.
Los parámetros de dispersión deben omitirse (None) en operaciones básicas;
no se ignoran parámetros incompatibles.

## Ventanas, calendario y reinicios

`moving_reduce(values, *, windows, operation, min_points, null_policy)` admite
solo sum y mean. `windows` contiene pares de índices enteros `[start, stop)`,
0 ≤ start ≤ stop ≤ longitud. **Ambos** límites deben ser no decrecientes entre
ventanas. Admite solapamiento, repetición y ventanas vacías. Cada ventana produce
exactamente una salida, en el orden suministrado. No añade ventanas iniciales,
no comprime posiciones null y no convierte huecos en observaciones. El cliente
construye las ventanas; no se infiere una longitud ni un calendario.

`reduce_periods(observations, *, periods, operation, min_points, null_policy,
normalization=None, center=None)` recibe pares `(datetime.date, value)` y objetos
`petro_methods._kernels.series.calendar.Period`. Reutiliza `group_observations` para validar
y agrupar períodos ordenados, disjuntos y semiabiertos `[start, stop)`. Todas las
observaciones deben estar cubiertas: rechaza huecos que contengan observaciones
y la fecha del stop final. Exige fechas en orden no decreciente antes de agrupar;
no acepta datetime ni cadenas. Fechas repetidas representan observaciones
explícitas distintas y conservan orden y peso. No deduplica. Devuelve tupla de
`PeriodReduction(period, count, value)`, dataclass inmutable; count cuenta no-null,
incluso si propagate impide el resultado. Conserva períodos vacíos con count=0,
value=None. No crea días intermedios. Sin períodos ni filas devuelve ().

`cumulative_reduce(values, *, reset_before, operation, min_points, null_policy,
normalization=None, center=None)` devuelve una tupla con una salida por fila.
La salida i reduce desde el último reinicio hasta i inclusive. `reset_before`
contiene índices enteros válidos estrictamente crecientes; [] declara ausencia
de reinicios. El reinicio se aplica **antes** de incorporar esa fila, que inicia
el nuevo segmento. Admite índice 0 redundante; rechaza duplicados, bool, índices
negativos o fuera de entrada. None no reinicia; con propagate contamina solo
hasta el siguiente reinicio explícito. No resetea al alcanzar min_points, por
cambio de fecha, signo, null o cero. Entrada y reinicios vacíos devuelven ().

## Precisión, errores y límites

Los cálculos usan Fraction de biblioteca estándar para conservar el valor exacto
de cada int o float binario suministrado: sumas con cancelación y diferencias
pequeñas sobre centros grandes no sufren una resta de cuadrados flotante.
Se redondea el resultado final a float. Para stddev, raíz decimal con 80 dígitos
antes de convertir a float evita exigir que la varianza sea un float finito.
Se permite redondeo/subdesbordamiento normales; no se garantiza redondeo correcto
en todos los casos límite de raíz. Una salida fuera del rango float finito falla
con SeriesError `result_out_of_range`, sin saturar ni devolver infinito.

La implementación prioriza claridad y exactitud sobre rendimiento: materializa
entradas y recalcula cada ventana/prefijo. Acumulados pueden requerir trabajo
cuadrático y aritmética racional costosa; no es una API streaming o para volúmenes
masivos. No hay estado global ni acumulador compartido entre llamadas.

Errores SeriesError con texto estable: `invalid_operation`, `invalid_min_points`,
`invalid_null_policy`, `dispersion_convention_required`,
`unexpected_dispersion_convention`, `invalid_value`, `result_out_of_range`,
`invalid_moving_operation`, `invalid_window`, `unordered_windows`,
`invalid_reset_indices`, `date_required`, `unordered_observations`, y los errores
documentados por calendar al validar períodos/cobertura. Opciones se validan
antes de valores; ventanas y reinicios después de valores. Iterables rotos,
filas mal formadas/no desempaquetables y parámetros ausentes conservan el error
Python correspondiente. Los constructores de resultados son contenedores, sin
validación adicional para construcción manual.

## Evidencia reproducible

[cases/series-reductions.json](cases/series-reductions.json) es un fixture JSON
portable, sintético e independiente con expectativas constantes. Por ejemplo,
[0,null,4] tiene suma 4 y media 2; [0,2,4] tiene μ=2, suma de cuadrados 8,
varianza poblacional 8/3 y muestral 4. [0,0,9] tiene desviación absoluta 4
alrededor de media 3, y 3 alrededor de mediana 0. No genera expectativas a partir
de la implementación. Las pruebas consumen únicamente la API pública y verifican
orden, extremos, conteo, límites, errores, calendarios y reinicios.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
git diff --check
python -m pip wheel --no-deps --no-build-isolation --wheel-dir /tmp/series-wheel .
```

El PR registra SHA exacto y prueba del wheel instalado en un venv limpio,
`python -I` desde fuera del checkout con copia portable de pruebas y fixture.
No se verifica software proveedor, otras versiones de Python o sistemas operativos.
