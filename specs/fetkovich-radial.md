# Contrato público radial transitorio verificado

`petro_methods._kernels.pvt.fetkovich_radial` ofrece un único acceso a la tasa instantánea
para **0.01 <= t_D <= 1e6**, conservando las dos API anteriores sin cambios.
La selección en t_D=1 es exclusivamente numérica: ambas bandas resuelven el mismo
problema de presión de fondo impuesta, pozo de radio finito y exterior infinito.
No clasifica un régimen físico ni detecta cuándo un campo satisface sus supuestos.

## API

```python
from petro_methods._kernels.pvt.fetkovich_radial import radial_rate, physical_rate
from petro_methods._kernels.pvt.fetkovich_transient import RadialScales

assert abs(radial_rate(.01).q_d - 6.12891178495204) < 1e-8
assert abs(radial_rate(1).q_d - .98377094169422) < 1e-8
scales = RadialScales(
    permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=.001,
    porosity=.2, total_compressibility_per_pa=1e-9, well_radius_m=.1,
    initial_pressure_pa=2e7, flowing_pressure_pa=1e7,
    formation_volume_factor=1.2,
    context='homogeneous_single_phase_constant_pwf_infinite',
)
state = physical_rate(scales, .25*scales.time_scale_s)
```

- `radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000)` devuelve
  el `RadialRate` público previo, sin alterar campos ni unidades.
- `physical_rate(scales, elapsed_s, *, relative_tolerance=1e-8,
  max_evaluations=20000)` devuelve el `PhysicalRate` previo. Exige un
  `RadialScales` validado y tiempo positivo en segundos, convertido al mismo
  dominio adimensional. No extrapola ni recorta tiempos al borde admitido.

Para t_D<1 se delega a `early_radial_rate`; para t_D>=1 a `radial_rate` de la
interfaz anterior. En la igualdad se elige esta última de forma determinista.
No se mezcla ni se ajusta el valor para forzar continuidad. Los controles
numéricos se transmiten sin cambios. Se preservan estimación de error de
**cuadratura solamente**, presupuesto global, fallos sin resultado parcial y
los tipos exactos int/float finitos (sin bool ni subclases).

Tolerancia 1e-10–1e-4, presupuesto entero 64–100000. `TransientError.code`
conserva invalid_number, outside_time_domain, invalid_tolerance, invalid_budget,
quadrature_not_converged, bessel_not_converged, positive_required, numeric_range;
invalid_scales identifica un objeto físico incompatible. Argumentos ausentes o
no reconocidos producen TypeError. No se amplían dominios de las API previas.

## Modelo y unidades conservados

La definición es la del gradiente radial normalizado en r_D=1, para líquido
homogéneo ligeramente compresible con k, mu, c_t y B constantes:

```
qbar_D(s) = K1(sqrt(s))/(sqrt(s)*K0(sqrt(s)))
t_D = k*t/(phi*mu*c_t*r_w²)
q_surface_m3_s = 2*pi*k*h*(p_i-p_wf)/(mu*B) * q_D
```

Se reutilizan exactamente las escalas SI y los requisitos de presión absoluta,
contexto y drawdown linealizado de la interfaz previa. No se infieren PVT,
radios o presiones. El cambio de evaluador no cambia esta normalización radial.

Las derivaciones, fuentes primarias públicas (SPE4629, Van Everdingen–Hurst y
DLMF), oráculos de inversión de Laplace, controles de Bessel/colas y límites de
precisión están documentados en las fichas de
[la banda temprana](fetkovich-early-radial.md) y
[la banda desde t_D=1](fetkovich-transient.md). Esta composición no incorpora
nuevas aproximaciones físicas ni un nuevo núcleo de integración.

## Empalme, conservación y aceptación reproducible

Las pruebas usan los oráculos sintéticos independientes ya incorporados por
ambas bandas. La interfaz unificada se coteja con los anclajes de inversión de
Laplace de la banda temprana y todos los puntos de la otra banda, incluidos
ambos extremos globales. Tolerancia de aceptación de tasa 1e-8 relativa.

El empalme se verifica en los vecinos float de 1 y en 1±h, h=1e-3,1e-4,1e-5:
se compara contra ambos evaluadores, se verifica diferencia decreciente y
consistencia de pendientes laterales. En los vecinos float, con tol=1e-10, se
exige diferencia absoluta menor de 1e-10. Es evidencia numérica, no una cota
rigurosa uniforme ni prueba de precisión física en un yacimiento.

No hay una nueva API de medias. La única media disponible sigue siendo
`fetkovich_transient.interval_mean`, **1<=start<stop<=1e6**. Se prueba conservación
de volumen en [1,10]: media por duración frente a partición [1,2]+[2,10], y frente
a Simpson de 256 subintervalos aplicado a la tasa instantánea unificada. La
comparación de la integral admite error relativo 1e-8. En SI, multiplicar esa
integral por `time_scale_s*surface_rate_scale_m3_s` produce m3 de superficie.
Este control no convierte la cuadratura de prueba en API de acumulados.

Se rechazan medias tempranas o cruzando 1 desde abajo, porque su extremo inferior
queda fuera del contrato anterior. No se suman silenciosamente medias de bandas
ni se integra desde cero. El escalado físico de ambas bandas se comprueba frente
a las API originales y las expresiones SI, variando k, drawdown, B y r_w a t_D
fijo. Se prueban además tiempos extremos y errores transmitidos por ambas ramas.

La validación de distribución instala wheel --no-deps en venv limpio y ejecuta
la suite con Python -I y tests/fixtures copiados fuera del checkout. El PR registra
head exacto, digest y resultados. No se añaden dependencias de prueba o ejecución.

## Suficiencia del contrato y exclusiones

**Sí es suficiente para el contrato acotado de tasa instantánea Fetkovich
transitoria, pozo finito/exterior infinito, en t_D=0.01..1e6**: hay un acceso
público continuo a las dos bandas verificadas y escalado físico común. Esta
conclusión no equivale a cubrir todos los tiempos positivos ni todas las
geometrías de una casilla más amplia. El catálogo debe conservar explícitamente
ese dominio y esos supuestos.

Quedan excluidos 0<t_D<0.01, tasa en cero (singular), acumulado inicial, medias
fuera del dominio previo, radio exterior finito, skin/almacenamiento de pozo,
multifase/PVT variable, superposición de presión, ajuste/selección de régimen,
transición a declinación tardía e influjo Wd. No se atribuye cobertura a otras
implementaciones. No se modifica TODO ni índice.
