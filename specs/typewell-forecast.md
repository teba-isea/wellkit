# Pronóstico de P50 de volúmenes mensuales en bbl

## Alcance y trazabilidad

Implementación independiente para la capacidad en TODO.md línea 28 de la base
`ccf407d892ef1231eb63a18408c25ac2774be57e`:
`- [ ] Pronóstico de la serie P50 con el motor de declinación.`
No se modifica TODO ni ningún archivo de #10. El alcance inicial es P50 de
**volúmenes completos mensuales de petróleo en bbl** y Arps **exponencial**.
No se pronostican tasas diarias como volúmenes ni se convierten unidades.
No hay ajuste duplicado: se componen las APIs públicas de
[typewell.statistics](typewell-statistics.md) y [decline.arps_monthly](arps-monthly.md).

Quedan abiertos otros motores, tasas diarias, m³, mezclas de unidades,
normalizaciones con unidades distintas de bbl, meses parciales, ponderación por
cobertura, incertidumbre y validación de normalidad. El pronóstico del P50
histórico es una curva determinista ajustada a medianas por mes; no es el P50
probabilístico de una distribución de pronósticos individuales. No hay paridad
verificada con herramientas de terceros, dependencias nuevas ni datos de proveedor.

## Entrada y ejemplo ejecutable

```python
from datetime import date
from petro_methods._kernels.typewell.statistics import MonthlyObservation
from petro_methods._kernels.typewell.forecast import forecast_p50

# 10 bbl/d constantes; febrero bisiesto=290, abril=300 y mayo=310 bbl.
rows = [MonthlyObservation(c, offset, factor * volume)
        for offset, volume in [(1, 290), (3, 300), (4, 310)]
        for c, factor in [('A', 0.8), ('B', 1), ('C', 1.2)]]
result = forecast_p50(
    rows, value_unit='bbl', base_month=date(2024, 1, 1), min_count=3,
    fit_start=date(2024, 2, 1), fit_stop=date(2024, 6, 1),
    as_of=date(2024, 5, 31), months=1,
)
assert [r.month for r in result.fit_data.observations] == [
    date(2024, 2, 1), date(2024, 4, 1), date(2024, 5, 1)]
assert abs(result.projection[-1].volume_bbl - 300) < 1e-10
```

`forecast_p50(observations, *, value_unit, base_month, min_count, fit_start,
fit_stop, as_of, months, max_decline_per_day=1.0)` recibe un iterable finito de
`MonthlyObservation` de la API pública de estadísticas. Se mantienen sus reglas
de ID/mes único, tipos, finitud, no negatividad y cobertura absoluta `min_count`.
El cliente certifica que los valores representan volúmenes de meses completos
comparables. La etiqueta no puede detectar datos diarios incorrectamente rotulados.

`value_unit` es obligatorio y debe ser exactamente la cadena `'bbl'`. Se rechazan
`'bbl/day'`, `'bbl/month'`, `'m3'` y cualquier otra etiqueta para evitar confundir
magnitud y unidad: el mes de integración está definido por la fila, la unidad de
su volumen es bbl. No se multiplica ni divide por los días del mes. Los factores
adimensionales solo son admisibles si sus resultados siguen expresados en bbl;
no se infieren dimensiones de factores ni se comprueba comparabilidad física.

`base_month` obligatorio es estrictamente datetime.date en día 1: el offset 0
representa ese mes completo. Se suma el offset entero por índice de calendario,
no por duraciones aproximadas de 30 días. Se admiten offsets negativos. Esto
resuelve una convención de calendario sintético para la serie agregada; si se
usaron anclas diferentes por completación, no reconstruye sus fechas originales.
El cliente escoge explícitamente el calendario que desea ajustar. Se preservan
huecos y duraciones reales, incluidos febrero bisiesto y cruces de año.

`fit_start` y `fit_stop` obligatorios son inicios de mes y definen una ventana
no vacía `[fit_start, fit_stop)`. No hay selección automática de una ventana
favorable, eliminación automática de ceros o relajación de cobertura.
`as_of` es fecha estricta de fin de mes y debe cerrar toda la ventana de ajuste
y todos los meses históricos suministrados, incluso los de cobertura insuficiente.
No se permite proyectar sobre meses con filas históricas. Se puede elegir un
cierre posterior al historial, sin añadir filas históricas intermedias.
`months` es entero no negativo (no bool). `max_decline_per_day` es int/float
positivo y finito (no bool); se transmite al motor sin alterar sus restricciones.

## Reglas, salidas y conservación

1. Se validan unidad, fechas de entrada, ventana, horizonte y límite de declinación.
2. Se llama a `monthly_percentiles(observations, min_count=min_count)`.
   Cuenta solo completaciones con valor finito. Cero cuenta; None, NaN e infinitos
   no cuentan. Un par ID/offset duplicado falla aunque tenga null. Cada P50 es
   el cuantil central interpolado del contrato #10, no una media.
3. Se mapea cada offset al calendario suministrado. `history` conserva todas
   las filas devueltas y su cobertura; no se inventan meses totalmente ausentes.
4. Solo P50 distintos de None se convierten a `arps_monthly.Observation`.
   `prepare(..., start=fit_start, stop=fit_stop)` selecciona la ventana.
   Un P50 insuficientemente cubierto permanece None en history y ausente en el
   ajuste. Un P50 cero permanece cero: si está dentro, `fit` lo rechaza;
   si está fuera, history lo conserva y no interviene en el ajuste.
5. `fit(prepared, max_decline_per_day=...)` realiza el único ajuste; su ancla es
   fit_start, aunque la primera observación seleccionada sea posterior.
6. `forecast(model, as_of=as_of, months=months)` produce la proyección.

Devuelve `P50Forecast(history, fit_data, fit_result, projection)` inmutable:

- `history`: tupla cronológica de `P50History(month, offset_months, count,
  volume_bbl)`. `volume_bbl=None` indica cobertura insuficiente; no cero ni una
  observación de volumen. Retiene también los meses fuera de la ventana.
- `fit_data`: `Prepared` público de Arps con observaciones seleccionadas
  completas y ancla fit_start. No comprime el calendario.
- `fit_result`: `FitResult` público, con parámetros, SSE en bbl² y advertencias
  de identificación del motor, sin reinterpretarlas.
- `projection`: tupla de `ForecastRow` públicos: cierre month_end, volumen
  incremental en bbl, acumulado desde as_of en bbl y tasa instantánea en bbl/d.
  Incluye la fila inicial de incremento/acumulado cero por contrato de forecast;
  esa fila no constituye un cero histórico. Con months=0 solo devuelve esa fila.

Se comprueba que todos los meses históricos se puedan integrar completamente
con datetime.date; diciembre de 9999 queda fuera de ese dominio. El límite final
de integración y el instante inicial de proyección deben ser representables,
incluso con horizonte cero. No se modifica la entrada. Los constructores de
salida son contenedores dataclass; la función aplica las validaciones.

## Errores y límites heredados

`ForecastError(ValueError)` expone `.code` estable para el adaptador:

| Código | Condición |
| --- | --- |
| unsupported_unit | Unidad distinta de la cadena bbl |
| invalid_month | base_month/fit_start/fit_stop no es date de inicio de mes |
| invalid_window | fit_start >= fit_stop |
| invalid_as_of | as_of no es date de fin de mes |
| invalid_months | Horizonte no entero no negativo o bool |
| invalid_decline_limit | Límite no positivo/finito o tipo no válido |
| calendar_domain | Mes histórico o límite de proyección no representable |
| projection_overlap | Cierre anterior al fin de ventana o a un mes histórico |

Los errores públicos de estadísticas (`StatisticsError`, incluidos vacío,
duplicados y min_count inválido) y de Arps (`ValueError`, `FitError`) se propagan.
No hay recuperación silenciosa, resultados parciales ni reintentos con otros
parámetros. Un iterador que falla conserva su excepción Python.
Una ventana sin P50 válidos falla en prepare. Menos de tres volúmenes positivos,
cualquier cero dentro de la ventana, límite superior o perfil no identificable
fallan en fit. Se conservan las limitaciones de búsqueda numérica y ausencia de
intervalos de confianza documentadas por Arps.

## Casos analíticos y aceptación

[cases/typewell-forecast.json](cases/typewell-forecast.json) fija entradas y
resultados sintéticos con unidades. Mediana de 0.8V,V,1.2V es V; para tasa
constante 10 bbl/d, V=10×días. Diciembre cero queda fuera de ventana, enero solo
null conserva count=0, marzo está completamente ausente. Febrero, abril y mayo
son 290,300,310 bbl. El ajuste recupera q0=10 y D=0 y junio proyecta 300 bbl.
Estos resultados no se generan con el método probado.

Otro caso usa q0=128 y vida media 29 días desde 2024-02-01, construyendo
volúmenes mediante la fórmula independiente
`128 / D * (2**(-a/29) - 2**(-b/29))`, D=ln(2)/29.
El test fija además junio=152.00883237283335 bbl y tasa final
3.4655959168331627 bbl/d. Comprueba ajuste y proyección por API pública con
huecos, nunca mediante una tasa tratada como volumen. Tolerancias: constante
1e-10 bbl; declinante 1e-6 bbl, 1e-7 bbl/d, D 1e-9/día, q0 1e-6 bbl/d.

`tests/test_typewell_forecast.py` comprueba extremo a extremo, cobertura
insuficiente dentro de ventana, cero dentro/fuera, stop exclusivo, unidades
obligatorias, errores propagados, fechas, dominio de calendario, iteradores,
permutación, inmutabilidad, horizonte cero y cruce de año. El PR registra
SHA exacto probado, wheel y suite completa usando la API instalada con Python -I
fuera del checkout. No verifica otras versiones/plataformas ni datos de proveedor.
