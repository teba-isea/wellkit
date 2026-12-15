# Pronostica la producción mensual de petróleo con tus datos

[English](arps-monthly.md) · **Español** · [Volver al README](../README.es.md) · [Métodos por tarea](methods.es.md)

Usa el mismo entorno que en el [primer pronóstico](../README.es.md) y sustituye el contenido de tu archivo `forecast.py` por el ejemplo de abajo.

1. **Prepara los totales por mes calendario.** Introduce un volumen de petróleo en superficie, en barriles, por cada mes reportado. Usa la fecha del primer día del mes. Cambiar la fecha de un total parcial no lo convierte en mensual. Márcalo con `complete=False`. El ajuste rechaza los meses parciales dentro de su ventana. Deja sin fila los meses sin datos y conserva una fila por cada cero reportado. El tiempo calendario sigue transcurriendo durante los meses sin datos.
2. **Revisa las condiciones de operación.** Un registro mensual completo puede incluir paradas. El modelo desconoce los días de producción y puede atribuir a la declinación una reducción de volumen causada por una parada. Revisa el historial de interrupciones y cambios operativos antes de elegir la ventana.
3. **Registra la ventana de ajuste antes de ajustar el modelo o consultar las observaciones reservadas.** Usa un inicio de mes para `start`, que se incluye en la ventana, y un fin de mes para `as_of`. Ninguno de los dos argumentos admite fechas de mitad de mes. En este historial sintético, enero reporta cero. Un registro de operaciones independiente, disponible al corte, confirma que el pozo volvió a producir al comenzar el 1 de febrero. Ese registro fundamenta el inicio del ajuste el 1 de febrero. Un cero por sí solo no permite inferir un evento operativo. El ajuste exponencial requiere al menos tres observaciones completas y positivas, y rechaza cualquier cero reportado dentro de la ventana. Conserva enero en el historial y comprueba que la ventana lo excluya.
4. **Ejecuta `python forecast.py`.** El corte al 30 de abril deja fuera los 275 bbl medidos en mayo. Los dos meses proyectados son mayo y junio. Mantén mayo fuera tanto del ajuste como de la selección del modelo y compara su total medido con la proyección.

```python
import json
from datetime import date

from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2024, 1, 1), 0),
    decline.MonthlyVolume(date(2024, 2, 1), 290),
    decline.MonthlyVolume(date(2024, 3, 1), 310),
    decline.MonthlyVolume(date(2024, 4, 1), 300),
    decline.MonthlyVolume(date(2024, 5, 1), 275),
]
result = production.forecast_monthly(
    history,
    decline.Exponential(),
    start=date(2024, 2, 1),
    as_of=date(2024, 4, 30),
    months=2,
)
print("Used months", *(month.isoformat() for month in result.used_months))
print("Excluded months", *(month.isoformat() for month in result.excluded_months))
assert isinstance(result.fit, decline.MonthlyFit)
print("Identification", result.fit.identification)

rows = [
    {
        "month_end": row.month_end.isoformat(),
        "volume_bbl": row.volume_bbl,
        "cumulative_bbl": row.cumulative_bbl,
        "rate_bbl_day": row.rate_bbl_day,
    }
    for row in result.forecast[1:]
]
print(json.dumps(rows, allow_nan=False))
```

Compara las fechas usadas con todos los meses calendario de la ventana de ajuste. Los meses sin datos no aparecen en ninguna de las dos listas y es fácil pasar por alto un hueco. Cuenta los meses calendario completos entre la última observación usada y el corte. Si las mediciones terminan antes del corte, el modelo extrapola durante esos meses antes del primer mes proyectado.

El ajuste usa de febrero a abril y excluye enero y mayo. Los tres totales del ajuste corresponden a 10 bbl/d durante 29, 31 y 30 días. `zero_boundary` indica que el ajuste eligió una declinación diaria de cero, el límite inferior del modelo. Un historial creciente también puede dar ese diagnóstico porque el modelo impide una declinación negativa. El diagnóstico describe el ajuste. El resultado ofrece proyecciones puntuales sin incertidumbre calibrada.

La última línea de la salida es una lista JSON de las filas proyectadas. `result.forecast[1:]` omite la fila de corte, que tiene índice 0. Cada fila indica el volumen del mes completo, los barriles acumulados desde el corte y la tasa instantánea al cierre del mes en bbl/d. Compara los 310 bbl proyectados para mayo con los 275 bbl reservados. Una comparación da un solo error de pronóstico.

## Comprueba cuánto influye la última observación

Para ver tres proyecciones con el mismo ajuste, sustituye `result = production.forecast_monthly(` por `comparison = production.compare_monthly(`. Después de la llamada añade `result = comparison.fitted` para conservar el resto del script y la salida JSON.

Revisa `comparison.last_residual_bbl` (observado menos ajustado) y `comparison.scale_factor` (observado dividido por ajustado). Los 300 bbl de abril coinciden con el ajuste, así que el factor es 1. Con declinación cero, los tres volúmenes de `comparison.rows[0]` dan 310 bbl para mayo. Frente a los 275 bbl medidos en mayo queda un error de pronóstico de +35 bbl.

El [ejemplo de comparación](python-api/production.md#how-much-does-the-last-reported-volume-change-the-projection) muestra qué cambia cuando la curva difiere del último total. Revisa si hubo paros durante ese mes antes de usar el reescalado o la persistencia. Estos escenarios carecen de probabilidades asignadas.

## Conserva una referencia si se rechaza el ajuste

Si la ventana comienza en enero, el cero medido impide el ajuste. Conserva
esa observación. Llama a [`compare_monthly_or_persistence`](python-api/production.md#keep-a-reference-when-the-fit-fails)
con la ventana original. El resultado `PersistenceOnly` marca el pozo para
revisión y prolonga los 10 bbl/d de abril durante mayo y junio. Comprueba la
fecha de la última observación y el motivo del rechazo antes de usar la
referencia. Si el último mes registró cero, la referencia se mantiene en
cero aunque el pozo pueda volver a producir.

[Ejemplo ejecutable del flujo](../examples/production_forecast.py) · [API de producción](python-api/production.md) · [Contrato del flujo](../specs/workflow-controls.md#producción-por-fecha-de-corte) · [Especificación de Arps exponencial](../specs/arps-monthly.md) · [Wellkit Lab](../research/README.es.md)
