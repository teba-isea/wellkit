# Estimador tasa–tiempo con refinamiento acotado de D y b

## Casilla, alcance y evidencia histórica

Base `84cabd3152f962fee6b07639fedc52d6d0dc6a48`, Python >=3.11 y biblioteca
estándar. Cubre L11: `Ajuste clásico tasa–tiempo en las familias y restricciones
cotejadas.` en el contrato explícito Arps 0≤b≤1, D≥0, q0≥0, límites independientes
de q0/D/b y error cuadrático de tasa normalizada. El estimador refina soluciones
fuera de nodos y bordes; no se queda en el mínimo discreto del PR anterior.
Ese alcance queda completo. No reclama migración de restricciones históricas no
especificadas o paridad de resultados/UI con otro evaluador.

Se contrastó [tests/final-ratetime/summary.json](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/dca-schedule-closure/tests/final-ratetime/summary.json)
en ref `47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef`: declara **828 casos**,
396 selectorCases, 432 wrapperCases y **7057 comparaciones**, con cero fallos y
cero diferencias de bits. No son 828 nuevas condiciones/restricciones ni 828
comparaciones. Ese agregado no contiene un contrato adicional de optimización,
fronteras o error. No se identifica en él un requisito concreto extra que impida
entregar este estimador. No se exige certificado global o intervalo estadístico
para el contrato; la ausencia de esos certificados es un límite, no un bloqueo.

No se copiaron código, selectores, datos/salidas por caso del proveedor. Las
fuentes matemáticas/históricas del modelo están descritas en la ficha de b libre
anterior; el refinamiento siguiente es autónomo. Solo añade este módulo y su
ficha/test/fixture, sin tocar API anteriores, TODO, infraestructura o dependencias.

## API y contrato heredado

```python
from petro_methods.decline.classic_rate_time_refinement import refine_rate_time
pairs = [(t,12/(1+0.33*0.22*t)**(1/0.33)) for t in [0,1,4,8,15]]
r = refine_rate_time(pairs, anchor=0, reference_rate=12,
    rate_bounds=(1,20), decline_bounds=(0,0.5), b_bounds=(0,1),
    decline_steps=4, b_steps=4, profile_atol=1e-10, profile_rtol=0,
    missing="raise", starts=3, parameter_atol=1e-6,
    loss_atol=1e-16, loss_rtol=1e-12, ambiguity_distance=0.02,
    max_iter=3000, max_evaluations=50000)
assert r.converged and r.solution is not None
assert abs(float(r.solution.b)-0.33) < 2e-5
rates = r.solution.rates([0,1,4,8,15])
```

Reutiliza sin modificar `fit_rate_time_free_b` para validar datos/opciones y crear
la malla original. Conserva ese resultado completo en `result.grid`; el objeto
malla sigue siendo diagnóstico de malla, no se renombra como solución refinada.
Internamente comparte los auxiliares del módulo anterior para conservar exactamente
el criterio y la forma numérica. Es una dependencia local del paquete, sin librería
externa ni cambios de API del módulo anterior.

Se mantienen el dominio y reglas de la ficha `decline-rate-time-free-b.md`:
pares `(tiempo,tasa instantánea)` ya resueltos, al menos tres pares completos y
tres tiempos distintos, tiempos≥anchor, tasas no negativas, cero medido incluido,
None con política omit/raise, validación de int/float finitos sin bool/subclases,
ninguna interpretación de meses, volumen integrado, fechas o sesión. Permite
orden arbitrario, repeticiones y datos dispersos, sin pesos temporales ni relleno.

Límites explícitos: 0≤qmin≤qmax, qmax>0; 0≤Dmin≤Dmax;
0≤bmin<bmax≤1. Igualdad de q0 o D fija ese parámetro. Se conserva
Dmax*max(t−anchor)≤600, límites finitos, referencia positiva y presupuesto original
de malla. Unidades: tiempo/anchor comunes, D en tiempo⁻¹, q0/observado/qref en la
misma tasa; b y coordenadas normalizadas son adimensionales. No convierte unidades,
crecimiento, declinación efectiva, b>1 o cambios de régimen.

## Objetivo y perfilado, conservados

q(t)=q0*g(D,b,t−anchor), con g=exp(−Dτ) para b=0 y
(1+bDτ)^(−1/b) para b>0, evaluado con el límite estable log1p de la API anterior.
**L=Σ[(q_observado−q0*g)/qref]²**, con qref fijo en todos los candidatos.
No compara SSE de transformaciones diferentes ni clasifica familias.

Para cada D/b, perfila a=q0/qref mediante
`a=clip(Σ(g*q_observado/qref)/Σg², qmin/qref, qmax/qref)`.
Es el mínimo exacto en q0 de ese subproblema, no un recorte posterior de un
ajuste de tres parámetros. Usa Fraction sobre g float para conservar sumas,
perfilado y comparación de pérdidas. El redondeo del propio g permanece.

## Arranques, mejora y refinamiento de bordes

`starts` es un entero exacto entre 1 y 20. Selecciona hasta ese número de mejores
mínimos del perfil de b de la malla, ordenados por (L,b,D,q0). Cada uno inicia una
búsqueda libre dentro de la caja D/b. No supone que un solo nodo clasifique familia.
Además elige el mejor nodo de **cada uno de los cuatro bordes** y lo refina con su
coordenada fija. Los bordes se ejecutan incluso si alguno ya aparece en los arranques;
un D fijado puede dar bordes repetidos o de longitud cero. q0 se vuelve a perfilar
en cada evaluación, por lo que sus propias fronteras también se respetan.

Normaliza u=(D−Dmin)/(Dmax−Dmin), v=(b−bmin)/(bmax−bmin), dentro de [0,1]².
Si D está fijado, u=0 y no se mueve. Esto hace que las tolerancias de parámetros
no dependan de elegir días o meses como unidad de tiempo.

Cada búsqueda empieza con paso h=1/4 y evalúa el vecindario de desplazamientos
(−h,0,+h) en cada coordenada libre (ocho direcciones más el punto actual). Proyecta
cada candidato a la caja y elimina repeticiones. El orden de evaluación y de
empates es determinista. Selecciona el menor candidato por (L,b,D,q0), con
coordenadas como desempate final, sin semilla aleatoria.

Una mejora solo se acepta si L_actual−L_candidato > loss_atol +
loss_rtol*|L_actual|. `loss_atol`/`loss_rtol` son explícitos, finitos y no negativos.
Tras una mejora intenta hasta ocho extrapolaciones de patrón en la dirección del
movimiento, duplicando el desplazamiento y proyectando a la caja. Cada una debe
superar el mismo umbral de esa iteración; de otro modo termina la extrapolación.
No acepta una extrapolación que empeore L.

Si no hay mejora suficiente, divide h por dos. La parada requiere un vecindario
completo sin mejora suficiente y **h≤parameter_atol**, donde parameter_atol es
finito en (0,1/4], en coordenadas normalizadas. Si aún hay mejora suficiente, sigue
buscando incluso cuando h es pequeño. Cada corrida registra h final e iteraciones.
El mínimo refinado no puede empeorar al mejor arranque de malla incluido.

Este es un criterio reproducible de convergencia numérica local a resolución
finita. No garantiza mínimo global, gradiente nulo exacto, error acotado en cada
parámetro o fiabilidad ante cualquier superficie multimodal. Malla, varios
arranques y bordes reducen la dependencia de la inicialización; no son un
certificado. No se presenta un IC o una probabilidad de familia.

## Presupuestos y ausencia de solución ante no convergencia

`max_iter` es entero positivo por corrida (incluye cada vecindario y hasta ocho
extrapolaciones aceptadas/probadas). `max_evaluations` es entero positivo para
puntos D/b nuevos evaluados durante **todo el refinamiento**, compartido entre
arranques y bordes. La malla tiene su propio presupuesto original y su conteo en
grid.grid_evaluations. Una caché racional comparte puntos ya evaluados entre
corridas; reutilizaciones no consumen nuevas evaluaciones.

Todas las corridas solicitadas deben alcanzar su criterio de parada antes de
exponer una solución. Se devuelve `RefinementResult`:

- status=`converged`: solution es `RateTimeSolution`; converged=True.
- status=`evaluation_limit`: solution=None, converged=False. Se agotó el presupuesto
  global; runs contiene solo corridas que terminaron antes del corte.
- status=`iteration_limit`: solution=None, converged=False. Al menos una corrida
  agotó max_iter; conserva sus estados y no promueve otra corrida a solución.

No devuelve la última estimación como solución tras agotar un presupuesto. La
malla y corridas concluidas quedan como diagnóstico explícito, sin fallback a un
modelo de malla. Una entrada inválida conserva errores de validación; el presupuesto
agotado es un resultado numérico diagnosticado, no un éxito o excepción genérica.

## Resultado e identificación

`RateTimeSolution` contiene anchor, reference_rate, q0=`initial_rate`, D=`decline`,
b y loss como Fraction, más `active_constraints`. `rates(times)` conserva las
reglas de predicción de la API anterior: t≥anchor, Dτ≤600, admite extrapolación
sin garantía física, cero válido si q0=0, y rechazo si una tasa positiva se
subdesborda a cero al convertir a float. No hay volúmenes mensuales.

`RefinementRun(region,status,iterations,final_step,candidate)` registra box o el
borde elegido. candidate es ProfilePoint solo si esa corrida convergió; es None
si agotó iteraciones. `RefinementResult` incluye solución o None, grid completo,
runs, refinement_evaluations y diagnostics. No hay estado compartido entre llamadas.

Los límites activos se detectan por igualdad exacta con qmin/qmax, Dmin/Dmax y
bmin/bmax. Un parámetro fijado puede activar ambas fronteras. Diagnostics:

- `local_poll_convergence`: se cumplieron los criterios numéricos locales.
- `constraint_limited`: solución toca una frontera; no afirma identificación interior.
- `zero_rate_unidentified`: q0=0 deja D y b no identificables por las tasas.
- `zero_decline_b_unidentified`: D=0 deja b no identificable.
- `ambiguous_refined_solutions`: hay corridas convergidas cercanas en L y separadas
  en D/b normalizados más que ambiguity_distance, finito explícito en (0,1].
- `grid_flat_b_profile` / `grid_separated_b_alternatives`: avisos de la malla original,
  preservados con su alcance de malla, no pruebas sobre un perfil continuo.
- `no_converged_solution`: fracaso de presupuesto, sin solution.

La cercanía en L usa profile_atol+profile_rtol*|mejor L refinada| de las opciones
originales. Estos umbrales y ambiguity_distance son diagnósticos numéricos,
**no confianza estadística**. La ausencia de avisos no prueba identificación.
Todas las dataclasses son inmutables, pero sus constructores manuales son
contenedores sin validación adicional.

## Referencia independiente y casos

[cases/decline-rate-time-refinement.json](cases/decline-rate-time-refinement.json)
contiene datos sintéticos y constantes de un oráculo numérico independiente.
Se generó usando SciPy ya disponible como herramienta de referencia, **sin añadirlo
como dependencia de paquete o pruebas**: `scipy.optimize.least_squares` ajusta
los tres parámetros físicos q0/D/b, frente a perfilado y búsqueda por patrones
de dos parámetros en la implementación. La versión exacta queda en el fixture.

La referencia usa 27 inicializaciones, producto de fracciones 0.1,0.5,0.9 de cada
intervalo físico, Jacobiano de diferencias de tres puntos, xtol=ftol=gtol=1e−13,
max_nfev=10000. Entre resultados con success elige menor SSE de residuos en tasa
normalizada. Evalúa la curva directamente con log1p/exp para evitar cancelación
cerca de b=0; no usa errores transformados. Es una comparación numérica de métodos
independientes, no certificación global o bitwise. El test solo lee las constantes;
no importa SciPy/Numpy, ni genera expectativas llamando al módulo probado.

Cinco casos: óptimo exacto fuera de malla q0=12,D=0.22,b=0.33; perturbación con
ruido; b superior activo; q0 superior activo; D superior activo. Se compara loss
con tolerancia absoluta 2e−10 y parámetros con tolerancias declaradas en test
(hasta 3e−4 en q0/b y 3e−5 en D), coherentes con resolución numérica. El caso con
ruido tiene q0≈12.0571306343,D≈0.2298511266,b≈0.3845391642 y
L≈0.00033711283136506. El caso exacto además se comprueba contra sus parámetros
analíticos y reduce L de la malla más de un millón de veces.

Pruebas cubren no convergencia, todas las fronteras, q0/D fijados, cero/constante,
ambigüedad, límites numéricos, datos dispersos, null, unidades y permutación. El
oráculo no usa datos o código de proveedor. No se oculta la tolerancia de sus
resultados ni se confunde con precisión o incertidumbre estadística de datos reales.

## Límites y entrega

Se conservan errores de datos y dominio del módulo anterior. Añade ValueError
`invalid_starts`, `invalid_budget`, `invalid_refinement_tolerance`. Valida opciones
de refinamiento antes de malla/datos. No modifica entradas, no hay resultados
parciales tras error; los resultados no convergidos están diferenciados como se
explica arriba. El coste de fracciones, malla, caché y múltiples corridas puede
ser alto; los presupuestos son explícitos y no se reintentan automáticamente.

No se incluyen pesos variables, b>1, restricciones acopladas adicionales, cambios
de régimen o formatos heredados. No se han corroborado requisitos concretos de
esas clases a partir del resumen agregado; no se declaran migrados. La estimación
local refinada utilizable en este dominio no se bloquea por exigir una prueba
matemática global o un IC que este contrato no promete.

El PR registra SHA exacto y suite completa separada en fuente y contra wheel
instalada en venv limpio. La suite instalada se ejecuta con Python -I, copias
portables de tests/specs y cwd fuera del checkout; confirma importación desde
site-packages sin código fuente en sys.path. No verificado contra evaluador
proveedor, otras versiones Python o sistemas operativos. Sin merge ni reruns.
