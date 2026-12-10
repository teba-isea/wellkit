# Alineación mensual y normalización de completaciones

## Estado y alcance

Contrato e implementación nuevos e independientes, Python >=3.11, biblioteca
estándar y datos sintéticos. Cubre las cuatro capacidades de alineación por
primera observación válida, pico, evento suministrado y normalización por factor
fijo. No declara paridad con productos de terceros. No calcula percentiles,
pronósticos, relleno, resolución de identidades, conversión de unidades ni
promedios entre completaciones. Una ficha no cambia el estado de TODO.md.

## Entradas y API

```python
from datetime import date
from petro_methods._kernels.typewell.alignment import Observation, align

rows = align(
    [Observation("C1", date(2024, 1, 1), 0),
     Observation("C1", date(2024, 3, 1), 12)],
    mode="event", events={"C1": date(2024, 2, 1)}, factors={"C1": 2},
)
assert [(r.offset_months, r.normalized_value) for r in rows] == [(-1, 0), (1, 6)]
```

`align(observations, *, mode="first_valid", events=None, factors=None)` recibe
un iterable finito no vacío de `Observation(completion_id, month, value)`.
El identificador es un `str` no vacío ni de solo espacios. Se conserva exacto,
sensible a mayúsculas; no se recortan espacios ni se resuelven alias. `month`
es estrictamente `datetime.date` en día 1, sin hora. Representa el mes calendario
completo, de ese inicio hasta el siguiente (extremo excluido), incluso febrero
bisiesto. No se aceptan filas parciales o fechas de cierre. El mes 9999-12 se
permite como etiqueta sin construir su sucesor fuera del dominio de `date`.

`value` es `None` o un `int`/`float` finito no negativo, excluyendo booleanos y
subtipos numéricos. El cliente suministra una única magnitud y unidad comparable
para todas las filas; no hay inferencia ni validación dimensional. El pico se
calcula sobre esos valores mensuales, sin dividir por días calendario. Un cero
es medido y válido; `None` es un dato explícitamente desconocido. Un mes sin fila
permanece ausente. No se inventan filas para completar un rango.

`events` es un `dict` con exactamente una fecha de inicio de mes por cada ID
presente, solo en modo `event`. Se admite un evento antes, después o dentro de
un hueco del historial; no necesita una observación coincidente. Fechas de evento
intramensuales se rechazan: el cliente debe resolver explícitamente su mes.
`factors`, si se suministra, es un `dict` que cubre exactamente los IDs presentes,
con un número `int`/`float` finito estrictamente positivo por ID (no booleano).
Sin ese argumento, cada factor es 1. No se aceptan claves adicionales ni faltantes.

## Reglas y salidas

- `first_valid`: ancla en el primer mes cronológico con valor distinto de `None`,
  incluido cero. Conserva filas null anteriores con offsets negativos.
- `peak`: máximo valor mensual medido; empate exacto se resuelve por el mes
  cronológicamente más antiguo. No hay tolerancia de empate ni suavizado.
- `event`: ancla en la fecha suministrada. Conserva todos los meses anteriores
  y posteriores, aunque ninguno tenga valor medido.
- Si una completación solo tiene null, los dos primeros modos fallan; `event`
  permite conservarla. El fallo es total, sin devolver resultados parciales.
- `offset_months = 12 * (año_mes - año_ancla) + mes_mes - mes_ancla`.
  El calendario no comprime huecos. No es una duración en días ni meses de 30 días.
- `normalized_value = value / factor`, o `None` si el valor es null. Es división,
  no multiplicación. No se modifica la elección del ancla. La unidad resultante
  es unidad del valor / unidad del factor (el fixture usa factor adimensional).

Se devuelve una tupla de `AlignedObservation` inmutables ordenada por ID
(orden de cadenas de Python) y luego por mes. Cada fila conserva `completion_id`,
`month`, `value`, `anchor`, `offset_months`, `factor` y `normalized_value`.
No se mutan las entradas. La división usa precisión de `float` de Python;
se rechaza resultado no finito y se permite su redondeo/subdesbordamiento normal.
Para datos válidos, cualquier permutación de entrada da la misma salida.

## Rechazos

`AlignmentError` hereda de `ValueError` y expone `.code` estable. El texto del
mensaje es informativo. Se valida primero modo; luego cada fila en orden de
entrada (tipo, ID, fecha, duplicado, valor); luego entrada vacía, eventos,
factores y, finalmente, anclas/salidas en orden de ID. Cuando hay múltiples
fallos simultáneos se informa el primero según ese orden. Un argumento no
iterable en `observations` conserva el `TypeError` normal de Python; errores
producidos por el propio iterador se propagan.

| Código | Condición |
| --- | --- |
| `invalid_mode` | Modo distinto de los tres admitidos |
| `invalid_observation` | Elemento no es Observation |
| `invalid_completion` | ID inválido |
| `invalid_month` | Fecha de fila/evento no es date de inicio de mes |
| `duplicate_month` | Par ID/mes repetido, incluso si ambas filas son null o cero |
| `invalid_value` | Valor negativo, no finito, no numérico o fuera del dominio finito |
| `empty_input` | Ninguna fila |
| `event_keys` | Eventos ausentes, tipo incorrecto o claves no exactas en modo event |
| `unexpected_events` | Se suministran eventos fuera de modo event |
| `factor_keys` | Factores con tipo o claves incorrectos |
| `invalid_factor` | Factor no numérico, no finito o no positivo |
| `no_valid_observation` | Completación sin valor medido para first_valid/peak |
| `normalization_overflow` | División produce resultado no finito |

## Casos sintéticos y aceptación

[cases/typewell-alignment.json](cases/typewell-alignment.json) es JSON estándar
sin NaN/Infinity, con fechas ISO, unidades explícitas, IDs de caso, entradas,
resultados calculados manualmente y rechazos esperados. A conserva diciembre
null, enero cero, febrero ausente y marzo/abril con pico empatado de 12.
B muestra otra completación con factor distinto. Los eventos cubren huecos y
ambos extremos externos. Los tests consumen estos resultados, comparan offsets,
anclas, valores, factores y orden exactos y comprueban la permutación inversa.
Los cocientes del fixture son exactos; el test de división por 3 usa 14 decimales.
Además se prueban tipos, duplicados, IDs, claves, null completo, no finitos,
desbordamiento, límites de calendario e inmutabilidad de la lista de entrada.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m unittest discover -s tests -p test_typewell_alignment.py -v
git diff --check
```

La validación instalada usa un wheel sin dependencias de ejecución, un venv
nuevo y `python -I` desde fuera del checkout; consulta evidencia en el PR.
Verificación local en Linux y Python disponible en Cloud. No se cotejó contra
software/datos del proveedor ni se verificaron Windows/macOS.

## Fuentes y decisiones

La representación de fechas utiliza el calendario gregoriano de
[datetime.date, documentación primaria de Python](https://docs.python.org/3/library/datetime.html#date-objects).
La selección de ancla, el desempate, la división por factor y los eventos fuera
del historial son decisiones explícitas de este contrato; no se atribuyen a
ningún proveedor. La aritmética de offsets sale de la diferencia de índices
enteros de mes, independiente de la duración del mes. Todo el código y los
casos son nuevos; no requieren software legacy ni dependencias adicionales.
