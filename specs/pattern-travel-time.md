# Tránsito físico radial de un inyector aislado

## Alcance y estado de casillas

Modelo autónomo para un solo inyector de caudal volumétrico constante **en
condiciones de yacimiento**, en un medio homogéneo, isotrópico e incompresible,
con espesor y porosidad constantes suministrados. Movimiento advectivo radial
hacia afuera de una partícula de fluido en el espacio poroso conectado.

No hay integración multipozo, superposición de tiempos, trayectorias arbitrarias,
anisotropía, presión, movilidad variable, compresibilidad, dispersión, gravedad,
flujo multifásico ni frentes de saturación. No se traduce un volumen de superficie
a condiciones de yacimiento. El caso radial tiene solución analítica, así que no
se introduce un integrador numérico ni se elige una simulación de campo.

Siguen **parciales/abiertas** las casillas «Líneas de corriente de un barrido
productor–inyector», «Frentes de avance del barrido a tiempos solicitados» y
«Factores de reparto productor–inyector a partir del barrido». Tampoco se cierra
«Geometría de patrones: contornos, áreas y distancias» (véase [geometría local WGS84](pattern-geodesic.md)).
Este caso físico valida un subconjunto radial y no completa otra casilla.
Contrato, fixture y pruebas son sintéticos y no requieren software o datos externos.

## Derivación y dimensiones

Sea q>0 el volumen inyectado por tiempo en el yacimiento, h>0 el espesor y
0<phi<=1 la fracción de porosidad conectada y ocupada por el fluido considerado.
Se supone un fluido único incompresible, flujo radial horizontal uniforme en
el espesor y sin fuentes, sumideros o almacenamiento compresible en el anillo.

El área cilíndrica bruta a radio r es `A=2*pi*r*h`. Conservación volumétrica da
el flujo de Darcy (velocidad superficial) `u=q/A`. El área efectiva de paso de
poro del continuo es `phi*A`; la velocidad media de poro es:

```
v_p(r) = u/phi = q/(2*pi*r*h*phi)
dr/dt = v_p(r)
dt = (2*pi*h*phi/q)*r*dr
Delta_t = (pi*h*phi/q)*(r1²-r0²),     0 < r0 <= r1
```

El mismo tiempo se obtiene del almacenamiento advectivo: el volumen de poro del
anillo es `pi*h*phi*(r1²-r0²)`, y su llenado por q tarda ese volumen dividido por q.
No se necesita permeabilidad para esta relación cinemática con q **impuesto**;
no se resuelve la presión requerida para mantenerlo ni se garantiza viabilidad
de inyección en un yacimiento concreto.

Dimensiones, con longitud L y tiempo T:

- q: L³/T; h y r: L; phi: adimensional.
- u y v_p: L/T. Son distintos por el factor phi.
- distancia radial r1-r0: L; tiempo de tránsito: T.

La velocidad no es una dirección normalizada ni una distancia por sí sola.
La velocidad media del intervalo `(r1-r0)/Delta_t` no coincide en general con
la velocidad de poro en ninguno de sus extremos. Tiempo cero en r0 es un origen
relativo, sin afirmar que sea el instante de inicio de la inyección en r=0.
La singularidad r=0 queda excluida; el llamador elige r0 positivo donde el modelo
radial continuo resulte aplicable. No hay radio de pozo ni corrección oculta.

## API y unidades coherentes

Importar de `wellkit.sweep`:

```python
from math import pi
from wellkit.sweep import (
    RadialInjector, radial_travel_time,
)
model = RadialInjector(reservoir_rate=10*pi, thickness=10, porosity=.25,
                       length_unit="m", time_unit="day", rate_unit="m3/day",
                       rate_basis="reservoir")
v = radial_travel_time(model, start_radius=1, end_radius=1)
travel = radial_travel_time(model, start_radius=1, end_radius=3)
assert abs(v.start_pore_speed - 2) < 1e-12
assert abs(travel.elapsed_time - 2) < 1e-12
assert travel.distance == 2
```

`RadialInjector` es inmutable. Todos sus argumentos son nombrados y obligatorios,
sin valores por defecto. reservoir_rate, thickness y porosity son int/float
finitos positivos de Python sin bool, convertidos a float. Porosidad mayor que
1 se rechaza: se exige una fracción, no un porcentaje como 25. Caudal cero o
negativo se rechaza; un sumidero no es este modelo de inyector aislado.

`rate_basis` debe ser exactamente `reservoir`; `surface` y `stock_tank` no son
admitidos. La API no puede detectar una tasa de superficie mal etiquetada:
procedencia y condiciones termodinámicas coherentes son responsabilidad del
llamador. No hay factores de formación, pérdidas o conversiones PVT.

`length_unit` admite exactamente `m` o `ft` (pie internacional).
`time_unit` admite `s`, `h` o `day`; un día representa 24 horas.
`rate_unit` debe ser exactamente `length_unit + "3/" + time_unit`, por ejemplo:

| Longitud | Tiempo | Caudal requerido |
| --- | --- | --- |
| m | day | m3/day |
| m | s | m3/s |
| ft | h | ft3/h |

Se admiten las seis combinaciones coherentes. No se aceptan bbl/day, grados,
años ni mezclas de pies con m3/day. No hay conversiones implícitas. Para usar
pies, el llamador convierte radios y espesor por `1/.3048` y el volumen por el
cubo del mismo factor. Para pasar de día a segundo divide q por 86400: el tiempo
numérico aumenta por 86400 y la velocidad numérica disminuye por 86400.

Para consultar la velocidad de poro en un radio, pasar ese radio como
`start_radius` y `end_radius` y leer `start_pore_speed`. La unidad está en
`velocity_unit`, por ejemplo `m/day`. La velocidad es la magnitud positiva hacia afuera;
no se atribuye una dirección geográfica ni se calcula posición x/y.

`radial_travel_time(model, *, start_radius, end_radius)` valida radios positivos
finitos y `end_radius >= start_radius` tras convertir a float. Devuelve
`RadialTravel(start_radius, end_radius, distance, elapsed_time, start_pore_speed,
end_pore_speed, length_unit, time_unit)`, con propiedad velocity_unit.
Los radios iguales producen distancia/tiempo cero y velocidades iguales; no son
un segmento temporal válido adicional para una API que exige tiempos crecientes.
El orden invertido se rechaza, sin tomar valor absoluto ni producir tiempo negativo.
Todos los resultados son inmutables y no hay estado persistente.

## Composición explícita y separación de los frentes

Para una sucesión creciente de radios positivos sobre un rayo radial, el llamador
puede calcular tiempos acumulados desde un r0 fijo y construir TimedPoint de la
API de frentes. No se modifica ninguna API previa:

```python
from wellkit._kernels.patterns.fronts import TimedPoint, TimedPath, fronts_at_times
samples = [TimedPoint(radial_travel_time(model, start_radius=1, end_radius=r).elapsed_time,
                      r, 0) for r in (1, 2, 3)]
path = TimedPath("radial", samples, "incomplete")
fronts = fronts_at_times([path], [samples[1].time, samples[-1].time, 3],
                         coordinate_space="projected", length_unit="m", time_unit="day")
```

Aquí x=r e y=0 define explícitamente el rayo y el origen espacial. Para un
inyector en otro origen el llamador traslada/rota ese rayo. No se puede aplicar
la fórmula a puntos de una trayectoria curvada como si fueran radios acumulados.
No se suman tiempos de pozos distintos ni se aplica esta velocidad al campo
normalizado multipozo de streamlines.

Los tiempos analíticos son entrada de la interpolación temporal. Entre muestras,
la API de frentes interpola posiciones linealmente por tiempo; el modelo radial
real da `r(t)=sqrt(r0²+q*t/(pi*h*phi))`, que no es lineal. Por tanto el frente
interpolado es una aproximación de muestreo, aunque cada tiempo de muestra sea
analítico. Refinar las muestras mejora ese caso, pero no transforma la
interpolación en una solución exacta o multipozo. Un final de radios suministrados
se declara incomplete, no llegada a un productor. Se reutilizan los tiempos float
calculados para solicitar extremos exactos; no se redondean a tiempos nominales.
Después del último dato, fronts conserva posición ausente, sin extrapolación.

## Cálculo numérico, errores y evidencia

Para evitar resta de cuadrados grandes se evalúa:

```
r1²-r0² = (r1-r0)*r1*(1+r0/r1)
```

Los productos/cocientes positivos se acumulan separando mantisas y exponentes de
base dos con math.frexp/ldexp. Así r1² o q/(h*phi) no tienen que ser representables
por separado cuando el resultado final sí lo es. No hay aritmética exacta ni
redondeo decimal: se usa float de doble precisión y pi de math.
Una cantidad estrictamente positiva que subdesborda a cero, o una que desborda,
produce error; no se informa velocidad cero ni tiempo cero falso para un intervalo
positivo. Se calculan ambas velocidades de extremo, y la llamada falla si alguna
no es representable, aunque el tiempo lo fuera. Un resultado subnormal positivo
es admisible con su precisión limitada.

`TravelTimeError(ValueError)` expone `.code`, sin resultados parciales:

| code | Condición |
| --- | --- |
| invalid_parameter | Tasa/espesor/porosidad inválidos, incluidos signos y phi>1 |
| invalid_rate_basis | Base diferente de reservoir |
| invalid_unit | Longitud o tiempo no admitidos |
| incompatible_units | Caudal diferente de longitud³/tiempo declarados |
| invalid_model | Objeto diferente de RadialInjector |
| invalid_radius | Radio no finito, no numérico, bool, cero o negativo |
| inward_interval | Radio final menor que radio inicial |
| unrepresentable_result | Tiempo o velocidad positiva fuera del rango float |

Omitir argumentos obligatorios produce TypeError. No se recupera precisión ya
perdida al convertir entradas: enteros distintos pueden colapsar al mismo radio
float. Un cambio de radio no representable no se puede distinguir de radio igual.
No hay estimación del error físico del modelo ni validación de sus supuestos.

Fixture portable: `specs/cases/pattern-travel-time.json`. q=10*pi m3/day, h=10 m,
phi=.25, radios 1 a 3 m. Entonces `v_p=2/r` m/day,
`Delta_t=(r1²-r0²)/4` day. Distancia 2 m, tiempo 2 días, velocidades 2 y 2/3 m/day.
La trayectoria inversa desde r0=1 es `r=sqrt(1+4*t)`.

Pruebas públicas cotejan oráculos de volumen de poro y tiempo, continuidad de q,
aditividad de intervalos, diferencia con flujo de Darcy, escalas de parámetros,
conversión m/ft y day/s, radios iguales/invertidos, singularidad y rango numérico.
La cuadratura trapezoidal de 1/v es exacta en este modelo por su dependencia
lineal en r; se contrasta con la fórmula analítica sin introducir integración
multipozo. La composición con frentes prueba el inverso independiente en tiempos
interiores: con 2/4/8 segmentos radiales disminuye el error y el último error
máximo es menor que .007 m. No se afirma una tasa de convergencia global.

Tolerancias declaradas por prueba: 1e-12 absoluta en magnitudes ordinarias,
1e-8 para tiempos convertidos a segundos, 1e-15 para velocidad en m/s,
1e-10 para cociente diferencial y 1e-14 relativa en un caso de rango extremo.
La validación de distribución instala el wheel sin dependencias en venv nuevo
y ejecuta suite/fixtures copiados fuera del checkout con Python `-I`.
Tras instalar el paquete, ejecutar `python -m unittest discover -s tests`.
