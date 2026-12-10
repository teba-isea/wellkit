# Tiempo de poro multipozo sobre polilíneas suministradas

## Modelo explícito y estado

Núcleo autónomo de caudales volumétricos **firmados en yacimiento**, uniformes
en el tiempo, en un plano homogéneo e isotrópico con espesor h y porosidad phi
constantes suministrados. Fluido único incompresible y transporte advectivo, sin
dispersión ni efectos de saturación. q>0 emite y q<0 absorbe. El campo es la
superposición radial en el plano abierto, sin condiciones de borde de presión
ni barreras; el rectángulo del trazador solo limita sus líneas, no el campo físico.
No se exige balance de tasas; un caudal neto total puede fluir hacia el infinito.

Se conecta la API pública del trazador con tiempos, frentes y reparto mediante
un adaptador explícito. No se modifica ninguna de esas APIs. No se infiere
espesor, porosidad, base volumétrica, pérdidas ni conversiones de superficie.
No hay anisotropía, geodesia, calendario, flujo multifásico o calibración de campo.

En el alcance discreto declarado, la cadena isotrópica probada entrega posiciones
a tiempos solicitados y factores por conteo de semillas, incluida una terminación
sin llegada. **No cierra las casillas generales** «Líneas de corriente de un
barrido productor–inyector», «Frentes de avance del barrido a tiempos solicitados»
y «Factores de reparto productor–inyector a partir del barrido»: siguen parciales.
Frentes es interpolación de muestras, y reparto sigue siendo la convención de
semillas equiponderadas, no integración del flujo por tubo. Semillas angulares
uniformes a radio finito no garantizan pesos físicos iguales bajo influencia de
otros pozos. Anisotropía queda fuera incluso de este modelo. Ninguna casilla
adicional se marca completa; tampoco geometría WGS84.

## Velocidad y tiempo

Conservación volumétrica sobre un cilindro de radio r alrededor de un pozo
radial aislado: área bruta `2*pi*r*h`, área de poro `phi*2*pi*r*h`. Su contribución
de velocidad de poro es q dividido por esa última área, en dirección radial con
el signo de q. La superposición isotrópica adoptada es:

```
v(p) = sum_i q_i*(p-p_i)/(2*pi*h*phi*|p-p_i|²)
T = integral_path ds/|v(p)|
```

El campo formal del trazador tiene la misma dirección si todos los caudales y
coordenadas son coherentes con este modelo: el factor positivo común
`1/(2*pi*h*phi)` no altera direcciones. Aquí sí se conserva la escala física de
velocidad, no se usa la dirección normalizada como si tuviera unidades L/T.
Tasa: L³/T; velocidad de poro: L/T; ds: L; tránsito: T. No se suman tiempos
radiales individuales ni magnitudes de velocidad: primero se suman los vectores.

El tiempo es cero en el primer punto suministrado (normalmente la semilla),
no en el centro singular del inyector. Integrar ds/|v| sobre una polilínea
aproxima un tiempo de tránsito físico solo si esa polilínea aproxima una línea
de corriente hacia adelante. No resuelve la trayectoria verdadera ni el campo
de presiones. El chequeo angular descrito abajo detecta incompatibilidades,
pero no sustituye estudiar convergencia del trazado.

## API pública y contrato de unidades

Importar de `petro_methods._kernels.patterns.multiwell_time`:

```python
from math import pi
from petro_methods._kernels.patterns.streamlines import RadialWell
from petro_methods._kernels.patterns.multiwell_time import MultiwellModel, integrate_path

model = MultiwellModel(
    wells=[RadialWell("I", 0, 0, 10*pi), RadialWell("P", 10, 0, -10*pi)],
    thickness=10, porosity=.25, coordinate_space="projected",
    length_unit="m", time_unit="day", rate_unit="m3/day", rate_basis="reservoir",
)
settings = dict(max_panel_length=.1, max_panels=100000, exclusion_radius=.25,
                minimum_speed=0, stagnation_tolerance=1e-12, minimum_forward_cosine=.9)
timing = integrate_path(model, [(1, 0), (9, 0)], **settings)
assert abs(timing.elapsed_time - 118/15) < 1e-12
```

`MultiwellModel` es inmutable, con todos sus argumentos nombrados y obligatorios.
Copia y ordena wells por identidad; exige RadialWell de la API pública, identidades
únicas y al menos una tasa no nula. Pozos coincidentes de identidades distintas
se suman por separado; pueden anular el campo. Un pozo de tasa cero se ignora
tanto en velocidad como en exclusiones. h>0 y phi en (0,1], como fracción, sin
porcentajes. Números int/float finitos de Python sin bool, convertidos a float.

coordinate_space debe ser projected y rate_basis debe ser reservoir.
length_unit admite m o ft; time_unit admite s, h o day. rate_unit debe ser
exactamente longitud³/tiempo (`m3/day`, `ft3/s`, etc.). Todas las coordenadas,
longitudes y tasas deben ser coherentes, en condiciones de yacimiento. No se
convierten números al cambiar etiquetas; bbl/day o mezclas incompatibles se
rechazan. Un pie internacional es .3048 m; un día son 86400 s. Los tests convierten
manualmente tanto volumen como longitud y tiempo en las seis combinaciones.
No se pueden detectar coordenadas o tasas de superficie mal etiquetadas.

`velocity_at(model, point)` devuelve PoreVelocity(vx,vy,speed,length_unit,time_unit).
Es inspección del campo: puede mostrar speed=0 en un estancamiento; evaluar un
centro activo falla. No aplica por sí sola límites de exclusión o velocidad.

`integrate_path(model, points, *, max_panel_length, max_panels, exclusion_radius,
minimum_speed, stagnation_tolerance, minimum_forward_cosine)` requiere todos los
controles explícitos:

- points: iterable no vacío de pares planos finitos. No admite huecos. Una sola
  posición válida da tiempo/distancia cero; puntos consecutivos iguales se rechazan.
- max_panel_length > 0: longitud máxima deseada de panel, en length_unit.
- max_panels: entero de 1 a 1000000, presupuesto total para esa trayectoria.
- exclusion_radius > 0: disco común de exclusión de **todos** los pozos activos.
  La trayectoria puede tocar su frontera, pero no entrar. No es un radio de
  captura ni se elige automáticamente desde el trazador.
- minimum_speed >= 0: umbral absoluto en length_unit/time_unit.
- stagnation_tolerance en [0,1): umbral relativo de anulación de vectores,
  comparado con la suma de magnitudes de sus contribuciones en cada nodo.
- minimum_forward_cosine en [0,1): coseno mínimo entre segmento y velocidad,
  comprobado en inicio, mitad y fin de cada panel. .9 admite aproximadamente
  25,8 grados de desviación local; no se selecciona una tolerancia implícita.

## Exclusiones, estancamiento y cuadratura

Antes de integrar se examina cada segmento **completo**: la distancia mínima
geométrica al centro de cualquier pozo activo debe ser al menos exclusion_radius.
No basta comprobar extremos. Esto evita cruzar pozos o singularidades con un paso
grande. En datos del trazador se recomienda exclusión menor que el radio de
captura declarado: no se ajusta en secreto una tolerancia para compensar redondeos.
Las comparaciones geométricas usan float, sin predicados exactos.

Cada segmento de longitud l se divide en `ceil(l/max_panel_length)` paneles
iguales. Se valida presupuesto global antes de la cuadratura. En cada panel
se evalúan v y |v| en extremos y punto medio. Se rechaza velocidad <=minimum_speed,
anulación relativa `|v| <= stagnation_tolerance*sum_i |v_i|` o dirección por debajo
del coseno mínimo. Invertir una trayectoria no produce tiempo de tránsito válido.

No se confía solo en los nodos para evitar un cero de velocidad. La norma del
Jacobiano de la contribución radial de un pozo está acotada por
`|q_i|/(2*pi*h*phi*r²)` (sus autovalores radiales/tangenciales tienen igual
magnitud). Para la distancia mínima d_i de todo el panel a cada pozo:

```
B = sum_i |q_i|/(2*pi*h*phi*d_i²)
|v(p)| >= |v(mid)| - B*panel_length/2
```

Se exige que esta cota inferior sea estrictamente mayor que minimum_speed.
Si no se certifica, se rechaza con uncertified_panel; el llamador puede refinar
max_panel_length. Es una condición conservadora: un panel seguro pero grueso
puede fallar. En aritmética exacta, la cota descarta ceros dentro del panel;
la implementación conserva las limitaciones geométricas y aritméticas float.
La tolerancia relativa y la alineación angular se comprueban en nodos, no son
certificados continuos adicionales. Un estancamiento real no se atraviesa ni se
reemplaza por una velocidad mínima inventada.

El tiempo de panel se aproxima por Simpson:
`dt=(panel_length/6)*(1/|v_left|+4/|v_mid|+1/|v_right|)`.
Se suman tiempos positivos, guardando muestras en cada extremo de panel,
incluidos todos los vértices originales. No hay adaptación oculta, estimador
de error garantizado ni extrapolación al centro del pozo. Cada tiempo acumulado
debe aumentar estrictamente como float; una contribución que no cambia el reloj
produce error en lugar de muestras con tiempos repetidos.

`PathTiming(samples,distance,elapsed_time,panels,length_unit,time_unit)` es
inmutable. samples es tupla de TimedPoint de la API de frentes, empezando en t=0;
distance suma longitudes geométricas, elapsed_time suma cuadraturas. Se conservan
como magnitudes separadas. No se devuelve resultado parcial ante error.

## Adaptador al trazador, frentes y reparto

`time_streamline(model,line,*,path_id,**integration_settings)` requiere Streamline
de la API pública y una identidad de trayectoria explícita no vacía. Valida
fuente positiva declarada, índice no negativo y destino con signo correcto.
Devuelve TimedSweepLine(path,outcome,timing): path es TimedPath para fronts;
outcome es SeedTermination para `sweep.allocate`. Política explícita del adaptador:

| Terminación del trazador | end_kind/status |
| --- | --- |
| producer_reached | arrived; conserva target_id negativo declarado |
| boundary, outside_bounds, source_encounter | terminated; no destino productor |
| cancelled, max_steps, stagnation, no_progress | incomplete; no destino productor |

source_encounter valida destino positivo. Los demás estados sin encuentro no
pueden declarar target_id. Una clasificación no autoriza violar exclusiones o
estancamiento: si no se puede temporizar toda la línea, el adaptador falla.
Una línea que termina en un punto de velocidad cero no recibe un tiempo ficticio.

El llamador garantiza que tasas, coordenadas y unidades del trazador corresponden
al modelo físico: Streamline no contiene toda esa procedencia, por lo que el
adaptador no puede verificarla retrospectivamente. Tampoco revalida el criterio
de captura del trazador a partir de un radio de llegada oculto. Las unidades
admitidas por cada API previa siguen intactas: para el ejemplo extremo a extremo
se usa m, day y m3/day; otras unidades pueden necesitar conversiones explícitas
antes de entregar caudales a reparto.

Se pasa path a `fronts_at_times` con unidades coherentes y tiempos pedidos. Esa
API interpola linealmente en tiempo entre muestras, no integra una nueva curva;
conserva ausencia antes/después de su intervalo. Para extremos exactos se usan
los tiempos float devueltos, no versiones redondeadas. Se pasan los outcome a
``sweep.allocate`` junto a tasas netas y población **total** de semillas declaradas.
Una integración fallida no se omite silenciosamente ni se vuelve llegada.
Semillas no trazadas por cancelación permanecen ausentes para el denominador.
El reloj no altera el conteo, los factores o el cierre contable de reparto.

## Oráculos independientes y convergencia

Fixture `specs/cases/pattern-multiwell-time.json`: fuente (0,0), sumidero (L,0),
tasas +q/-q, L=10, q=10*pi, h=10 y phi=.25; `k=q/(2*pi*h*phi)=2`.
En el eje interior, la superposición es positiva:

```
v_x = k*(1/x+1/(L-x)); v_y=0
1/|v| = x*(L-x)/(k*L)
T(a,b) = [L*x²/2-x³/3]_a^b/(k*L)
```

Entre a=1 y b=9, tiempo 118/15 días, distancia 8 m, velocidad .8 m/day en x=5
y 20/9 m/day en los extremos. La prueba usa una primitiva racional independiente
(Fraction), además de los valores del fixture. Simpson integra ese polinomio
exactamente salvo redondeo; también se coteja cada tiempo acumulado de panel.

Hay además un oráculo curvo independiente. Sobre el semicírculo superior
`p(theta)=(R+R*cos(theta),R*sin(theta))`, R=L/2, theta decreciente:

```
v = (k/R, -k*cot(theta)/R)
|v| = k/(R*sin(theta)); ds = R*|dtheta|
T = (R²/k)*(cos(theta_end)-cos(theta_start))
```

La velocidad es tangente a ese círculo hacia el productor. Con theta_start=pi-.3
y theta_end=.3, el tiempo es `25*cos(.3)=23.88341222814015` días.
Al aproximar el arco con 8/16/32/64 segmentos y panel máximo .1, los errores de
tiempo son aproximadamente .298734/.075168/.018823/.004708 días: se reducen
cerca de un factor 4 al refinar la geometría.

Sobre la **misma** polilínea de 16 segmentos, paneles máximos
.8/.4/.2/.1/.05/.025 reducen diferencias sucesivas cerca de un factor 16, como
Simpson en este dominio suave. Los dos últimos tiempos difieren menos de 5e-10
días, pero aún difieren del arco real en más de .07 días. Convergencia de
cuadratura no elimina error geométrico ni prueba exactitud de cualquier trazado.

El ensayo extremo a extremo genera dos semillas con trace_streamlines: una llega
a x=9.5 y otra sale por borde. Se temporizan ambas; se valida un frente interior
contra el oráculo polinómico (error <.001 m), llegada exacta y ausencia posterior
para llegada y terminación. Reparto recibe una llegada de dos semillas: fracción
.5, factor .5 y mitad de inyección sin asignar, con cierre contable. No se inventa
una llegada para la salida por borde. También se comprueba clasificación incompleta.

Pruebas adicionales: reducción al caso radial analítico, aditividad, una muestra,
exclusiones que cruzan el interior del segmento, estancamiento/anulación, panel
no certificado y su refinamiento, dirección inversa, cero caudal, unidades,
traslación, escala de espesor, presupuesto y entradas inválidas.

## Errores y límites numéricos

MultiwellTimeError(ValueError) expone `.code`:
invalid_coordinate_space, invalid_rate_basis, invalid_unit, incompatible_units,
invalid_parameter, invalid_well, duplicate_well, empty_field, invalid_model,
invalid_point, empty_path, degenerate_segment, invalid_setting, invalid_limit,
budget_exceeded, singularity, exclusion_crossing, stagnation, misaligned_path,
uncertified_panel, nonincreasing_time, invalid_line, invalid_identity y
nonfinite_result. Argumentos obligatorios ausentes producen TypeError.

Los códigos describen rechazos totales, no una simulación parcialmente válida.
La aritmética es float, con math.fsum en sumas vectoriales y cuadraturas. Se
rechazan resultados o intermediarios no finitos; no se garantiza aprovechar todo
el rango representable cuando intermediarios desbordan. Escalas extremas pueden
perder contribuciones por underflow o resolución en coordenadas: no se recupera
esa información. El umbral de velocidad no sustituye validación física.

Las tolerancias analíticas ordinarias son 1e-12, las de unidades 1e-12 relativas;
los umbrales de convergencia indicados arriba corresponden solo a esos ensayos.
No se valida precisión global cerca de separatrices ni con cualquier configuración
de pozos. Las entradas no son datos de campo ni resultados de un motor externo.
La verificación de distribución instala el wheel en venv nuevo y ejecuta la
suite copiada con fixtures fuera del checkout usando Python `-I`.
