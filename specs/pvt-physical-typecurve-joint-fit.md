# Ajuste conjunto de productividad y almacenamiento PSS vertical

## Capacidad y alcance

Avance de «Ajuste de curvas tipo físicas con parámetros y geometría explícitos»:
se ajustan **dos parámetros positivos acotados**, J y S, a tasas de un tanque
cerrado homogéneo monofásico con productividad radial vertical PSS. La geometría
se suministra como `VerticalPSS` del contrato [vertical](pvt-vertical-pss.md).
Sus dimensiones, viscosidad, skin y contexto quedan fijos. No se estima ninguna
dimensión ni se selecciona una geometría a partir de la señal.

La capacidad concreta de ajustar dos parámetros y seleccionar historia queda
cubierta para este subcaso. La casilla general sigue **parcial**: no incluye
geometrías fracturadas, otras ramas verticales/horizontales, propiedades variables,
PVT inferido, presión fluyente variable, objetivos de volumen de período o
acumulado, fechas, offsets o conversión a volumen de superficie. Tampoco certifica
validez física de datos de campo, incertidumbre estadística o unicidad global.
El alcance horizontal anterior permanece parcial. No se modifica TODO.

La API [de un parámetro](pvt-physical-typecurve-fit.md), `fit_storage`, se conserva.
Esta API separada utiliza sus tipos públicos `RateObservation` y
`PhysicalFitError` y compone las APIs públicas vertical y
[balance de materiales](pvt-pss-material-balance.md).

## Modelo, unidades y parametrización

`fit_productivity_storage` vive en
`petro_methods._kernels.pvt.physical_typecurve_joint_fit`. Requiere etiquetas exactas:

| Magnitud | Etiqueta | Interpretación |
| --- | --- | --- |
| Presión inicial y de fondo | `Pa` | absolutas, constantes, pi > pwf >= 0 |
| Volumen | `m3` | condiciones de yacimiento de referencia |
| Tiempo | `s` | transcurrido desde el estado inicial declarado |
| Tasa | `m3/s` | mismo volumen y base temporal |
| J | `m3/(Pa*s)` | productividad pseudoestacionaria |
| S | `m3/Pa` | almacenamiento efectivo lineal constante |

Las unidades de la geometría son `m2`, `m`, `Pa*s`, validadas por `VerticalPSS`.
No hay conversión automática, modificación de escala física, ajuste de origen
temporal, estimación de PVT ni inferencia de unidades. Cero diferencial de presión
se rechaza: ninguna tasa de ese modelo permite identificar J o S.

Con H=pi−pwf>0, el balance S dp/dt=−q y q=J(p−pwf) da:

- q0 = J H, λ = J/S;
- q(t) = q0 exp(−λt);
- p(t) = pwf + H exp(−λt);
- N(t) = S H [1−exp(−λt)] = S[pi−p(t)].

La parametrización q0, λ separa amplitud y caída. Con tasas ideales positivas en
dos tiempos distintos, λ=ln(q1/q2)/(t2−t1), J=q1 exp(λt1)/H, S=J/λ.
Esto permite un oráculo exacto. No demuestra que una señal ruidosa, casi plana o
medida después del agotamiento identifique dos parámetros con precisión útil.

Para la geometría vertical fija, J=2πkh/[μ(F+skin)], con F finito del contrato
vertical. Por tanto k_ajustado=k_referencia J_ajustado/J_referencia. La geometría
retornada se construye con esa permeabilidad usando el constructor público;
no cambia h, rw, re, μ ni skin. Se expone tanto geometría de referencia como
ajustada. J y S se ajustan independientemente: no se impone relación entre k y S
sin datos de porosidad/compresibilidad. El balance conserva volumen a condiciones
de yacimiento; no predice reservas o decisiones económicas.

## Historia explícita

`observations` es un iterable de `RateObservation(time_s, rate_m3_per_s, selected)`.
Se validan **todas** las filas, incluso las excluidas:

- tipo exacto `RateObservation`; tiempo finito, estrictamente positivo y único;
- `selected` booleano exacto; tasa `None` o número finito no negativo;
- números `int`/`float` incorporados; no booleanos, strings ni subtipos numéricos.

`fit_start_s` y `fit_stop_s` son segundos finitos, 0 <= inicio < fin.
Se selecciona `selected=True`, tasa no nula, inicio <= t < fin y se ordena por t.
Se requieren entre **4 y 1024** observaciones seleccionadas (dos parámetros).
Cero es una tasa medida y cuenta; `None` se excluye. No hay interpolación,
relleno, compresión temporal ni selección implícita de una ventana conveniente.
Duplicados se rechazan incluso si una fila es nula o está fuera de ventana.
El resultado conserva filas seleccionadas y número de excluidas; no muta entradas.

## Objetivo, cotas acopladas y algoritmo

`productivity_bounds=(JL,JU)` y `storage_bounds=(SL,SU)` son pares finitos con
0 < límite inferior < superior. El objetivo es SSE = Σ(q(ti)−yi)², sin pesos,
**en unidades originales de tasa**, sin logaritmos de las tasas ni normalización
por observación. Se reportan residuos, SSE en m6/s2 y RMSE en m3/s.

Para cada λ en [JL/SU, JU/SL], el intervalo factible es:

`max(JL, λ SL) <= J <= min(JU, λ SU)`.

Sea ei=exp(−λti). Sin cotas, J*=Σ(yi ei)/(H Σei²). Se proyecta J* al intervalo
acoplado anterior y S=J/λ. Así se resuelve analíticamente la amplitud condicionada
a λ; no se buscan J y S como dos coordenadas independientes de caja negra.

La búsqueda escalar incluye 513 puntos uniformes en log λ, extremos y los cuatro
cocientes de esquinas J/S. Refina por sección áurea (100 iteraciones) cada mínimo
local muestreado con al menos un vecino estrictamente peor. Compara todas las
candidatas; empates eligen menor J y luego menor S. Es determinista bajo el mismo
entorno numérico. No es una prueba de mínimo global para señales arbitrarias;
puede omitir mínimos más estrechos que la malla. No es una garantía de unicidad.
`evaluations` cuenta evaluaciones distintas de la función perfilada en caché.

Una constante común C=max(JU H, max yi) protege los cálculos internos: dividir
todas las tasas por C multiplica el objetivo entero por 1/C² y no cambia sus
mínimos ni pesos. Los estados y métricas finales se recalculan mediante las APIs
públicas en unidades originales; SSE se acumula con racionales exactos de los
estados flotantes. El J final proviene de la geometría ajustada. La conversión
k→J admite desviación de redondeo relativa <=1e-14 respecto de las cotas J;
S se limita exactamente a sus cotas flotantes. No hay extrapolación de cotas.

## Diagnósticos y dominio numérico

`JointFit` es inmutable. Incluye J, S, λ, q0, geometrías, presiones, cotas,
intervalo factible de λ, historia seleccionada, estados, residuos, SSE/RMSE,
`active_bounds`, sensibilidades, rango temporal adimensional y evaluaciones.
`forecast(times_s)` retorna `PSSState` con presión media, tasa y acumulado
mediante la geometría ajustada y el balance público. Su dominio de tiempos y
sus errores son los del balance; el límite de exponentes del ajuste no limita
por sí solo un pronóstico posterior. No es una validación física de extrapolación.

Se calcula el Jacobiano de q/C respecto de (log J, log S):
`[q/C (1−λt), q/C λt]`. Los valores singulares RMS se exponen como
`relative_sensitivity_min/max`; `sensitivity_ratio` es mínimo/máximo, y
`diagnostic_rate_scale_m3_per_s` expone C. Son sensibilidades locales relativas,
no intervalos de confianza ni un rango de incertidumbre. Un determinante por
varianza ponderada evita restar cantidades casi iguales cerca de rango uno.

`decay_span` = λ(tmax−tmin). `informative=True` exige simultáneamente valor
singular mínimo >=1e-6, razón >=1e-4 y decay_span >=1e-3. Son umbrales de aviso
de este contrato, no criterios estadísticos universales; dependen de la caja
de cotas mediante C. `active_bounds` nombra `J_lower`, `J_upper`, `S_lower`,
`S_upper` a distancia logarítmica <=1e-8. Pueden activarse varias.
`status` es `weak_identification`, o si resulta informativo, `active_bounds`
o `interior`. Un buen residuo no sustituye estos avisos ni prueba el modelo.

Se rechaza con `PhysicalFitError('numerical_domain')` el ajuste si cocientes
λ de esquinas no son positivos finitos representables/distintos, si
(JU/SL)tmax >100, o si λ_min tmin no es positivo representable. También si
JH, la transformación k o las capacidades SH de esquina no son representables
en el modelo público. Se exige JL/JU >=1e-50 y JU H/C >=1e-50 para mantener
la regresión condicionada en rango. Se rechazan otros intermedios no
representables o intervalos que se invierten más que el redondeo de 1e-14.
Este dominio conservador evita interpretar subdesbordamiento como identificación;
no pretende cubrir todos los números IEEE finitos. SSE final no representable,
infinita o positiva que redondea a cero produce `metric_range`.

Otros códigos propios: `unsupported_geometry`, `unsupported_units`,
`invalid_bounds`, `invalid_window`, `invalid_pressure`, `invalid_observation`,
`invalid_time`, `duplicate_time`, `invalid_selection`, `invalid_rate`,
`insufficient_observations`, `history_limit`. Se propagan los errores públicos
de geometría y balance. Un iterable inválido puede producir `TypeError` estándar.

## Oráculos y verificaciones

El [fixture sintético](cases/pvt-physical-typecurve-joint-fit.json) declara todas
las unidades y contexto. J se calculó independientemente con Decimal de 80 cifras
usando la fórmula de anillo finito, k=2e-13 m2, S=2e-6 m3/Pa y H=1e7 Pa.
Para i=1..6, ti=i ln(2) S/J y qi=JH/2^i. Por tanto las presiones son
pwf+H/2^i y N=20(1−2^−i) m3. Se recuperan J, S y k y se comprueba balance,
conservación de geometría, selección, permutación y no mutación.

El caso ruidoso usa seis multiplicadores declarados. Un oráculo independiente
Decimal de 70 cifras elimina amplitud, resuelve por bisección 130 pasos la
estacionariedad de λ en un intervalo con cambio de signo y coteja J, S y SSE.
Una enumeración independiente de 441 pares J/S comprueba que ninguno mejora
el resultado de ese caso. No convierte esta comprobación sintética en una prueba
general de optimalidad. Se prueban por separado las cuatro cotas y esquinas
acopladas, ventanas tempranas/cortas/tardías mal identificadas, Jacobiano contra
diferencias centrales, cero, null, selección, extremos y errores numéricos.

## Ejemplo de API

```python
from math import exp
from petro_methods._kernels.pvt.vertical_pss import VerticalPSS
from petro_methods._kernels.pvt.physical_typecurve_fit import RateObservation
from petro_methods._kernels.pvt.physical_typecurve_joint_fit import fit_productivity_storage

g = VerticalPSS(permeability_m2=1e-13, thickness_m=20, viscosity_pa_s=.002,
                well_radius_m=.2, drainage_radius_m=200, skin=.5,
                context='closed_disk_centered_single_phase_pss',
                permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s')
j, s = g.productivity_m3_per_pa_s, 1e-6
rows = [RateObservation(t, j*1e7*exp(-j*t/s)) for t in (500,1000,2000,3000)]
fit = fit_productivity_storage(
    rows, geometry=g, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    productivity_bounds=(j/2, j*2), storage_bounds=(s/2, s*2),
    fit_start_s=0, fit_stop_s=4000, pressure_unit='Pa', volume_unit='m3',
    time_unit='s', rate_unit='m3/s', productivity_unit='m3/(Pa*s)', storage_unit='m3/Pa')
assert abs(fit.productivity_m3_per_pa_s/j-1) < 1e-7
assert abs(fit.storage_m3_per_pa/s-1) < 1e-7
state = fit.forecast([0,1000])[1]
assert abs(state.cumulative_m3-fit.storage_m3_per_pa*(2e7-state.average_pressure_pa)) < 1e-10
```
