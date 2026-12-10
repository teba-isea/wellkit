# Ajuste acotado de almacenamiento con geometría PSS explícita

## Estado y alcance

Contrato nuevo independiente para un subconjunto de TODO.md línea 95 en la base
`b5d490e33f3cfb7f7af5d3ed6170a8cb5ee259f9`:
`- [ ] Ajuste de curvas tipo físicas con parámetros y geometría explícitos.`
La casilla permanece **parcial**. Se ajusta **solo almacenamiento S** con geometría,
productividad J, presión media inicial y presión de fondo fijas y explícitas.
No infiere una geometría desde datos ni acepta un callback genérico de predicción.

Se compone únicamente el pronóstico público verificado de
[VerticalPSS](pvt-vertical-pss.md) o
[CenteredHorizontalPSS](pvt-horizontal-pss.md), ambos basados en el balance
[PSS monofásico cerrado](pvt-pss-material-balance.md). Sus hipótesis, límites,
correcciones aproximadas, condiciones de frontera y unidades se conservan.
La rama horizontal sigue parcial, centrada/isótropa/de penetración completa;
estos tests no amplían su geometría ni validan nuevos coeficientes.

Quedan fuera ajuste simultáneo de permeabilidad/J y S, otros parámetros físicos,
PVT variable, multifase, historia de presión de fondo variable, volumen por período,
objetivo acumulado, offsets de histórico, identificación de área/skin o régimen,
incertidumbre, intervalos de confianza y equivalencia con otro optimizador.
Un segundo parámetro exige un diseño de identificabilidad y oráculos adicionales;
no se añade un grado libre que los datos o el dominio no puedan justificar.

## Modelo, variable ajustada y unidades originales

Cada geometría resuelve J en m3/(Pa*s), que permanece inalterado. Para H=pi-pwf,
la tasa del cierre constante es `q(t;S)=J*H*exp(-J*t/S)` y el acumulado/medio de
presión se evalúan por su API pública, sin duplicar el balance en el ajustador.
Se ajusta S>0, unidad **m3/Pa**, bajo límites finitos y positivos suministrados.
No se usa S como otro nombre para permeabilidad ni se recalculan sus propiedades.

Objetivo fijo, sin pesos ni transformación de observables:

`SSE(S) = sum((q_model(t_i;S)-q_observed_i)**2)`.

Las tasas están en m3/s de yacimiento y SSE en m6/s2; RMSE en m3/s. No son
STB/día ni valores acumulados divididos por mil. No se convierte volumen a
superficie ni se ajusta log(q) para tratar ceros. Cero observado es una medición
seleccionable que contribuye su residual; None es ausente y no contribuye.
Tasas negativas y no finitas están fuera del dominio físico definido.

Los metadatos de entrada obligatorios deben ser exactamente Pa,m3,s,m3/s,m3/Pa
para presión, volumen, tiempo, tasa y almacenamiento. Los sufijos de parámetros
y salidas concuerdan con esas unidades. La geometría ya exige sus unidades de
k/longitud/mu. No se infieren conversiones, fase o condición de referencia a
partir del histórico. Los números mal rotulados siguen siendo responsabilidad
del cliente; las etiquetas no certifican adecuación física.

## API y selección histórica

```python
from petro_methods._kernels.pvt.vertical_pss import VerticalPSS
from petro_methods._kernels.pvt.physical_typecurve_fit import RateObservation, fit_storage

geometry = VerticalPSS(
    permeability_m2=1e-13, thickness_m=20, viscosity_pa_s=.002,
    well_radius_m=.2, drainage_radius_m=200, skin=.5,
    context='closed_disk_centered_single_phase_pss',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
# Datos sintéticos por solución analítica independiente q=q0*exp(-J*t/S).
from math import exp
j = geometry.productivity_m3_per_pa_s
observed = [RateObservation(t, j*1e7*exp(-j*t/1e-6)) for t in (500,1000,2000,4000)]
result = fit_storage(
    observed, geometry=geometry, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    bounds_m3_per_pa=(2.5e-7,4e-6), fit_start_s=400, fit_stop_s=5000,
    pressure_unit='Pa', volume_unit='m3', time_unit='s',
    rate_unit='m3/s', storage_unit='m3/Pa',
)
assert abs(result.storage_m3_per_pa/1e-6-1) < 1e-8
assert result.status == 'interior'
forecast = result.forecast([0,1000,5000])
assert forecast[0].cumulative_m3 == 0
```

`fit_storage(observations, *, geometry, initial_pressure_pa,
bottomhole_pressure_pa, bounds_m3_per_pa, fit_start_s, fit_stop_s, pressure_unit,
volume_unit, time_unit, rate_unit, storage_unit)` acepta solo instancias de tipo
exacto VerticalPSS o CenteredHorizontalPSS, no subclases/callbacks/strings que
seleccionen automáticamente una familia. No se cambian k, radios, espesor, skin,
longitud, contexto ni presiones de la geometría suministrada.

Cada `RateObservation(time_s, rate_m3_per_s, selected=True)` es inmutable:

- Tiempo estrictamente positivo, no fecha/índice. int/float Python finito,
  excluidos bool/subtipos; se convierte a float. Se rechazan duplicados de tiempo
  entre **todas** las filas, aunque estén desmarcadas o tengan null.
- Tasa None o int/float Python finito no negativo, sin bool/subtipos. Se validan
  tipos/dominio incluso en filas fuera de ventana o desmarcadas.
- selected debe ser bool exacto. No se convierte 0/1 ni una expresión condicional.

Se selecciona únicamente si selected=True, tasa distinta de None y tiempo en
`[fit_start_s,fit_stop_s)`. Start puede ser cero y stop debe ser mayor, ambos
finitos/no negativos. Se ordenan las observaciones seleccionadas por tiempo;
permutar una entrada válida conserva el resultado. No se comprimen tiempos ni
rellenan meses/huecos. Se exigen al menos tres observaciones seleccionadas para
un parámetro (más que parámetro+1), y como máximo 1024. No se relaja esa selección
para conseguir convergencia. Se cuenta toda fila excluida en excluded_count.

Los límites son tuple/list de exactamente dos números con 0<lower<upper. Se
valida el modelo en ambos extremos mediante la API pública antes de consumir
el histórico, incluidos presión y representabilidad de productos. El dominio
lineal constante de #59 se conserva; no se compensa una presión inválida ajustando S.

## Búsqueda acotada determinista y métricas

Se usan 129 valores uniformes en log(S), incluyendo exactamente los dos extremos.
Se refinan todos los mínimos locales **muestreados** mediante 100 pasos de sección
áurea en log(S), y se comparan todos esos candidatos con la malla y extremos.
Se elige el coste menor; igualdad de coste se resuelve por S menor. Los ensayos
internos exp(log(S)) se acotan a los límites para impedir que su redondeo salga
fuera de ellos. No se modifican las restricciones del usuario. Es búsqueda
acotada independiente, sin garantía de que una malla finita encuentre todo mínimo
global de historias ruidosas arbitrarias.

Para comparar costes se divide cada residual por una misma escala positiva
`scale=max(q_initial,max(selected_rates))`, o 1 cuando todo es cero. Eso solo
normaliza el cálculo numérico del objetivo; no introduce pesos por observación
ni transforma tasas. La clasificación final usa ese coste proporcional a SSE.
Los residuos reportados están en las unidades originales. SSE se suma usando
racionales de los float finales; si su magnitud no es representable o un valor
no nulo se redondea a cero se rechaza con metric_range, sin publicar una falsa
SSE perfecta. RMSE=sqrt(SSE)/sqrt(n). evaluations cuenta valores de S distintos
cuyo objetivo se evaluó; no todas las llamadas auxiliares de validación/diagnóstico.
La caché conserva costes, no todas las series de estados de cada ensayo.

## Diagnósticos y uso del modelo ajustado

Se devuelve `StorageFit` inmutable, con geometría fija, presiones, S elegida,
límites, observaciones seleccionadas normalizadas, excluded_count, estados
modelados, residuos, SSE/RMSE y evaluations. `result.forecast(times_s)` vuelve
a llamar a la misma API física pública con esa S, sin otro ajuste ni inferencia.
Permite t=0 para pronóstico aunque las observaciones de ajuste deban ser positivas.
Ese pronóstico conserva las limitaciones físicas originales aun si el ajuste es
numéricamente preciso.

Diagnósticos deterministas explícitos:

- at_lower_bound/at_upper_bound indican distancia <=1e-8 en log(S) al extremo.
  Son indicadores numéricos; un intervalo extremadamente estrecho puede activar
  ambos. No son una ampliación automática de límites.
- response_span_relative es RMS de `(q_upper-q_lower)/scale` sobre tiempos
  seleccionados. Si es <1e-6 se omite refinamiento y se conserva el mejor candidato
  de la malla como diagnóstico de datos poco informativos.
- rms_log_storage_sensitivity usa `dq/dlog(S)=q*J*t/S`, normalizado por scale.
  Se evalúa de manera que las colas numéricamente nulas no generen 0*inf.
- informative es True solo si span y sensibilidad son ambos >=1e-6. Es una regla
  diagnóstica declarada, **no** prueba de unicidad, exactitud física o parámetro
  identificable frente a otros parámetros fijados.
- status es weak_identification si informative=False; en otro caso lower_bound,
  upper_bound o interior según los indicadores de límite, en ese orden.

Una historia casi constante a tiempos muy pequeños, una cola agotada o gradiente
cero puede no informar S aunque SSE sea cero. El valor numérico devuelto entonces
no debe presentarse como una estimación física determinada. Una solución en el
límite tampoco certifica que el valor verdadero esté dentro del intervalo.
No se calculan intervalos de confianza ni se sugiere una decisión de campo.

## Errores y alcance que no se infiere

`PhysicalFitError(ValueError)` expone .code:

| Código | Condición |
| --- | --- |
| unsupported_geometry | Tipo distinto de las dos geometrías explícitas |
| unsupported_units | Etiquetas no coinciden con SI declarado |
| invalid_bounds | Límites no positivos/coherentes/finitos o estructura inválida |
| invalid_window | Ventana inválida |
| invalid_pressure | Tipo/finitud de presión inválido antes de validar modelo |
| invalid_observation | Fila distinta de RateObservation |
| invalid_time | Tiempo no positivo/finito o tipo inválido |
| duplicate_time | Tiempo repetido, incluso desmarcado/null |
| invalid_selection | selected no es bool |
| invalid_rate | Tipo/finitud o tasa negativa |
| insufficient_observations | Menos de tres filas válidas seleccionadas |
| history_limit | Más de 1024 seleccionadas |
| metric_range | SSE no finita o no nula que se redondea a cero |

Se validan geometría, unidades, límites, ventana, presiones/modelo en extremos,
filas y conteo, en ese orden; después búsqueda y métricas. Los errores públicos
de la geometría/balance se propagan. Iteradores rotos o no iterables conservan
sus errores Python. No se devuelven resultados parciales ni se silencian fallos.
No se modifica histórico, geometría o listas de límites.

## Oráculos independientes y aceptación

[cases/pvt-physical-typecurve-fit.json](cases/pvt-physical-typecurve-fit.json)
contiene datos propios de geometría SI vertical fija, J calculada con el promedio
radial finito en Decimal de 80 dígitos, S=1e-6 m3/Pa y H=1e7 Pa. Tiempos
`t_i=S*ln(2)*i/J`, tasas `q_i=J*H/2**i`, i=1..4, definen un caso exacto.
Filas adicionales fuera de ventana, desmarcada y null prueban selección sin
relleno. El ruido son factores fijos explícitos, sin aleatoriedad.

`tests/test_pvt_physical_typecurve_fit.py` comprueba recuperación exacta de S,
pronóstico y conservación, SSE original y selección (inicio inclusivo, fin
exclusivo), permutación, no mutación e inmutabilidad. Para ruido, deriva la
condición estacionaria `sum((q-y)*q*J*t/S)=0` y la resuelve **separadamente** con
bisección Decimal a 75 dígitos dentro de un intervalo con signos opuestos, sin
usar el optimizador probado como oráculo. Tolerancia relativa de S: 1e-10 caso
exacto y 2e-8 caso ruidoso; comparación SSE a 1e-22 absoluto.

Se prueban límites inferior/superior activos, poca información temprana,
gradiente cero con SSE cero pero diagnóstico débil, cero observado conservado,
rechazos de tipos/unidades/dominio/conteos y métricas extremas. Otra prueba fija
la geometría horizontal pública en su alcance previo y recupera solo S de tasas
analíticas independientes; no extiende esa física ni ajusta dos parámetros.
El PR registra SHA exacto, SHA256 de wheel, suite y ejemplo por API instalada en
venv limpio con Python -I fuera del checkout. No se verifican datos reales,
paridad externa, geometrías excluidas ni otras versiones/plataformas.
