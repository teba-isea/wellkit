# Fetkovich: flujo radial transitorio a presión de fondo constante

## Estado y fuentes primarias

Entrega **parcial** de «Fetkovich en régimen transitorio». Se implementa el
dominio verificable de pozo de radio finito, reservorio exterior infinito,
presión de fondo constante y **1 <= t_D <= 10^6**. No se completa la familia
de reservorios exteriores finitos ni el intervalo inicial 0<t_D<1. TODO.md
y el módulo tardío permanecen intactos. No hay ajuste ni inferencia de régimen.

Fuente principal: M.J. Fetkovich, *Decline Curve Analysis Using Type Curves*,
SPE 4629, JPT junio de 1980, pp. 1065–1077,
[original completo TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P648_17A/P648_17A_Lectures/20170412_P648_17A_Lec_18_SPE_004629_PA_%5BPDF%5D.pdf).
Se inspeccionaron las Ecs. 6–8 y Figs. 2–4, PDF pp. 2–4 (JPT 1066–1068):
normalización radial y distinción entre soluciones infinitas y finitas. No se
digitalizan sus curvas ni se copian datos de campo.

Fundamento matemático primario adicional: A.F. van Everdingen y W. Hurst,
*The Application of the Laplace Transformation to Flow Problems in Reservoirs*,
1949, T.P. 2732, [original completo TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf),
pp. 313–314 (PDF 9–10), Ecs. VI-25–28: condición de presión constante y
transformada del gradiente radial. Se leyó la ecuación y se inspeccionaron sus
imágenes; no se usa una tabla de influjo como si fuese tasa instantánea.
Las series propias de Bessel siguen las identidades matemáticas
[NIST DLMF 10.2.2](https://dlmf.nist.gov/10.2.E2) y
[10.8.2](https://dlmf.nist.gov/10.8.E2), sin copiar implementaciones.

## Problema físico y normalización

Medio radial homogéneo, isótropo, monofásico y ligeramente compresible, con k,
mu, c_t y B constantes, espesor h y radio de pozo r_w positivos. Sin daño,
almacenamiento de pozo, fractura, gravedad ni variación de presión de fondo.
La presión inicial es uniforme p_i y al tiempo cero se impone p_wf<p_i.

Con r_D=r/r_w, t_D=k*t/(phi*mu*c_t*r_w²) y
u=(p_i-p)/(p_i-p_wf), el problema es

```text
u_t = (r_D*u_r)_r / r_D,             r_D>1
u(r_D,0)=0, u(1,t_D)=1, u(infinity,t_D)=0
q_D(t_D) = -u_r(1,t_D)
```

Es flujo hacia un **círculo de radio finito** r_D=1, no una fuente lineal en
r_D=0. El dominio infinito es exterior; no significa radio de pozo nulo.
La solución no contiene un radio de drenaje finito ni su frontera cerrada o
mantenida a presión. Tampoco calcula cuándo una frontera real sería sentida.

Las variables son las **radiales q_D/t_D** de Fetkovich, no las variables de
declinación q_Dd=q/q_i y t_Dd=D_i*t del tardío. En SI:

```text
tau_s = phi*mu*c_t*r_w²/k
Qscale_surface_m3_s = 2*pi*k*h*(p_i-p_wf)/(mu*B)
t_D = elapsed_s/tau_s
q_surface_m3_s = Qscale_surface_m3_s * q_D
```

Estas escalas derivan directamente de difusión y Darcy. El artículo imprime
constantes de campo redondeadas 0.00634 y 141.3 en sus Ecs. 7 y 6. La API usa
SI y 2*pi, sin ajustar constantes para forzar coincidencia bitwise con esos
redondeos. Las etiquetas y la condición de presión son obligatorias en el
contrato; no se infiere PVT, k, radios o reservas desde una curva.

No se importa, evalúa o identifica ninguna API de acuífero Wd. El resultado es
el gradiente/flujo de **este** problema con presión impuesta, no presión de
respuesta a caudal impuesto, ni una conversión automática desde influjo acuífero.

## Solución y método numérico

La transformada de la caída normalizada es
K0(r_D*sqrt(s))/(s*K0(sqrt(s))). Su gradiente en el pozo da directamente

```text
Laplace[q_D](s) = K1(sqrt(s))/(sqrt(s)*K0(sqrt(s)))
q_D(t_D) = 4/pi² * integral_0^infinity
             exp(-u²*t_D) / (u*(J0(u)²+Y0(u)²)) du
```

El módulo integra esta representación espectral, sin invertir una presión
line-source ni hacer recíproca una función Ei. El oráculo usa, en cambio,
inversión de Laplace de alta precisión: no comparte esta cuadratura o las series
de Bessel del módulo.

Se cambia u=exp(v), para eliminar la singularidad logarítmica del integrando.
La cuadratura cubre -24 <= v <= log(sqrt(45/t_D)). La cola inferior se aproxima
analíticamente mediante J0≈1, Y0≈2/pi*(log(u/2)+gamma):

```text
cola = 2/pi * atan(pi/(2*(24+log(2)-gamma)))
```

En el dominio admitido, t_D*exp(-48)<=1.43e-15; los términos de Bessel omitidos
allí son de orden exp(-48). La cola superior empieza con exp(-45). Son cortes
numéricos explícitos, **no fronteras espaciales**. El cotejo independiente usa
otros cortes y otra implementación de Bessel. No se promete una cota rigurosa
total para todos los reales del dominio.

J0 y Y0 se evalúan por sus series de potencias y números armónicos (u<=sqrt(45)).
Simpson adaptativo empieza con 16 paneles y subdivide con un presupuesto global.
El resultado incluye una estimación de error de **cuadratura solamente**; no es
una cota total de series, colas o redondeo. Si no se cumple el criterio antes
del límite de evaluaciones o profundidad, falla sin devolver una tasa parcial.

## API y tiempos

La API pública es `petro_methods.reservoir.radial_rate` y
`petro_methods.reservoir.radial_mean_rate`. El núcleo `fetkovich_transient`
implementa el siguiente contrato para tiempos adimensionales a partir de 1.

- `radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000)` devuelve
  `RadialRate(t_d,q_d,quadrature_error_estimate,evaluations)` inmutable.
- `interval_mean(start_t_d,stop_t_d,...)` devuelve `IntervalMean` con la tasa
  adimensional **media**, no instantánea, en un intervalo positivo. Ambos
  extremos deben pertenecer a [1,10^6]. Integra el factor
  exp(-start*u²)*(-expm1(-width*u²))/(width*u²), evitando restar acumulados.
- Tiempo cero es el salto de presión idealizado: la tasa instantánea diverge
  como 1/sqrt(pi*t_D). No se entrega q_D(0)=1, cero o un epsilon inventado.
  La media inicial [0,t_D] es finita pero no se implementa en este contrato.
- La aproximación logarítmica grande 2/(log(4*t_D)-gamma) se usa solo como
  contraste asintótico. No sustituye a la solución de radio finito: a t_D=1
  difiere por más de un factor dos; aun a 10^6 su error relativo es ≈0.85%.
  No se confunde con la solución de presión a caudal constante.

`relative_tolerance` en [1e-10,1e-4] es un control numérico, no incertidumbre
física. `max_evaluations` entero en [64,100000]. Números int/float Python
exactos y finitos; bool, subclases, textos, NaN y ausencia se rechazan.

### Escalado físico hacia delante

`RadialScales` recibe todos sus parámetros por nombre. Las unidades son k en m²,
h y r_w en m, mu en Pa*s, phi como fracción, c_t en Pa^-1, presiones absolutas
en Pa y B en volumen de yacimiento por volumen de superficie. Todos los valores
son positivos, phi<=1 y p_i>p_wf. El modelo supone medio infinito homogéneo,
una fase y pwf constante. La envolvente adicional
c_t*(p_i-p_wf)<=0.1 es una decisión conservadora de este contrato linealizado,
no un dominio empírico universal atribuido al artículo.

Expone `time_scale_s` y `surface_rate_scale_m3_s`. Para la tasa física se usa
`petro_methods.reservoir.radial_surface_rate(elapsed_s, scales=scales)`.
`PhysicalRate` conserva tiempo, resultado adimensional y tasa de superficie
m³/s. La evaluación unificada admite tiempos físicos que den t_D en [0.01,10^6].
No hay fecha de transición, ajuste, superposición de presión, conversión
implícita de bbl/d o una inversión para obtener k o PVT.

```python
from petro_methods.reservoir import RadialScales, radial_mean_rate, radial_rate, radial_surface_rate
print(radial_rate(1).q_d)             # 0.98377094169...
print(radial_mean_rate(1, 2).mean_q_d)  # 0.87710695956...
scales = RadialScales(
    permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=.001,
    porosity=.2, total_compressibility_per_pa=1e-9, well_radius_m=.1,
    initial_pressure_pa=2e7, flowing_pressure_pa=1e7,
    formation_volume_factor=1.2,
)
state = radial_surface_rate(100*scales.time_scale_s, scales=scales)
assert abs(state.radial.q_d-.3455600042869674) < 1e-8
print(scales.time_scale_s, state.surface_rate_m3_s)
```

## Aceptación, oráculos y límites

[Fixture sintético](cases/fetkovich-transient.json) contiene nueve tiempos,
cuatro intervalos y verificaciones PDE. Los valores de tasa provienen de
inversión independiente de K1/(sqrt(s)*K0) con mpmath, 80 dígitos y grados
Stehfest 80/96; para medias se invierte la antiderivada del flujo y se restan
extremos a alta precisión. Esto es un oráculo matemático, no una llamada a Wd.
No se requiere mpmath en el paquete ni en las pruebas.

Un segundo oráculo resuelve u_t=exp(-2x)*u_xx, x=log(r_D), con diferencias
finitas, presión interior unitaria y borde exterior lejano a caída cero.
Mallas 600/1200/2400, r_D exterior 100/200, tiempos 1/10/100: el flujo converge
al resultado infinito (error absoluto menor de 1e-7 en la malla más fina).
El borde lejano es **solo truncación del oráculo**, no una rama finita de
reservorio implementada. La API no sustituye un reservorio cerrado por este
borde. La malla, scipy y mpmath se usan solo para generar referencias externas.

También se contrastan 49 puntos logarítmicos con cuadratura scipy/Bessel
independientes y cortes -30/exp(-65), más exigentes que los de producción.
Las pruebas instaladas verifican referencias literales, refinamiento, aditividad
de medias, intervalo vecino de un float, escalas físicas, monotonía, fallos de
presupuesto, datos inválidos y separación del tiempo inicial/line-source.
El error relativo de aceptación contra referencias es 1e-8; no es una cota
uniforme demostrada ni validación experimental.

`TransientError(ValueError).code`: `invalid_number`, `positive_required`,
`outside_time_domain`, `numeric_range`, `invalid_tolerance`, `invalid_budget`,
`quadrature_not_converged`, `bessel_not_converged`, `invalid_interval`,
`invalid_porosity`, `positive_drawdown_required`,
`outside_linearized_drawdown`. No hay resultados parciales en fallos.

La casilla amplia permanece parcial: no se entregan 0<t_D<1, promedio inicial,
frontera exterior finita, daño/almacenamiento de pozo, PVT variable/multifase,
radios variables, ajuste de datos, transición ni unión al tardío. El límite
radial infinito no produce BDF por sí mismo. No se verifica campo o paridad
con otro evaluador. La entrega usa wheel instalada sin dependencias, tests y
fixtures copiados fuera del checkout y Python -I; SHA/hash y resultados en el
PR de entrega, sin una ruta de workspace requerida.
