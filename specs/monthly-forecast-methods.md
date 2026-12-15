# Métodos explícitos para pronosticar petróleo mensual

## Alcance

Cinco operaciones deterministas, elegidas por el usuario. Cubren proyecciones puntuales e intervalos
de petróleo de superficie en barriles. La elección de ventana,
pesos, exposición y coeficientes requiere juicio y validación fuera de muestra.
Las operaciones devuelven volúmenes por mes calendario, con cierre como etiqueta
y extremo superior de integración excluido.

## Persistencia sin ajuste

`production.persist_monthly(history, *, as_of, months, start=None)` selecciona
historial completo en la misma ventana que [la comparación](monthly-comparison.md).
Sean V el último total observado, L los días de su mes y Lⱼ los del mes
proyectado. Vⱼ = V × (Lⱼ / L). El [pronóstico ingenuo](https://otexts.com/fpp3/simple-methods.html)
se aplica aquí a la tasa media de calendario. Conserva los ceros medidos y
la antigüedad del dato. `PersistenceForecast` lleva el último registro, el
corte, `months_since_last_observation`, las unidades y las filas
`PersistenceRow`. Con horizonte cero conserva los metadatos con filas vacías.

## Arps exponencial ponderado por recencia

`decline.WeightedExponential(half_life_months=H)`, H positivo finito, se admite
en `decline.fit_monthly` y en los flujos mensuales de producción. Mantiene
la curva exponencial y los mismos totales integrados del
[ajuste Arps](arps-monthly.md). Con mᵢ meses naturales entre cada observación
y la última incluida, minimiza

```text
Σ 2^(−mᵢ/H) [Vᵢ − q₀ Aᵢ(D)]²
Aᵢ(D) = ∫ᵢ exp(−Dt) dt
```

D está en [0, 1] d⁻¹ y t son días calendario desde el ancla. El ajuste perfila
q₀ en cada D por mínimos cuadrados lineales, busca en una malla acotada y
refina mínimos locales muestreados, incluidos los puntos de borde. Un ancla
explícita anterior a la primera
observación conserva el tiempo transcurrido. Los huecos amplían la distancia
de ponderación y de integración. H se elige antes de evaluar. Representa énfasis
por recencia, sin supuesto sobre la varianza de medición. El método combina
[Arps (1945)](https://doi.org/10.2118/945228-G) con el
[criterio ponderado de NIST](https://www.itl.nist.gov/div898/handbook/pmd/section4/pmd432.htm).
La semivida y el dominio son decisiones de Wellkit.

Devuelve `WeightedMonthlyFit` con el modelo, `half_life_months`,
`weighted_sse_bbl2` e indicador de identificación. Una solución constante
dentro de la tolerancia de redondeo usa D=0. La identificación es numérica y
la búsqueda no garantiza un mínimo global. La suma ponderada no es
directamente comparable con la SSE de otro conjunto de pesos.

## Escenario de disponibilidad

`production.forecast_monthly_with_availability(history, *, as_of, months,
future_fraction, start=None)` ajusta una exponencial. Cada `AvailabilityVolume`
contiene una `MonthlyVolume` y `on_stream_hours` del mismo mes. Con L días y
h horas, u = h/(24L). Para cada mes utilizable ajusta al equivalente V/u
y conserva las fechas originales. Omite meses con horas desconocidas o
h=0 con V=0. Los deja identificados en `omitted_months`. Un volumen positivo
con h=0 es incompatible. El valor `None` representa horas desconocidas.
Con u positiva, un cero de volumen recibe el mismo rechazo que en Arps.

El resultado `AvailabilityForecast` conserva el ajuste de los equivalentes
en `full_availability` y las filas de volumen obtenidas multiplicando cada
integral por `future_fraction`, una fracción explícita en [0,1]. Se aplica esa
misma fracción a todo el horizonte. Con horizonte cero queda disponible el
ajuste. En el extremo subnormal se aplica la fracción antes de redondear
la integral al volumen final. La división histórica calcula el cociente
V × 24L / h antes de redondear la exposición. La división supone producción
media representativa durante las horas
activas y el escenario supone exposición proporcional en el futuro. El
calendario de paradas, la tasa potencial y los cambios de régimen quedan fuera
de estas hipótesis. Véase [el diseño de DCA-004](../research/dca-uptime.es.md).

## Proyección con tasas recientes y coeficientes del usuario

`production.project_monthly_from_recent_rates(previous, latest, *,
last_on_stream_fraction, coefficients)` evalúa la ecuación empírica ensayada
en DCA-016. Las dos observaciones son meses completos y consecutivos. El corte
es el fin de `latest`. Sean r₀ la media diaria de `latest`, r₋₁ la del mes
previo, f la fracción activa de `latest` y Lⱼ los días del mes futuro j.

```text
Vⱼ = Lⱼ [aⱼ r₀ + bⱼ r₋₁ f + cⱼ r₋₁ (1 − f)]
```

Los tres coeficientes adimensionales se aportan para cada mes futuro, en orden.
Son finitos y no negativos. La longitud determina el horizonte. Cada salida
es una `ScenarioVolume`. f=0 exige volumen final cero. La ecuación se obtiene
por combinación lineal de una tasa reciente y la anterior separada por la
fracción activa e inactiva. Con a=1 y b=c=0 coincide algebraicamente con
la persistencia. Con dos observaciones nulas todas las proyecciones son nulas.
Se calcula el volumen con razones exactas de los valores de entrada
representados y se redondea al final. Si un volumen positivo redondea a
cero, se informa `numeric_range`.
Los coeficientes ajustados, la edad utilizada para calibrarlos y la
elegibilidad se conservan como decisiones externas. El paquete no suministra
coeficientes regionales ni estima la incertidumbre.

## Intervalo a partir de errores de pronósticos vencidos

`production.volume_prediction_interval(calibration, *, forecast_bbl, scale_bbl,
coverage)` aplica el procedimiento de DCA-012 al volumen de un período o
total de horizonte. El llamador aporta registros `VolumeCalibration`
con pronóstico, observación y escala en bbl. Pronósticos y observaciones son
finitos y no negativos. La escala es finita y estrictamente positiva, elegida
con información disponible al emitir. Se exige el mismo objetivo, horizonte,
método y criterio de escala en calibración y aplicación. Si el objetivo es un
total, primero se suman los volúmenes correspondientes de cada historial.
Los cuantiles marginales por mes no se suman.

Para n errores firmados (observado − pronosticado)/escala, se ordenan los
valores. Sea k = piso((n + 1)(1 − coverage)/2), calculado con la representación
decimal de `coverage`. Se exige k ≥ 1. Los dos límites usan los rangos k y
n+1−k, contando desde uno. Cada límite es max(0, f + s × rⱼ), con rⱼ el error
del rango correspondiente,
f el pronóstico nuevo y s su escala. `VolumeInterval` conserva ambos límites
en bbl, la cobertura nominal, n y k. El pronóstico original puede quedar fuera.

Con residuos intercambiables y sin empates, antes de recortar al soporte
la cobertura marginal es 1 − 2k/(n+1). La adaptación de escala sigue
[Lei et al., §5.2](https://arxiv.org/abs/1604.04173). El uso de las colas por
separado se inspira en [Romano et al., teorema 2](https://arxiv.org/abs/1905.03222).
La dependencia temporal, la agrupación y la deriva pueden alterar la cobertura.
El cálculo no verifica esos supuestos ni estima una probabilidad para cada
pozo. Comprobar fuera de muestra, incluyendo por escala y operación.

## Rechazos y controles

Valen los rechazos de calendario, ventana y volumen del
[ajuste mensual](arps-monthly.md). Una semivida inválida da `invalid_model`.
Menos de tres meses positivos da `insufficient_data`, cero medido en el
ajuste da `measured_zero`, un perfil sin identificación da `unidentifiable`
y un mínimo en el límite alto da `upper_boundary`. Una exposición
incompatible da `invalid_availability`, coeficientes inválidos
`invalid_coefficients` y meses no consecutivos `invalid_window`.
El intervalo rechaza `invalid_coverage` fuera de (0,1), `invalid_scale`
para escalas no positivas o no finitas e `insufficient_data` si k=0.
En el ajuste ponderado se considera superior un mínimo a ocho unidades
de redondeo (ULP) de D=1 o más cercano. Se rechazan datos ponderados
positivos que se pierden al normalizarlos. Los límites del intervalo se
redondean después de la proyección sobre el soporte no negativo.
Una proyección con disponibilidad futura positiva se rechaza si su
volumen positivo queda por debajo del rango representable.
Fuera de rango numérico se comunica `numeric_range`. Los controles de
identificación y tolerancia se aplican en volumen normalizado.

[Casos sintéticos](cases/monthly-forecast-methods.json). Persistencia y
proyección reciente se comprueban con razones y días de calendario. El
escenario de disponibilidad usa una tasa constante conocida. El ajuste
ponderado usa la raíz de las ecuaciones normales obtenida por separado y
una curva de declinación conocida junto al límite superior. Para sus
parámetros y volúmenes se usa tolerancia relativa 1e−7, con tolerancia
relativa 1e−10 para la SSE ponderada del caso con ruido. El escenario de
disponibilidad usa tolerancia relativa 1e−12 para volúmenes. Los casos de
persistencia, tasas recientes e intervalos comparan valores exactos en la
escala sintética elegida.
