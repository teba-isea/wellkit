# Frentes muestreados con reloj de poro en modelo homogéneo SPD

## Cierre del dominio declarado

«Frentes de avance del barrido a tiempos solicitados» queda **completa dentro
del contrato homogéneo probado**: tasas volumétricas constantes en yacimiento,
tensor SPD constante, espesor/porosidad uniformes suministrados, trayectorias
numéricas con captura métrica y posiciones interpoladas a tiempos solicitados.
La composición actual admite m, day y m3/day. No se cambia TODO ni otras APIs.

Un frente aquí es un conjunto de posiciones de partículas identificadas, no un
polígono espacial ni un frente continuo de saturación. No es un modelo multifásico,
heterogéneo, compresible o calibrado para un campo. No calcula reparto ni pesos.
Las líneas y el reparto conservan sus contratos ya aceptados; geometría WGS84
no forma parte de este trabajo. La especificación y el fixture son autónomos y
sintéticos, sin datos ni software externos.

## Derivación del reloj afín

Sean K SPD, `C=K/sqrt(det K)` y `C=A*A^T` con det A=1, como en el modelo de
líneas anisotrópicas. Una coordenada física se escribe `p=o+A*xi` con un único
origen o. Para tasas firmadas q_i, espesor h y porosidad phi constantes:

```
v_metric(xi) = sum_i q_i*(xi-xi_i)/(2*pi*h*phi*|xi-xi_i|²)
v_physical(p) = sum_i q_i*(p-p_i) /
    (2*pi*h*phi*sqrt(det K)*((p-p_i)^T*K^-1*(p-p_i)))
```

La segunda ecuación proviene de Darcy: grad(log(rho))=K^-1*d/rho²; multiplicar
por K produce d/rho², con normalización de caudal sqrt(det K). Como
`|xi-xi_i|²=d_i^T*C^-1*d_i=sqrt(det K)*d_i^T*K^-1*d_i`, se obtiene exactamente:

```
v_physical(o+A*xi) = A*v_metric(xi)
```

La normalización det A=1 conserva área, volumen de poro `h*phi*dArea` y caudales
q_i entre marcos; h/phi no cambian. No basta multiplicar un vector normalizado
por A y tratarlo como velocidad física: se conserva la magnitud q/(2*pi*h*phi*r)
y se transforma el vector completo.

Si una trayectoria exacta satisface `dxi/dt=v_metric`, entonces
`dp/dt=A*dxi/dt=v_physical`, con **el mismo t**. En esa trayectoria:

```
ds_metric = |v_metric|*dt
ds_physical = |A*v_metric|*dt
integral ds_metric/|v_metric| = integral ds_physical/|v_physical|
```

No se afirma que A conserve longitudes ni normas de velocidad. En una polilínea
aproximada de tangente métrica unitaria T, la cuadratura física sería
`integral |A*T|*ds_metric/|A*v_metric|`; la métrica integra
`ds_metric/|v_metric|`. Coinciden cuando T es paralela al campo y convergen a la
misma solución al refinar una trayectoria convergente. La implementación conserva
el reloj métrico de la aproximación numérica, con ese error geométrico declarado;
no presume igualdad exacta de ambas integrales sobre cada segmento de Euler.

## API compuesta

```python
from math import pi
from petro_methods._kernels.patterns.streamlines import RadialWell
from petro_methods._kernels.patterns.anisotropy import PermeabilityTensor
from petro_methods._kernels.patterns.anisotropic_fronts import anisotropic_fronts

result = anisotropic_fronts(
    [RadialWell("I", 0, 0, 10*pi), RadialWell("P", 20, 0, -10*pi)],
    [0, 1, 5, 100], tensor=PermeabilityTensor(4, 0, 1, tensor_unit="relative"),
    origin=(0, 0), thickness=10, porosity=.25, coordinate_space="projected",
    length_unit="m", time_unit="day", rate_unit="m3/day", rate_basis="reservoir",
    trace_settings=dict(metric_bounds=(-5, -5, 25, 5), seed_count=2,
                         metric_seed_radius=1, metric_step=2, metric_stop_radius=.5,
                         max_steps=30, cancellation_tolerance=1e-12),
    integration_settings=dict(max_panel_length=.1, max_panels=100000,
                               exclusion_radius=.25, minimum_speed=0,
                               stagnation_tolerance=1e-12, minimum_forward_cosine=.9),
)
assert all(position.point is None for position in result.fronts.fronts[-1].positions)
```

Todos los argumentos nombrados son obligatorios, salvo cancel=None. Se copian
pozos y diccionarios; los resultados y registros son inmutables. Los controles
requieren exactamente las claves del ejemplo, sin claves adicionales ni valores
por defecto implícitos. Se preservan las validaciones de cada API reutilizada.

La tubería usa un único origen físico, el mismo tensor y las mismas tasas en
cada fase. Transforma posiciones de pozos a xi una vez para construir MultiwellModel;
trace_anisotropic usa la misma transformación para trazar. h y phi son explícitos,
h>0, 0<phi<=1, sin bool/no finitos; tasas firmadas en condiciones de yacimiento,
con al menos un inyector positivo. Cada pozo conserva una identidad única.

El dominio común de unidades implementado es **m, day, m3/day**. Otras unidades
se rechazan, incluso si una API individual las admite. No se relabelan ft3/day
como m3/day para sortear la validación del trazador. El llamador puede convertir
sus datos a este dominio antes de llamar; las conversiones no son ocultas.
coordinate_space exige projected, rate_basis exige reservoir. La API no puede
detectar una tasa de superficie o lat/lon mal etiquetadas: el llamador garantiza
procedencia, misma revisión, proyección y base volumétrica.

## Fases y salida auditable

1. Validar parámetros físicos, controles y tiempos solicitados, materializando
   solicitudes una sola vez aunque sean un generador. Los tiempos siguen el
   contrato estricto no negativo/creciente de fronts_at_times.
2. Trazar con trace_anisotropic. Semilla, paso, captura y rectángulo están en xi.
   Sus imágenes físicas son elipses/pasos variables/paralelogramos. No se atribuye
   captura circular física ni una frontera impermeable del campo.
3. Temporizar **las líneas métricas** con time_streamline y MultiwellModel métrico.
   No se entrega una línea física anisotrópica al modelo isotrópico de tiempos.
   Exclusion_radius y max_panel_length son longitudes métricas; minimum_speed
   es norma de velocidad métrica en m/day, no norma física. Se conservan chequeos
   de exclusiones sobre segmentos, estancamiento, orientación y cota de velocidad
   entre nodos, además del límite de paneles. Conviene exclusión menor que el radio
   de captura para evitar discrepancias flotantes en el extremo. No se ajusta sola.
4. Mapear cada muestra conocida a o+A*xi, manteniendo el tiempo **exactamente**
   como float, no recalculándolo por distancia física. Se preserva clasificación
   de llegada, terminación e información incompleta del adaptador de tiempos.
5. Llamar fronts_at_times sobre las muestras físicas con las mismas unidades.
   Una transformación afín conmuta con interpolación lineal, por lo que mapear
   una posición interpolada métrica da la misma posición física salvo redondeo.

AnisotropicFrontResult contiene trace (ambas representaciones de líneas),
metric_model (incluidos q/h/phi/unidades), timed_lines y fronts. Cada
AnisotropicTimedLine conserva source_id, seed_index, metric_timing y physical_path.
metric_timing entrega distancia métrica, paneles y reloj; physical_path tiene
TimedPoint físicos, target_id y end_kind. No se etiqueta distancia métrica como
longitud física. Identidades de paths se generan como
`len(source_id):source_id:seed_index`, sin colisiones por delimitadores del nombre;
los campos source_id/seed_index siguen disponibles sin analizar esa cadena.

Todas las semillas usan t=0 en su posición inicial: partículas liberadas en el
mismo origen temporal relativo. No es el tiempo de inyección desde un centro
singular ni una fecha calendario. Tiempos acumulados positivos deben crecer
estrictamente; errores de cuadratura o estancamiento fallan sin salida parcial.
No se inventan tiempos para líneas que no se pueden temporizar con seguridad.

Después del último tiempo de una trayectoria, fronts devuelve posición None
con after_arrival/after_termination/beyond_data. Antes del inicio también es None;
no hay extrapolación ni congelamiento del extremo. Cancelación devuelve solo
el prefijo generado, marcado incomplete por el adaptador y auditable en trace.
No se fabrican trayectorias para semillas que no se generaron.

## Trayectorias con huecos

`map_timed_paths(metric_paths,*,tensor,origin)` es también público. Acepta TimedPath
ya temporizados; convierte posiciones conocidas y conserva None, tiempos,
identidades, destino y condición final. No salta huecos ni inventa tiempos. Es
una operación geométrica: no demuestra que tiempos externos procedan de Darcy.
Esa procedencia debe justificarla el llamador; anisotropic_fronts la construye
mediante la composición física descrita.

La salida puede pasarse a fronts_at_times con unidades/origen temporal comunes.
Una muestra faltante bloquea ambos intervalos adyacentes, como antes. Las llegadas
y terminaciones conocidas requieren extremo final conocido. Se prueban huecos,
un inicio posterior a t=0, terminación y llegada sin extrapolación. La tubería
que traza por sí misma no crea huecos: si integrar falla, no los oculta con None.

## Oráculos y convergencia

Fixture sintético `specs/cases/pattern-anisotropic-fronts.json`: K=diag(4,1),
A=diag(sqrt(2),1/sqrt(2)), fuente física 0 y sumidero en x=20, tasas ±10*pi,
h=10 y phi=.25. En métrica, L=20/sqrt(2), k=q/(2*pi*h*phi)=2. Para a=1 y
b=L-.5, la llegada se compara contra la primitiva independiente:

```
1/v_metric = x*(L-x)/(k*L)
T(a,b) = [L*x²/2-x³/3]_a^b/(k*L)
```

El oráculo usa Decimal con 60 dígitos y L=sqrt(200), sin integrar numéricamente
el campo del código. Se invierte esa primitiva por bisección de alta precisión
para comprobar posiciones físicas interiores en días 1 y 5 (error de interpolación
<.003 m). Semilla física sqrt(2), captura física `20-.5*sqrt(2)`. Otra línea sale
por borde: se temporiza como terminated, no llegada. Después de ambas, None.

Isotropía K=cI reproduce **exactamente** la composición directa de las APIs
previas, incluidos tiempos, muestras y frentes. Un tensor rotado
`[[2.5,1.5],[1.5,2.5]]` con origen (100,-200) se contrasta con un par colineal
métrico de L=10 y primitiva racional independiente. Se verifica además
`A*v_metric=v_physical` en puntos fuera de ese eje usando el campo físico de Darcy,
sin comparar normas como si fueran iguales.

Sobre el semicírculo métrico R=5, de theta=pi-.3 a .3, el tiempo exacto es
`25*cos(.3)` días. Se transforma a la elipse física y se integra independientemente
`ds_physical/|v_physical|` en el parámetro theta mediante Simpson de 2048 paneles:
coincide con ese oráculo con tolerancia 1e-10 días. La temporización métrica de
polilíneas de 8/16/32/64 segmentos, luego mapeadas, reduce el error cerca de cuatro
veces por refinamiento; error final <.005 días. Los tiempos de cada muestra se
conservan exactamente al mapear. Esto contrasta el reloj continuo y la convergencia
discreta, sin prometer exactitud de una polilínea finita fuera de alineación.

Se prueban además cancelación, unidades incompatibles, origen compartido,
parámetros no físicos, controles incompletos y tiempos no crecientes. Tolerancias
analíticas de eje: 1e-11 días; campos, mapeo e interpolación afín: 1e-12; las
escalas de convergencia citadas corresponden solo a los casos analíticos.

## Errores y límites

AnisotropicFrontError(ValueError) expone códigos invalid_tensor, invalid_settings,
invalid_well, invalid_path, no_injector e incompatible_pipeline_units. Las
validaciones reutilizadas conservan AnisotropyError, StreamlineError,
MultiwellTimeError y FrontError con sus códigos públicos. Omitir parámetros
obligatorios produce TypeError. No se reintenta con tolerancias más permisivas.

Se deben refinar por separado trazado Euler, cuadratura Simpson y muestras para
interpolación temporal. La transformación puede amplificar errores físicos por
su condicionamiento. No se demuestra precisión global cerca de separatrices o
estancamientos, ni para tensores casi singulares. Se conservan límites float,
exclusiones y garantías numéricas de los módulos previos. El resultado no es un
frente continuo exacto, un frente multifásico ni evidencia de campo o paridad externa.

La distribución se valida instalando el wheel sin dependencias en venv nuevo,
copiando suite/fixtures fuera del checkout y ejecutando Python `-I`. Tras instalar
el paquete, ejecutar `python -m unittest discover -s tests`.
