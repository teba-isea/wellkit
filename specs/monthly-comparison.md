# Comparación de pronósticos mensuales de petróleo

## Alcance

`production.compare_monthly(history, model, *, as_of, months, start=None)`
permite separar dos preguntas. ¿Cuánto cambia el pronóstico al igualar el
último volumen medido? ¿Cuánto cambia al prolongar la tasa media de ese mes
sin declinación? La operación es explícita. El usuario elige el modelo y
conserva los tres resultados. El contrato cubre cálculo y calendario.
La conveniencia de cada escenario requiere validación fuera de muestra.

## Datos y calendario

Se aplican las mismas ventanas y rechazos que en
[el pronóstico mensual](../docs/python-api/production.md). Cada
`decline.MonthlyVolume` lleva el primer día de un mes y su total de petróleo
de superficie en bbl. El historial puede llegar desordenado. El ajuste usa
meses completos positivos desde `start`, si se indicó, hasta el cierre
`as_of`, inclusive. Los huecos conservan sus días naturales. Un cierre de
registro posterior al último dato deja un intervalo sin observaciones.

Se especifica [Exponential](arps-monthly.md),
[WeightedExponential](monthly-forecast-methods.md#arps-exponencial-ponderado-por-recencia),
[Hyperbolic](arps-general-fit.md) o [FreeB experimental](arps-free-b.md).
El ajuste por mínimos cuadrados de volúmenes se hace una sola vez.
El último mes usado M es el de mayor fecha dentro de la ventana, aun cuando
el historial incluya mediciones posteriores al corte. El usuario debe
comprobar qué datos y revisiones conocía entonces.

## Cálculo y salidas

El registro inmutable `MonthlyComparison` conserva en `fitted` el
`MonthlyForecast` original, incluidos la fila del corte y sus diagnósticos.
Sean V el volumen de `last_observed`, L los días naturales de M y F la integral
de la curva ajustada en M. Las tres magnitudes de diagnóstico son

```text
last_fitted_bbl   = F
last_residual_bbl = V − F
scale_factor      = V / F
```

Un residuo positivo indica que el ajuste quedó por debajo del volumen medido.
Es un residuo en la muestra usada para ajustar. El factor es adimensional.

Para cada mes futuro j de Lⱼ días, se integra desde el inicio del mes
hasta el inicio del siguiente, con extremo superior excluido. La tupla
`rows` contiene `months` registros `MonthlyComparisonRow` con `month_end`
y tres volúmenes incrementales de superficie en bbl. Si `months=0` se
conservan los diagnósticos y la tupla está vacía.

```text
fitted_bbl      = Fⱼ = ∫ⱼ q(t) dt
rescaled_bbl    = (V / F) Fⱼ
persistence_bbl = (V / L) Lⱼ
```

La segunda igualdad se deduce de la linealidad en la amplitud de Arps.
Se usa el [reescalado por integral mensual](anchoring.md) para obtener
una curva que integra 1 bbl en M. Se multiplica su integral futura por V
al final para evitar redondear una medición muy pequeña a una tasa diaria
nula. Para b > 0 el traslado al inicio de M conserva la
declinación local D₀/(1 + b D₀ t), con t en días. En la persistencia se
prolonga una media diaria de calendario en bbl/d. Una tasa instantánea de
cierre puede ser distinta. Si D = 0 el reescalado coincide algebraicamente
con la persistencia, incluso cuando el ajuste subestima un historial creciente.

Un mes con paros o cambios operativos puede dominar las dos alternativas.
Conviene revisar el dato y su antigüedad. Las tres trayectorias carecen de
probabilidades asignadas. Su separación no cuantifica incertidumbre predictiva.

## Rechazos

En `compare_monthly` los errores se comunican por `wellkit.WellkitError` y
afectan a toda la comparación. Se conservan los [códigos del ajuste y el calendario](../docs/python-api/decline.md#monthly-rejection-codes),
incluidos `measured_zero` y `partial_month` dentro de la ventana.
El volumen ajustado F, el factor y los tres volúmenes de cada fila deben
ser finitos y estrictamente positivos. En otro caso se devuelve `numeric_range`.
La normalización se valida también con horizonte cero. El pronóstico original
puede seguir siendo calculable por separado.

## Persistencia cuando se rechaza el ajuste

`production.compare_monthly_or_persistence` acepta los mismos argumentos.
Si el ajuste y las tres proyecciones son válidos devuelve la misma
`MonthlyComparison`. Si el ajustador rechaza una ventana válida con al
menos una observación, devuelve `PersistenceOnly` para revisión. No intenta
otro modelo ni cambia la ventana. Esta distinción permite conservar una
referencia al procesar varios pozos sin atribuir al ajuste un volumen
que se calculó por otro método.

`fit_error_code` conserva el [motivo del ajuste](../docs/python-api/decline.md#monthly-rejection-codes),
por ejemplo `measured_zero`, `insufficient_data`, un límite de búsqueda,
identificación insuficiente o `numeric_range` del ajuste.
`review_required` es siempre verdadero. `last_observed` es el registro
completo más reciente dentro de la ventana y `as_of` es el cierre solicitado.
`months_since_last_observation` cuenta los meses naturales entre M y el
corte, incluso al cambiar de año. Vale cero si M es el mes del corte.

Cada `PersistenceRow` de `rows` contiene solo `month_end` y
`persistence_bbl`. Se conserva la ecuación anterior, con `volume_unit="bbl"`
y `volume_basis="surface"`. Las filas comienzan el mes posterior al corte.
No se rellenan huecos. Un cero medido en M da exactamente cero en todos
los meses. Puede reflejar una interrupción temporal. La referencia requiere
revisar la operación antes de usarla. Con horizonte cero se conservan el
motivo y la fecha, con `rows` vacío.

Una ventana sin observaciones, entradas o parámetros inválidos y errores
del calendario siguen produciendo `WellkitError`. Lo mismo ocurre si falla
la proyección o el reescalado de una curva ya ajustada o si la persistencia
excede el rango numérico. La procedencia del error importa, incluso si dos
etapas usan el mismo código. Estas reglas de devolución son decisiones de
Wellkit. La persistencia no estima el régimen de flujo ni su incertidumbre.

## Controles analíticos

[Casos JSON](cases/monthly-comparison.json) · [Pruebas públicas](../tests/test_monthly_comparison.py)

En `persistence_cases`, los [controles de resultados parciales](../tests/test_monthly_persistence.py)
usan el cociente exacto de días. Diciembre con 310 bbl da 10 bbl/d.
Tras un enero sin dato, febrero bisiesto da 290 bbl y marzo 310 bbl.
Un último mes medido con cero conserva ese cero. La tolerancia relativa
de 10⁻¹² se aplica a los volúmenes, con tolerancia absoluta nula.

En `cases` cada fila esperada da cierre, ajuste, reescalado y persistencia,
en ese orden.

1. Agosto, octubre y diciembre de 2023 duran 31 días y sus inicios distan
   61 días. Para una exponencial las integrales predichas son C(1,r,r²)
   con r = exp(−61D). Para observaciones (405,180,120) bbl se elimina C por
   proyección. Minimizar el error cuadrático equivale a maximizar
   (405 + 180r + 120r²)² / (1 + r² + r⁴). El signo de la derivada es el de
   180 − 165r − 690r³ − 180r⁴. El polinomio decrece para r ≥ 0 y se anula en
   1/2. Así D = ln(2)/61 día⁻¹, C = 400 bbl, F = 100 bbl y V/F = 1,2.
   Desde el 1 de diciembre, para un intervalo que empieza a los a días y
   dura n días, Fⱼ = 100 × 2^(−a/61) × (1 − 2^(−n/61))/(1 − 2^(−31/61)).
   Febrero, marzo y abril de 2024 usan (62,29), (91,31) y (122,30).
   Los valores de referencia se calcularon con 55 dígitos decimales.
2. Para (310,620,930) bbl en los mismos meses, la proyección admisible más
   cercana es constante, con 620 bbl por mes de 31 días. Toda secuencia
   decreciente tiene covarianza no positiva con esos datos crecientes.
   El caso de 10 bbl/d comprueba el horizonte cero.
3. En el caso de subdesbordamiento los primeros totales proceden de
   q(t) = 100 exp(−0,5t) en los días [0,31) y [31,60). En enero de 2026 el
   valor medido sintético es 10⁻²⁰⁰ bbl. El ajuste da una integral redondeada
   a cero allí. Se comprueba el rechazo de la división incluso sin filas futuras.
4. Si F sigue siendo representable pero V es uno o doce múltiplos del
   menor positivo binario64, se compara el resultado exacto tras redondear
   V por el cociente de integrales exponenciales de abril o mayo y marzo.
   Este control de aritmética no representa volúmenes físicos de campo.
5. Para q(t) = 10¹⁰⁰ exp(−0,5t) desde enero de 2024, al inicio de abril de
   2028 han transcurrido 1552 días. La integral de la curva ajustada es
   representable al combinar la amplitud con el decaimiento antes de
   redondear. La curva reescalada a 1 bbl en el último mes del ajuste
   pierde su integral de abril por subdesbordamiento. La comparación
   conserva el rechazo del caso al exigir una integral unitaria positiva.

La tolerancia relativa de 10⁻⁷ del primer caso cubre la resolución del
mínimo con residuo no nulo. Cerca del óptimo el cambio de la suma de cuadrados
es de segundo orden, y la resta V − F amplifica el error relativo en F
por un factor de cinco. Se usan 10⁻¹² para los controles constantes y la
persistencia, y 2 × 10⁻¹⁰ para las integrales analíticas sin ruido de los
otros modelos. La tolerancia absoluta es cero en el JSON. Fechas, códigos,
número de filas y valores originales se cotejan exactamente. Estas tolerancias
solo describen aritmética en los casos de prueba.

## Fuentes y decisiones

- J. J. Arps (1945), [Analysis of Decline Curves](https://doi.org/10.2118/945228-G),
  [p. 234, ecs. 2–4](https://blasingame.engr.tamu.edu/z_WPA/z_WPA_%28Generic%29/WPA_Various_Tech_Papers_%28Prod_Data_Anl%29/SPE_00000_Arps_Decline_Curve_Analysis.pdf#page=7)
  y [p. 239, ecs. 10–15](https://blasingame.engr.tamu.edu/z_WPA/z_WPA_%28Generic%29/WPA_Various_Tech_Papers_%28Prod_Data_Anl%29/SPE_00000_Arps_Decline_Curve_Analysis.pdf#page=12).
  Aquí D es nominal por día, equivalente a 1/a₀ en la expresión de tasa.
- R. J. Hyndman y G. Athanasopoulos (2021), *Forecasting: Principles and
  Practice*, 3.ª ed., [3.1, calendario](https://otexts.com/fpptr/transformations.html)
  y [5.2, método ingenuo](https://otexts.com/fpptr/simple-methods.html).
  Wellkit aplica la persistencia a la media diaria de calendario. La elección
  de M, el reescalado y la presentación conjunta son decisiones del proyecto.
