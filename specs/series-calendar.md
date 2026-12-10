# Series: calendario explícito

## Estado y alcance

Contrato e implementación Python >=3.11 para las cuatro capacidades indicadas
abajo, con biblioteca estándar y datos sintéticos. No declara paridad con otro
producto ni altera Arps. La ficha no modifica el estado del inventario TODO.

- Agrupación de observaciones por períodos calendario.
- Desplazamiento y diferencia entre fechas calendario.
- Tiempo transcurrido en días y meses, sin comprimir huecos.
- Normalización de volumen a tasa por días calendario.

## Entradas y API

Los registros y las operaciones de calendario se importan de `petro_methods.series`.
Todas las fechas Python deben ser exactamente `datetime.date`: se rechazan
`datetime`, textos y valores nulos; no se infiere hora ni zona local. Calendario
gregoriano proléptico, años 1..9999. En JSON las fechas son ISO `YYYY-MM-DD` y
el consumidor las convierte mediante `date.fromisoformat`.

`Period(start, stop)` es un intervalo positivo semiabierto `[start, stop)`.
`days` devuelve su duración entera en días calendario. Puede representar un
mes, un año o una ventana explícita de duración arbitraria; no se infiere
frecuencia ni cobertura a partir de filas.

`group_observations(observations, *, periods)` recibe iterables de pares
`(fecha, valor)` y de `Period`. Los períodos deben estar ordenados y no
solaparse; pueden dejar huecos. Toda observación debe pertenecer a un período;
no se filtran silenciosamente filas fuera de cobertura. Se devuelve una tupla
de `PeriodGroup(period, observations)`, en el orden de períodos; cada conjunto
es una tupla ordenada por fecha con orden de entrada estable para fechas
repetidas. Valores opacos: se conservan ceros, `None`, metadatos y duplicados
sin interpretarlos, copiarlos ni reducirlos. Períodos vacíos producen tuplas
vacías, nunca filas inventadas. Sin períodos y sin observaciones devuelve `()`.

`shift_date(at, *, months=0, days=0, month_end=...)` exige offsets enteros
(no booleanos) y política explícita `"clip"` o `"raise"`. Desplaza meses
directamente desde la fecha original, después días. `clip` ajusta al último
día del mes destino solo cuando el día original no existe; `raise` rechaza
ese caso. Fin de mes no es persistente: 2024-02-29 + un mes = 2024-03-29.
2024-01-31 + dos meses = 2024-03-31; dos llamadas de un mes pueden diferir.

`difference_dates(start, stop, *, month_end=...)` devuelve
`CalendarDifference(months, days)`. Parte de la diferencia de índices
`12*año + mes`, desplaza directamente desde `start` y reduce un mes en
la dirección de avance si ese candidato rebasa el destino. Los días restantes
son la resta de fechas. Siempre reconstruye exactamente el destino con
`shift_date(start, months=resultado.months, days=resultado.days,
month_end=política)`. Con `raise` se rechaza un candidato con día inexistente,
incluso si podría construirse otra descomposición. La diferencia es dirigida,
no necesariamente antisimétrica: 31 de enero → 29 de febrero de 2024 = (1, 0),
la vuelta = (0, -29). No es un conteo de meses de duración constante.

`elapsed_time(start, stop)` devuelve `ElapsedTime(days, months)` firmado.
Los días son la resta exacta de fechas, sin consultar observaciones. Para los
meses se orientan las fechas de menor a mayor, se cuentan aniversarios mensuales
directos desde la primera con ajuste `clip`, y se añade
`días residuales / días entre aniversarios adyacentes`. Se invierte el signo si
`stop < start`; esta medida sí es antisimétrica. Ejemplo: 2024-01-31 →
2024-03-15 = 44 días y `1 + 15/31` meses. No se usa 30, 30.4375 ni un año de
365 días como denominador fijo; ningún mes ausente comprime el eje temporal.

`average_daily_rate(volume, *, period, volume_unit)` recibe un volumen
medido no negativo `int` o `float` finito (no booleano) y una etiqueta de unidad
de volumen no vacía. Devuelve `AverageDailyRate(period, volume, volume_unit,
calendar_days, average_rate, rate_unit)`, con `average_rate = volume / period.days` y etiqueta
`volume_unit + "/day"`. Unidades como `bbl` y `m3` las declara el llamador;
no se valida dimensionalmente la etiqueta ni se convierten unidades. El volumen
debe cubrir el intervalo completo declarado. No se infieren días operativos,
exposición de medición ni completitud a partir de observaciones. El cero
medido produce tasa cero; un volumen ausente se rechaza. Ventanas multimes
incluyen todos sus días, aunque no existan filas históricas en meses interiores.

## Rechazos y precisión

Fallos totales mediante `SeriesError`, sin resultados parciales ni estado de sesión.
Los siguientes mensajes son códigos estables para entradas de forma documentada:

| Código | Condición |
| --- | --- |
| `date_required` | Fecha no exactamente `date` |
| `invalid_period` | Intervalo vacío o invertido |
| `period_required` | Objeto de período incompatible |
| `unordered_or_overlapping_periods` | Períodos desordenados o solapados |
| `observation_outside_periods` | Fecha en hueco o fuera de los intervalos |
| `integer_offset_required` | Offset no entero o booleano |
| `invalid_month_end_policy` | Política distinta de clip/raise |
| `day_unavailable` | Día inexistente bajo política raise |
| `date_out_of_range` | Desplazamiento fuera de 1..9999 |
| `invalid_volume` | Tipo no admitido, negativo, no finito o no representable |
| `volume_unit_required` | Etiqueta no textual, vacía o solo espacios |

Omitir argumentos obligatorios produce `TypeError` de Python. Iterables o pares
mal formados conservan los errores normales de Python. Primero se validan los
períodos de agrupación, después todas las fechas, después cobertura. La tasa
valida período, etiqueta y volumen en ese orden. Fechas y días son exactos;
meses fraccionarios y tasas usan `float` de Python con su redondeo y posible
subdesbordamiento. No se prometen precisión decimal ni propagación de
incertidumbre. Los valores agrupados mantienen sus referencias originales.

## Casos sintéticos y aceptación

Fixture interoperable: [cases/series-calendar.json](cases/series-calendar.json),
versión declarada, identificadores únicos, fechas ISO, números JSON finitos y
resultados esperados literales. Incluye febrero bisiesto de 29 días, febrero
normal de 28, excepción secular de 2100, cero medido, marzo ausente, frontera
semiabierta, desplazamiento negativo, fin de mes, fracciones y rechazo explícito.
Los resultados de ejemplo se obtienen contando días del calendario y dividiendo
volúmenes sintéticos, sin software ni datos de proveedores. Comparación exacta
para fechas/días/agrupaciones; tolerancia absoluta `1e-12` para los ejemplos
fraccionarios. Las pruebas agregan reconstrucción de diferencias, cobertura
inválida, desorden, solapamiento, duplicados estables, unidades, no finitos,
overflow y límites `date.min`/`date.max`.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m unittest discover -s tests -p test_series_calendar.py -v
```

La validación instalada se ejecuta en un venv limpio desde fuera del checkout,
con `python -I`, confirma que el módulo procede de `site-packages`, y carga la
suite y el fixture por ruta absoluta. Evidencia de comandos y resultados se
conserva en el entorno Cloud. No se verificaron Windows, macOS ni otras versiones
de Python; GitHub Actions hosted permanece sujeto al bloqueo de facturación.

## Fuentes y decisiones

- [Python: datetime.date y aritmética de fechas](https://docs.python.org/3/library/datetime.html#date-objects):
  base de fechas gregorianas sin componente horario, comparación y resta.
- [Python: calendar.monthrange](https://docs.python.org/3/library/calendar.html#calendar.monthrange):
  longitud del mes y tratamiento de bisiestos.

Los intervalos semiabiertos, la política clip/raise, la descomposición dirigida
y los meses fraccionarios por aniversarios son decisiones explícitas de este
contrato; no se atribuyen como convenciones universales a las fuentes. No hay
importación ni modificación de la implementación Arps. El `__init__.py` vacío
de `series` permite incluir el nuevo módulo con `namespaces=false` ya existente.
