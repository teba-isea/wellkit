# Radial transitorio temprano: umbral positivo verificado

## Alcance

Interfaz separada `petro_methods._kernels.pvt.fetkovich_early_radial` para la tasa
instantánea en **0.01 <= t_D <= 1**. No cambia #83, su API, rechazos ni dominio
1<=t_D<=1e6. Las dos interfaces se cotejan en t_D=1; no hay selector automático.
No se afirma cobertura de todos los tiempos positivos: **0<t_D<0.01 queda abierto**.

Se conserva el problema físico de [#83](fetkovich-transient.md): presión de fondo
constante después de un salto, radio de pozo finito r_D=1 y exterior infinito,
fluido monofásico homogéneo ligeramente compresible, sin skin/almacenamiento de
pozo ni PVT variable. La interfaz no identifica el régimen de un campo.

Fuentes primarias consultadas:

- [Fetkovich, SPE4629](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P648_17A/P648_17A_Lectures/20170412_P648_17A_Lec_18_SPE_004629_PA_%5BPDF%5D.pdf),
  JPT1980, Eqs6–8: normalización radial y presión impuesta.
- [Van Everdingen–Hurst1949, TP2732](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf),
  EqsVI25–28, pp313–314: transformada del gradiente para presión constante.
- [DLMF10.2.2](https://dlmf.nist.gov/10.2.E2),
  [10.8.2](https://dlmf.nist.gov/10.8.E2): series de J0/Y0;
  [10.40.2](https://dlmf.nist.gov/10.40.E2): expansión de K para argumento grande.

No se digitalizan curvas ni se usan datos medidos, privados o de proveedor.

## Solución y singularidad

Se evalúa el mismo flujo de #83, no la recíproca de una presión line-source:

```
qbar_D(s) = K1(sqrt(s))/(sqrt(s)*K0(sqrt(s)))
q_D(t) = 4/pi² integral_0^infinity exp(-t*u²)/(u*(J0²+Y0²)) du
```

Dividir las expansiones de K1/K0 y aplicar la inversa de potencias de s da
`q_D(t) ~ 1/sqrt(pi*t) + 1/2 - sqrt(t)/(4*sqrt(pi)) + t/8 + O(t^1.5)`.
Es una derivación matemática, no un ajuste. El flujo ideal diverge al acercarse
a cero. La expansión se usa solo para contraste, nunca como sustitución numérica
o permiso para evaluar debajo del umbral. En t=.01 el error de los cuatro
primeros términos es aproximadamente 2.11e-5 relativo; el término principal solo
no tiene esa precisión. No se devuelve una tasa inicial finita inventada.

## Núcleo y presupuesto numérico

Se integra con u=exp(v), v entre −24 y log(sqrt(45/t)). La cola inferior usa el
mismo término analítico de #83, con J0≈1 e Y0≈2/pi*(log(u/2)+gamma).
Aquí t*exp(−48)<=1.43e-21 y u²<=1.43e-21 en esa cola. La cola superior se
trunca con exp(−45). Ambas son cortes numéricos, no fronteras espaciales.

El intervalo temprano lleva u hasta sqrt(4500)<68, donde sumar las series en
binary64 pierde dígitos por cancelación. Por eso se suman con **Decimal80**,
constantes pi/gamma de más de 60 dígitos y contexto local fijo independiente del
contexto Decimal del llamador. Los términos dominantes son del orden de exp(68)
(menos de 10^30); quedan amplios dígitos de guarda antes de convertir J/Y a float.
La suma termina con `abs(term)*(1+harmonic)<1e-65` después de 40 términos, o falla
al llegar a 400. Esto y el límite u<68 motivan un umbral conservador explícito;
no se amplía por coincidencias aisladas fuera del dominio.

Simpson adaptativo inicia con 16 paneles, subdivide hasta profundidad24 y usa
presupuesto global de evaluaciones. `relative_tolerance` acepta 1e-10–1e-4;
es control numérico, no incertidumbre física. El objetivo absoluto total de
paneles es tol/10 antes del factor 4/pi². En este dominio q_D>=0.98, de modo
que es conservador respecto al control relativo solicitado.

El resultado informa **solo estimación del error de cuadratura**. Las series,
colas y redondeo no están incluidas en ese campo; no se afirma una cota rigurosa
uniforme. La aceptación se basa además en el oráculo independiente indicado abajo.
Si se agota el presupuesto, falla sin tasa parcial.

## API y unidades

```
early_radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000)
reservoir.radial_surface_rate(elapsed_s, *, scales, relative_tolerance=1e-8,
                              max_evaluations=20000)
```

La primera devuelve el `RadialRate` inmutable de #83: t_D, q_D adimensional,
estimación de cuadratura y evaluaciones. La segunda exige `RadialScales` público
ya validado por #83 y devuelve su `PhysicalRate`. Reutiliza las escalas existentes:

```
tau_s = phi*mu*c_t*r_w²/k
t_D = elapsed_s/tau_s
q_surface_m3_s = 2*pi*k*h*(p_i-p_wf)/(mu*B) * q_D
```

La entrada pública `petro_methods.reservoir.radial_surface_rate` elige este núcleo
para t_D<1. Los parámetros físicos y el dominio de presión son los de #83; no se infiere PVT ni una
fecha de transición. Se verifica por separado escala de permeabilidad, espesor,
drawdown, B y radio manteniendo el mismo tiempo adimensional. No hay conversión
implícita de bbl/d, presión manométrica o unidades de campo.

Tipos int/float Python exactos y finitos; bool y subclases no se aceptan. El
presupuesto es un entero 64–100000. Errores `TransientError.code` existentes:
invalid_number, outside_time_domain, invalid_tolerance, invalid_budget,
quadrature_not_converged, bessel_not_converged, positive_required, numeric_range;
se añade invalid_scales para un objeto físico incompatible.

```python
from petro_methods._kernels.pvt.fetkovich_early_radial import early_radial_rate
assert abs(early_radial_rate(.01).q_d - 6.12891178495) < 1e-8
```

## Aceptación y exclusiones

La fixture sintética separa el oráculo de la implementación: inversión de Laplace
de K1/(sqrt(s)*K0) con mpmath, sin usar el integrador ni las series del módulo.
Almacena controles de convergencia por grado, una malla logarítmica inclusiva,
contraste independiente del módulo J0²+Y0² y de la cola superior mediante scipy.
Se usaron grados Stehfest24/32 (33/44 dígitos de trabajo), y48 (66 dígitos)
en .01/.1/1. En los 13 puntos logarítmicos, la discrepancia24/32 máxima fue
2.40e-12 relativa; los anclajes32/48 difieren menos de 3.27e-16. Contra grado32,
producción con tol=1e-10 difiere menos de 6.73e-15. El módulo de Bessel se cotejó
en 501 puntos hasta u=67.083: error relativo máximo 3.78e-15 frente a scipy.
La contribución de la cola entre exp(−45) y exp(−90) fue menor de 1.35e-20
en esa malla. Son observaciones reproducibles, no cotas para todos los reales.

Las bibliotecas externas se usan solo al generar evidencia, no como dependencias
ni como requisitos de las pruebas instaladas. Los valores son matemáticos
sintéticos, no tablas de producción ni influjo Wd.

Los contrastes asintóticos con tiempos menores del umbral son **solo evidencia
del límite matemático de la transformada**. No son evaluaciones permitidas de la
API y no completan la brecha inicial. La tolerancia de aceptación de tasa es 1e-8
relativa; refinamiento y unión con #83 se cotejan también. Las pruebas incluyen
extremos y vecinos float, tiempos físicos extremos, rechazos y presión/escalado.

Sin tasas medias, acumulado desde cero, Wd, radio exterior finito, superposición,
selector de régimen, ajuste ni acoplamiento con declinación tardía. La casilla
transitoria amplia sigue parcial. No se verifican datos de campo o paridad legacy.
La distribución se prueba instalada --no-deps en venv limpio con Python -I fuera
del checkout; SHA exacto, digest y recuentos se registran en el PR.
