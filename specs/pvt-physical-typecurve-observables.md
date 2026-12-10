# Ajuste físico PSS por presión media o acumulado

## Capacidad cubierta y contraste de contratos

Este contrato completa la selección de **objetivos observables** del ajuste
físico en un dominio útil explícito: tanque cerrado homogéneo monofásico lineal,
presión de fondo constante, geometría vertical centrada validada y unidades SI.
J proviene de la productividad radial PSS, con almacenamiento efectivo S
constante. La selección histórica y cotas son obligatorias. No se estima
geometría, propiedades PVT ni origen de tiempos.

| Objetivo | Parámetros libres | Entrada pública |
| --- | --- | --- |
| Tasa | S con J fijo | [fit_storage](pvt-physical-typecurve-fit.md), sin cambios |
| Tasa | J y S | [fit_productivity_storage](pvt-physical-typecurve-joint-fit.md), sin cambios |
| Presión media absoluta | S con J fijo | `fit_pressure_storage` |
| Volumen acumulado desde t=0 | J y S | `fit_cumulative_productivity_storage` |

Las dos últimas entradas se importan de
`petro_methods._kernels.pvt.physical_typecurve_observables`. La exclusión de objetivo
acumulado en las fichas anteriores se supera **para esta nueva API vertical**;
no se amplía la física ni la API de aquellas implementaciones. Se reutilizan
`PhysicalFitError`, la [geometría vertical](pvt-vertical-pss.md) y el
[balance público](pvt-pss-material-balance.md).

La capacidad «Ajuste de curvas tipo físicas con parámetros y geometría explícitos»
es **cerrable dentro de este dominio acotado**: hay ajuste verificable de uno o
dos parámetros identificables por la señal, objetivos de tasa/presión/acumulado,
selección explícita, pronóstico de los tres observables y diagnósticos. Esto no
cierra equivalencia con todas las geometrías o formulaciones físicas. Quedan
excluidos objetivos de volumen de intervalo, señales mezcladas, fechas/offsets,
cronogramas de presión fluyente, PVT variable, presión inicial desconocida,
volumen superficial, geometría inferida, fracturas, otras ramas verticales y
ampliaciones horizontales. El alcance horizontal previo permanece parcial.
No se cambia TODO. No hay certificado de mínimo global, unicidad, confianza
estadística ni garantía de aplicabilidad a datos de campo.

## Modelo e identificación

Para H=pi−pwf>0, q=J(p−pwf) y S dp/dt=−q producen, con λ=J/S:

- p(t)=pwf+H exp(−λt), en Pa absolutos medios de yacimiento;
- q(t)=JH exp(−λt), en m3/s a condiciones de yacimiento;
- N(t)=SH[1−exp(−λt)], en m3 a las mismas condiciones;
- N(t)=S[pi−p(t)], con N(0)=0.

La presión sola observa **λ**: cambiar J→cJ y S→cS deja p(t) idéntica.
Por eso `fit_pressure_storage` fija J por el `VerticalPSS` suministrado y solo
ajusta S. La API no admite cotas J ni dos parámetros. Su pronóstico de tasa y
volumen depende de ese J externo; no se presenta como inferido de presión.

El acumulado observa amplitud SH y forma λ. Con t2=2t1,
e=exp(−λt1)=N(t2)/N(t1)−1, λ=−ln(e)/t1,
S=N(t1)/[H(1−e)] y J=λS. Esto identifica ambos en datos ideales apropiados,
pero el acumulado temprano N≈JHt apenas observa S; el tardío N≈SH apenas
observa J. Una ventana temporal muy corta también puede ser mal condicionada.
No se convierte una buena SSE en una garantía de identificación.

La geometría tiene tipo exacto `VerticalPSS`, dimensiones/viscosidad/skin/contexto
ya validados. Para acumulado, k_ajustado=k_referencia J/J_referencia, pues
J=2πkh/[μ(F+skin)] con geometría fija. Se construye una geometría nueva mediante
el constructor público y se conserva la original. Para presión se devuelve la
misma geometría, sin cambio de k. Los estados finales y el pronóstico se obtienen
siempre de la geometría y balance públicos, sin duplicar su implementación.

## Entrada, unidades, base y selección

Todas las unidades son obligatorias y exactas: `pressure_unit='Pa'`,
`volume_unit='m3'`, `time_unit='s'`, `storage_unit='m3/Pa'` y para acumulado
`productivity_unit='m3/(Pa*s)'`. La geometría declara `m2`, `m`, `Pa*s`.
Se exige pi>pwf>=0, constantes. El volumen es de referencia en yacimiento;
no hay conversión de PVT o a superficie.

Presión exige `pressure_basis='absolute_reservoir_average'` y filas de tipo
exacto `PressureObservation(time_s, average_pressure_pa, selected=True)`.
No acepta presión de fondo, manométrica ni otra base por etiqueta.

Acumulado exige `volume_basis='reservoir_reference'`,
`cumulative_origin='model_time_zero'` y filas de tipo exacto
`CumulativeObservation(time_s, cumulative_m3, selected=True)`. N siempre parte
de cero en el estado inicial físico: seleccionar una ventana posterior no
reinicia el acumulado. No son volúmenes por intervalo ni diferencias sucesivas.
Las etiquetas son declaraciones del consumidor; la forma numérica no permite
detectar una base falsamente declarada.

Se validan todas las filas, incluso excluidas. Tiempo finito positivo y único,
selección booleana exacta, valor `None` o número finito no negativo. Se aceptan
solo `int`/`float` incorporados, sin booleanos ni subtipos numéricos. No se obliga
a monotonicidad de mediciones ruidosas ni a estar entre los extremos modelados;
una observación fuera de ese rango conserva su residuo. No se recorta ni rellena.

`fit_start_s` y `fit_stop_s` son finitos, 0<=inicio<fin. Se eligen filas
seleccionadas con valor no nulo e inicio<=t<fin; se ordenan por tiempo.
Mínimo tres observaciones de presión o cuatro de acumulado; máximo 1024.
Cero cuenta como medición, null se excluye, duplicados se rechazan incluso
fuera de ventana. No hay relleno, cambio de escala/unidades físicas ni inferencia
histórica. Se conservan historia seleccionada, número de excluidas y entradas.

## Objetivos y búsqueda acotada

Cada llamada acepta **una sola señal**; no mezcla Pa, m3 o m3/s ni introduce
pesos implícitos entre señales. SSE=Σ(modelado−observado)², sin pesos y en
unidades originales: Pa2 para presión, m6 para acumulado. RMSE y residuos usan
Pa o m3, expuestos en `residual_unit`/`sse_unit`. No se ajusta log(p) o log(N).

`storage_bounds=(SL,SU)` exige 0<SL<SU finitos. Para presión se busca λ en
[J_fijo/SU,J_fijo/SL], S=J_fijo/λ, minimizando residuos de presión.

Para acumulado, `productivity_bounds=(JL,JU)` exige 0<JL<JU finitos. Se busca
λ en [JL/SU,JU/SL]. Para cada λ se tiene g_i=1−exp(−λt_i) y:

`max(SL,JL/λ) <= S <= min(SU,JU/λ)`.

El óptimo lineal condicionado es S*=Σ(N_i g_i)/(H Σg_i²), proyectado al
intervalo anterior, con J=λS. La búsqueda no ignora las cotas acopladas.

Se muestrean 513 nodos en log λ, extremos y cocientes de las cuatro esquinas.
Nodos a distancia relativa <=1e-12 se agrupan para que coincidencias de redondeo
entre esquina y malla no formen un falso intervalo diminuto de refinamiento;
se conserva el extremo superior y, salvo esa sustitución, el menor del grupo.
En cajas extremadamente estrechas se conservan los dos extremos. Se refinan
mínimos muestreados con al menos un vecino estrictamente peor mediante 100 pasos
de sección áurea. Se comparan candidatas y empates eligen menor J y luego menor S.
No hay prueba de mínimo global para señales arbitrarias; un mínimo más estrecho
que la malla podría omitirse. `evaluations` cuenta costos distintos en caché.

Solo para proteger aritmética se divide todo el objetivo por una constante común
C². Para acumulado, C=max(SU H,max N_i). Para presión se resta la misma constante
pwf a modelo y observaciones y C=max(H,max |p_i−pwf|). Estas operaciones
algebraicas no cambian los mínimos ni pesos del objetivo original. Se expone C
como `diagnostic_scale`; métricas finales se recalculan con estados públicos
y SSE racional exacta de esos estados flotantes. La suma de cuadrados nunca
retorna infinito ni cero debido únicamente al subdesbordamiento de la métrica.

## Diagnósticos, errores y límites

`ObservableFit` es inmutable: observable, parámetros libres, geometría original
y ajustada, J/S/λ, presiones, cotas, filas, estados, residuos, unidades, SSE/RMSE,
cotas activas, sensibilidades, rango temporal adimensional, estado y evaluaciones.
`forecast(times_s)` retorna `PSSState` con presión media, tasa y acumulado por las
APIs públicas. Admite sus tiempos y límites numéricos; el dominio numérico del
ajuste no constituye una validación física de un pronóstico extrapolado.

Jacobianos normalizados por C, respecto de parámetros logarítmicos libres:

- presión: ∂p/∂log S = H x exp(−x), con J fijo;
- acumulado: ∂N/∂log J = SH x exp(−x),
  ∂N/∂log S = SH[1−(1+x)exp(−x)], con x=λt.

Para x pequeño se evalúa el último corchete con su serie convergente desde x²/2.
Se reportan valores singulares RMS mínimo/máximo y su razón. Para un parámetro
ambos valores coinciden; esa razón no avala dos parámetros de presión.
`informative` exige sensibilidad mínima>=1e-6; para acumulado exige además razón
>=1e-4 y `decay_span=λ(tmax−tmin)>=1e-3`. Son avisos locales de este contrato,
no criterios estadísticos universales ni intervalos de confianza; dependen de C
y de las cotas. `active_bounds` nombra `J_lower/J_upper/S_lower/S_upper` a distancia
logarítmica<=1e-8 (solo S en presión). `status` prioriza `weak_identification`,
luego `active_bounds` o `interior`. Varias cotas pueden estar activas.

Dominio numérico conservador: λ de extremos positivo finito representable y
distinto; λ_max tmax<=100 y λ_min tmin positivo representable. Todos los modelos
de esquina, SH y transformación k deben ser representables en las APIs públicas.
Se exige amplitud/C>=1e-50, para acumulado SL/SU>=1e-50, y para presión
H/pi>=1e-12 para resolver el diferencial. Un denominador condicionado que
subdesborda se rechaza. Se tolera redondeo relativo <=1e-14 al comprobar intervalos
acoplados y J final reconstruido desde k; S se mantiene en sus cotas flotantes.
No se pretende cubrir todos los números IEEE finitos.

Errores `PhysicalFitError` con `.code`: `unsupported_basis`, `unsupported_units`,
`unsupported_geometry`, `invalid_pressure`, `invalid_bounds`, `invalid_window`,
`invalid_observation`, `invalid_time`, `duplicate_time`, `invalid_selection`,
`invalid_value`, `insufficient_observations`, `history_limit`, `numerical_domain`,
`metric_range` (SSE no representable, infinita o positiva redondeada a cero).
Se propagan errores de geometría/balance. Un iterable inválido o argumento no
admitido puede producir `TypeError` estándar. No se devuelve una solución física
alternativa cuando falla el dominio declarado.

## Evidencia sintética

El [fixture](cases/pvt-physical-typecurve-observables.json) usa J radial de anillo
finito calculado independientemente con Decimal80, k=2e-13 m2, S=2e-6 m3/Pa,
H=1e7 Pa y tiempos t_i=i ln(2) S/J, i=1..6. Entonces p_i=pwf+H/2^i,
N_i=20(1−2^−i). Oráculos inversos por una presión o dos acumulados recuperan
los parámetros. Se comprueba además la no identificación separada de J/S por
presión mediante dos modelos con igual λ y distinto volumen/tasa.

Casos ruidosos independientes: perturbaciones explícitas en Pa o m3; Decimal70
y bisección de 120 pasos de la estacionariedad para presión, y eliminación
analítica de amplitud más estacionariedad para acumulado. Se cotejan parámetros,
SSE y una malla rectangular independiente de 441 pares para el caso acumulado.
Estos oráculos no llaman al código de ajuste ni al pronóstico para generar datos.

Las pruebas cubren predicción y conservación exacta/ruidosa, las cuatro cotas,
ventanas temprana/corta/tardía mal identificadas, Jacobianos por diferencias
centrales, selección/nulos/cero, duplicados, no mutación, base, unidad, extremos
representables, métricas rechazadas y compatibilidad de las APIs de tasa.

## Ejemplo público

```python
from math import exp, expm1
from petro_methods._kernels.pvt.vertical_pss import VerticalPSS
from petro_methods._kernels.pvt.physical_typecurve_observables import (
    PressureObservation, CumulativeObservation, fit_pressure_storage,
    fit_cumulative_productivity_storage)

g = VerticalPSS(permeability_m2=1e-13, thickness_m=20, viscosity_pa_s=.002,
                well_radius_m=.2, drainage_radius_m=200, skin=.5,
                context='closed_disk_centered_single_phase_pss',
                permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s')
j, s = g.productivity_m3_per_pa_s, 1e-6
common = dict(geometry=g, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
              storage_bounds=(s/2,s*2), fit_start_s=0, fit_stop_s=4000,
              pressure_unit='Pa', volume_unit='m3', time_unit='s', storage_unit='m3/Pa')
times = (500,1000,2000,3000)
p = fit_pressure_storage(
    [PressureObservation(t,1e7+1e7*exp(-j*t/s)) for t in times],
    pressure_basis='absolute_reservoir_average', **common)
n = fit_cumulative_productivity_storage(
    [CumulativeObservation(t,s*1e7*(-expm1(-j*t/s))) for t in times],
    productivity_bounds=(j/2,j*2), productivity_unit='m3/(Pa*s)',
    volume_basis='reservoir_reference', cumulative_origin='model_time_zero', **common)
assert p.fitted_parameters == ('S',)
assert abs(p.storage_m3_per_pa/s-1) < 1e-7
assert abs(n.productivity_m3_per_pa_s/j-1) < 1e-7
assert abs(n.storage_m3_per_pa/s-1) < 1e-7
for fit in (p,n):
    state = fit.forecast([0,1000])[1]
    assert abs(state.cumulative_m3-fit.storage_m3_per_pa*(2e7-state.average_pressure_pa)) < 1e-10
```
