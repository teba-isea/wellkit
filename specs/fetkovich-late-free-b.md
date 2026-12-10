# Fetkovich tardío declarado: ajuste opcional de b con objetivo común

## Alcance estable

El núcleo `petro_methods._kernels.pvt.fetkovich_late_free_b` no modifica
fetkovich_late, Arps, sus exportaciones, TODO o el transitorio. Reutiliza solo
APIs públicas: refine_rate_time y sus resultados de refinamiento Arps para
ajustar; LateBDF para representar, evaluar e integrar la rama tardía.

Extiende el contrato de b fijado de [fetkovich-late](fetkovich-late.md) con
estimación opcional de b dentro de límites explícitos en [0,1]. Es un estimador
numérico del contrato **empirical_arps_bdf**, no una identificación física del
régimen. No se adapta a single_phase_constant_pwf: esa base monofásica exige
b=0 y conserva la API de b fijo. No se infiere permeabilidad, reservas, geometría,
PVT, inicio de producción, transición o régimen desde tasas.

El origen es fijo y suministrado; no se ajusta simultáneamente. La ventana BDF
incluyente [bdf_since,bdf_until] es declarada, no detectada ni seleccionada.
Todo dato debe caer en ella: no se filtran silenciosamente observaciones que
podrían ser transitorias. No se toca el trabajo de régimen transitorio.

Este contrato resuelve el ajuste libre acotado y sus diagnósticos; no acredita
el procedimiento gráfico o inversión física general de Fetkovich. No se modifica
el estado de ninguna casilla. Datos y oráculos sintéticos, sin dependencias nuevas.

## Escalas y residuo común en toda la familia

Con t=(date-origin).days, tasa instantánea de petróleo de superficie en bbl/day,
q_i>0 y D_i>=0 nominal inicial por día:

```
g(D_i,b,t) = exp(-D_i*t)                         b=0
            (1+b*D_i*t)^(-1/b)                 0<b<=1
q(t) = q_i*g(D_i,b,t)
L = sum_k ((q_observed_k - q_i*g_k)/q_reference)^2
```

q_reference>0 es una escala de tasa explícita común a todos los datos y b.
El mismo residuo cuadrático de tasa normalizada se usa en b=0, b=1 y valores
interiores. No se comparan SSE de log(tasa) con SSE de tasa elevada a -b para
seleccionar familia: aquellos son los objetivos del ajuste **b fijo** anterior.
No hay pesos por fecha, ajuste de volumen mensual o cambio implícito de ruido.

Para cada D/b, el estimador Arps perfila analíticamente la amplitud:
`a=sum(y_k*g_k)/sum(g_k²)`, y=q_observed/q_reference, q_i=q_reference*a,
recortando a a los límites explícitos de q_i. Una malla finita inicializa el
refinador público por múltiples arranques y bordes. Las coordenadas de búsqueda
D/b se normalizan a la caja declarada; el criterio de parada y presupuesto
son los del refinador público, no un solver nuevo o una garantía global.

q_i es tasa matemática al origen, que puede preceder al BDF; D_i sigue siendo
su declinación nominal inicial, no la declinación local al inicio de la ventana.
Se conservan t_Dd=D_i*t y q_Dd=q/q_i de LateBDF. No se interpretan como t_D/q_D
radiales ni se convierten las escalas ajustadas en propiedades físicas.

## API y controles obligatorios

```python
from datetime import date
from petro_methods.decline import LateFreeB, RatePoint, RefinementControls, fit_late

observations = [(date(2024,1,11), 900), (date(2024,2,1), 700),
                (date(2024,4,1), 450), (date(2024,8,1), 250)]
settings = LateFreeB(
    reference_rate_bbl_day=1000, rate_bounds_bbl_day=(500, 2000),
    decline_bounds_per_day=(0,.04), b_bounds=(0,1),
    controls=RefinementControls(decline_steps=4, b_steps=4, profile_atol=1e-12, profile_rtol=0,
                  starts=3, parameter_atol=1e-6, loss_atol=1e-20, loss_rtol=1e-12,
                  ambiguity_distance=.02, max_iter=3000, max_evaluations=50000),
    b_sensitivity_floor=1e-6, sensitivity_det_floor=1e-8,
)
result = fit_late(
    [RatePoint(at, rate) for at, rate in observations], settings,
    origin=date(2024, 1, 1), bdf_since=date(2024, 1, 11),
    bdf_until=date(2024, 8, 1), basis="empirical_arps_bdf",
)
# Consultar status, identification y diagnostics antes de usar result.model.
```

La entrada pública `petro_methods.decline.fit_late` con `LateFreeB` devuelve
`LateFit`. En el núcleo, todos los argumentos nombrados son obligatorios. Fechas exactamente datetime.date,
sin datetime, unidades implícitas o parser. origin<=bdf_since<=bdf_until.
Se copian y ordenan observaciones sin mutarlas; cada par es (date,tasa positiva).
Al menos cuatro fechas distintas, sin duplicados, ausencias, cero/negativos,
booleanos, textos o no finitos. No hay selección de un subconjunto automático.
Números int/float de Python, sin bool ni subclases, convertidos a float.

Límites finitos, cerrados y ordenados: 0<q_min<=q_max, 0<=D_min<=D_max,
0<=b_min<b_max<=1. Fijar q_i o D_i mediante límites iguales es válido; para b
fijo se usa la API anterior. El solver conserva su dominio de tiempo escalado
D_max*max(t)<=600 y sus límites de malla/presupuesto.

controls exige exactamente las once claves del ejemplo. Las tolerancias y
presupuestos conservan la validación del refinador Arps: malla hasta 500 pasos
en cada eje y 250000 evaluaciones planeadas, starts entre 1 y 20, presupuestos
positivos, parameter_atol normalizada en (0,1/4], loss_atol/rtol no negativos,
ambiguity_distance en (0,1]. No se reintenta con un presupuesto mayor ni se
convierte el mínimo de malla en solución refinada si no hubo convergencia.

b_sensitivity_floor>=0 y sensitivity_det_floor en (0,1) son umbrales explícitos
de diagnóstico, no valores inferidos del ruido ni niveles estadísticos.
Una referencia de tasa que desborda las tasas normalizadas se rechaza.

## Sensibilidades e identificación: límites deliberados

Se evalúa el Jacobiano de q/q_reference respecto de parámetros adimensionales
`theta=(log(q_i/q_reference),log(D_i*1 day),b)` para D_i>0. Los nombres
de las derivadas logarítmicas siguientes son abreviaturas de esas escalas relativas. Con z=D_i*t y x=b*z:

```
d(q/qref)/dlog(q_i) = q/qref
d(q/qref)/dlog(D_i) = -(q/qref)*z/(1+b*z)
d(q/qref)/db = (q/qref)*z²*phi(x)
phi(x) = [log(1+x)-x/(1+x)]/x², phi(0)=1/2
```

Para x<1e-4 se usa la serie continua
`phi=1/2-2*x/3+3*x²/4-4*x³/5+5*x⁴/6-6*x⁵/7`; para el resto log1p.
Es una estabilización aritmética, no un coeficiente físico. Se contrasta contra
diferencias Decimal independientes, incluidos extremos b=0/1. Para tiempo escalado
pequeño, sensibilidad a b es de orden z²: observar poco declive no identifica
bien la curvatura aunque pueda ajustarse una tasa con residual pequeño.

SensitivityDiagnostic contiene filas RateSensitivity por fecha, RMS de cada
columna y determinante de la matriz Gram de columnas normalizadas. Se usa hypot
para normas; un determinante pequeño indica columnas casi dependientes y por
tanto escalas correlacionadas. Se limita a [0,1] por redondeo, no es un certificado
de rango exacto ni inversa de covarianza. Es el Jacobiano sin restricciones local;
si un parámetro está fijado/acotado, sus restricciones activas siguen visibles
separadamente y no se interpreta la matriz como rango estadístico libre.

Flags adicionales:

- weak_b_rate_sensitivity: RMS de la columna b <=b_sensitivity_floor.
- correlated_parameter_sensitivities: determinante <=sensitivity_det_floor.
- b_unresolved_on_declared_grid: el perfil de malla admite varias b al umbral dado.
- profile_or_refinement_ambiguity: perfil plano, alternativas separadas o
  soluciones refinadas distintas con pérdidas cercanas, según el solver público.

Los avisos de malla siguen siendo avisos de malla. No construyen un perfil
continuo completo ni intervalos de confianza. La ausencia de flags se denomina
**not_flagged**, nunca identified/único. Las decisiones dependen de ventana,
referencia, límites, resolución y tolerancias. No se reclama unicidad estadística,
identificabilidad física o mínimo global.

## Resultado, presupuestos y escala nula

LateFreeBFit es inmutable y conserva status, identification, model, refinement,
bdf_until, rate_sse_bbl2_day2, sensitivity y diagnostics. refinement es el
RefinementResult público completo: pérdida normalizada, malla, perfil, restricciones,
corridas, evaluaciones y criterio de parada auditable.

- Sin solución refinada: status iteration_limit/evaluation_limit, identification
  not_evaluated, model/SSE/sensitivity=None. Se conserva la malla diagnóstica.
- Solución con D_i=0: status converged numéricamente, identification
  undefined_time_scale y model/SSE/sensitivity=None. Un candidato constante no
  define t_Dd y no se fabrica una pequeña declinación positiva para crear LateBDF.
- D_i>0: model es LateBDF con el origen fijo y la base empírica. Identification
  weak si hay flags; permite inspección del candidato condicional, no aceptación
  silenciosa de una familia identificada. Si no hay flags es not_flagged.

La SSE de tasa original se recalcula mediante las predicciones de LateBDF,
en (bbl/day)². Debe coincidir con q_reference²*loss salvo redondeo de parámetros
Fraction a float y evaluación pública del modelo. El solver retiene su pérdida
Fraction original; no se sustituye por SSE transformada. Restricciones activas y
avisos del solver se preservan. Si el origen precede al BDF se etiqueta la escala
de tasa como extrapolada a ese origen matemático.

bdf_until limita los datos del ajuste, no modifica LateBDF ni prueba que BDF
continúe fuera de la ventana. Evaluar/proyectar con ese modelo fuera del tramo
ajustado es extrapolación condicional bajo su contrato existente; no es una
predicción de cambio de régimen. No se ajustan origen o ventana junto con b.

## Oráculos y evidencia reproducible

Fixture sintético [JSON](cases/fetkovich-late-free-b.json), tasas independientes
calculadas con Decimal a 80 dígitos: exponencial q_i=1000,D_i=.01,b=0;
armónica q_i=1000,D_i=.01,b=1; interior q_i=1200,D_i=.013,b=.37. Fechas a
10/30/70/130/250/400 días del origen fijo; BDF desde día 10 hasta día 400.
El interior está fuera de los nodos iniciales de D/b. Ningún valor del fixture
se genera mediante el nuevo ajuste ni por datos de campo/proveedor.

Tests de API comprueban parámetros (q_i hasta .003 bbl/day, D_i hasta 2e-7/day,
b hasta 3e-5), SSE <1e-5 (bbl/day)², extremos b=0/1 exactos, residuos en todo el
perfil con el mismo objetivo, composición con Arps y ajuste anterior b fijo,
integrales de LateBDF y sensibilidades contra diferencias Decimal (2e-9 absoluta).

Casos de mala identificación: tasas constantes con candidato D=0 y sin modelo;
cuatro fechas en ventana muy corta con poca curvatura, flag de sensibilidad débil;
tolerancia de perfil deliberadamente amplia con b no resuelta. También se
prueban presupuesto agotado sin solución, invariancia de orden, origen/fechas
trasladados juntos sin cambiar tiempos relativos, cambio común de escala de tasa
por factor 2 (misma pérdida/D/b, q_i doble y SSE cuádruple), ventana, base física,
límites y rango. Son ensayos numéricos, no intervalos de confianza.

LateFreeBError hereda FetkovichError y expone .code. Añade invalid_bounds,
invalid_b_bounds, invalid_bdf_window, outside_declared_bdf_window,
free_b_requires_empirical_bdf, invalid_controls, invalid_identification_threshold,
invalid_observation y numeric_range; conserva validaciones de fechas, tasas,
insufficient_points y duplicate_date. Los ValueError del solver público
conservan su código textual. Parámetros obligatorios omitidos producen TypeError.
Se rechazan resultados/sensibilidades no finitos; pérdidas float muy pequeñas
pueden redondear a cero mientras el refinador conserva Fraction. No hay reparación
silenciosa de datos ni resultados parciales ante errores de contrato.

Validación de distribución: wheel sin dependencias nuevas, venv limpio,
Python -I fuera del checkout y suite/fixtures exportados del SHA probado. Las
pruebas geodésicas opcionales pueden omitirse en el entorno base sin GeographicLib;
no son dependencias de este ajuste. SHA, digest y resultados se registran en el PR.
