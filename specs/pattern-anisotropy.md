# Líneas con anisotropía homogénea SPD y controles métricos explícitos

## Alcance útil y estado

Se resuelve un modelo autónomo de líneas de corriente en un plano homogéneo,
isotrópico en coordenadas afines, con anisotropía física constante definida por
un tensor simétrico positivo definido (SPD) 2D. Caudales netos firmados, coherentes
en una unidad y en condiciones de yacimiento. Flujo monofásico incompresible;
no hay calibración de campo, heterogeneidad, geodesia o dependencia temporal.

El alcance útil de «Líneas de corriente de un barrido productor–inyector» queda
implementado y comprobado **para este modelo y el contrato de paso/captura en
métrica afín**. La casilla general sigue parcial: no se atribuye paridad con un
motor externo ni captura circular/paso constante en el plano físico. No se
modifica TODO. Ninguna otra casilla se cierra. Frentes, tránsito y reparto con
anisotropía quedan fuera de este PR; no se usa un modelo isotrópico de tiempos
como si describiera estas líneas físicas anisotrópicas.

Se reutiliza trace_streamlines mediante una transformación reversible de sus
entradas y salidas. No hay cambios hacia atrás al núcleo ni dependencias nuevas.
Especificación, fixture y pruebas son sintéticos y no usan datos externos.

## Derivación de Darcy y conservación

Sea K una matriz SPD constante, h un espesor constante, mu una viscosidad
constante y q el caudal volumétrico de una fuente en yacimiento. Para
`d=p-p_i`, `rho²=d^T*K^-1*d`, el potencial radial transformado es log(rho).
Una solución puntual de presión, salvo constante y condiciones de referencia, es:

```
P_i = -mu*q_i/(2*pi*h*sqrt(det K)) * log(rho_i)
grad(log rho_i) = K^-1*d_i / rho_i²
u_i = -(K/mu)*grad(P_i)
    = q_i*d_i/(2*pi*h*sqrt(det K)*rho_i²)
```

Por tanto la contribución de velocidad superficial de Darcy **no** apunta
necesariamente según la normal euclídea de una elipse de presión. Para una sola
fuente está en dirección de d, con magnitud angularmente dependiente. Para
varias fuentes/sumideros se suman los vectores de esas contribuciones. No se
multiplican sin derivación los componentes x/y de un campo isotrópico.

La forma usada para trazar es el campo sin el factor común `1/(2*pi*h)`:

```
F(p) = sum_i q_i*d_i/(sqrt(det K)*(d_i^T*K^-1*d_i))
```

F tiene unidades caudal/longitud; no es velocidad de poro ni proporciona tiempos.
Un factor positivo común de K se cancela entre determinante y forma cuadrática:
con q impuesto cambia la presión necesaria, pero no F ni las trayectorias.
Por eso la API recibe un tensor **relativo**, sin estimar permeabilidad absoluta.

Para mostrar conservación y justificar el trazador reutilizado, definir
`C=K/sqrt(det K)` (det C=1) y su Cholesky `C=A*A^T` (A triangular inferior con
diagonal positiva, det A=1). Con `p=origin+A*xi`:

```
|xi-xi_i|² = d_i^T*C^-1*d_i
F_metric(xi) = sum_i q_i*(xi-xi_i)/|xi-xi_i|²
F_physical(p) = A*F_metric(xi)
```

La transformación de un vector no se confunde con la de un gradiente: el
gradiente lleva A^-T; Darcy C lo convierte en A. La divergencia bajo este cambio
constante conserva la fuente porque det A=1. El flujo de F/(2*pi*h) por una
curva afín cerrada alrededor de la fuente, multiplicado por h, integra q. Esa
identidad se contrasta independientemente sobre una elipse analítica.

Si `dxi/ds_metric=F_metric/|F_metric|`, al mapearlo se obtiene
`dp/ds_metric=A*F_metric/|F_metric|`, un múltiplo positivo de F_physical. Es la
misma curva integral con otra parametrización. El paso Euler en xi puede por
eso reutilizarse; **su longitud física no es constante**. No se convierte
s_metric en tiempo ni en longitud de arco físico.

## API pública

```python
from petro_methods._kernels.patterns.anisotropy import PermeabilityTensor, trace_anisotropic
from petro_methods._kernels.patterns.streamlines import RadialWell

tensor = PermeabilityTensor(4, 0, 1, tensor_unit="relative")
result = trace_anisotropic(
    [RadialWell("I", 0, 0, 100), RadialWell("P", 20, 0, -100)],
    tensor=tensor, origin=(0, 0), coordinate_space="projected",
    length_unit="m", rate_unit="m3/day", rate_basis="reservoir",
    metric_bounds=(-5, -5, 25, 5), seed_count=1,
    metric_seed_radius=1, metric_step=2, metric_stop_radius=.5,
    max_steps=20, cancellation_tolerance=1e-12,
)
line, = result.physical_lines
assert (line.termination, line.target_id) == ("producer_reached", "P")
```

`PermeabilityTensor(xx,xy,yy,*,tensor_unit)` representa `[[xx,xy],[xy,yy]]` en
los ejes físicos x/y suministrados. tensor_unit debe ser exactamente relative:
componentes adimensionales en una misma escala. Números int/float finitos de
Python sin bool, convertidos a float. Diagonales positivas y determinante
positivo, evaluados por Cholesky a precisión float. No se arregla un tensor
indefinido, singular o mal condicionado mediante recorte de autovalores.

El tensor es inmutable. `.affine` devuelve A como tupla de dos filas.
`to_metric(point, *, origin)` y `to_physical(point, *, origin)` hacen el cambio
afin/contrario con origen explícito. Todos los puntos y el origen son pares
planos finitos. No admiten latitud/longitud ni realizan una proyección. Para
estabilidad, el tensor se escala internamente por su mayor componente antes de
calcular Cholesky y normalizar determinante; la escala no tiene significado físico.
La base métrica es ese Cholesky determinista, no una elección oculta de ángulo
principal. Al rotar un tensor puede cambiar la fase de las semillas; el campo
físico sí transforma correctamente como vector, como comprueba la prueba rotada.

`radial_field(wells, point, *, tensor)` devuelve `(Fx,Fy)` sin normalizar. Exige
RadialWell, identidades únicas y coordenadas finitas; omite tasa cero. Un centro
de pozo activo es singular y falla; campo vacío o cancelado puede devolver (0,0).
Las tasas deben estar en una misma unidad/base; no se infiere esa procedencia.
La operación es matemática, sin h/phi o un resultado de velocidad física. Para
flux de Darcy harían falta espesor y unidades volumétricas coherentes, según
la derivación, y para velocidad de poro también porosidad: no se suministran aquí.

`trace_anisotropic` requiere todos los argumentos nombrados del ejemplo, salvo
cancel=None opcional. coordinate_space debe ser projected y rate_basis reservoir.
length_unit y rate_unit conservan el contrato del trazador: m/km/ft y m3/day/bbl/day.
No se convierten tasas al cambiar una etiqueta. Pozos en una misma proyección,
unidades y base de volumen comunes son responsabilidad del llamador. El origen
es físico; no se infiere un centro de patrón.

## Métrica del campo frente a controles numéricos

Los nombres metric_* son deliberados y obligatorios:

- metric_seed_radius: círculo de semillas en xi, con ángulos uniformes desde +xi_x.
  En físico es una elipse alrededor de cada inyector.
- metric_step: longitud Euler en xi. En físico depende de la dirección de A.
- metric_stop_radius: disco de captura en xi. En físico es una elipse, no un
  círculo euclídeo con ese radio. La llegada del ejemplo es a esa elipse declarada.
- metric_bounds: rectángulo en xi que se transforma en un paralelogramo físico.
  Es una frontera de terminación numérica, no una barrera de flujo del campo.

La métrica es de longitud (`|A^-1*d|`); normalizar det A a 1 conserva una escala
estable ante multiplicar todo K por una constante. No equivale a distancia
geodésica, longitud de arco físico o tiempo. step, semilla y captura se especifican
separadamente del tensor; no se estiman desde permeabilidad, tasas o vecindad.
En isotropía K=cI, A=I: todos esos controles coinciden exactamente con el contrato
isotrópico existente, con origen (0,0).

El trazador previo controla validación de unidades/límites, singularidades por
discos, anulación relativa, captura por intersección de segmento, máximo de pasos,
falta de progreso y cancelación. Todos esos controles se ejecutan en xi; las
intersecciones se mapean después. Se preservan source_id, seed_index,
termination, target_id y steps, incluso en un prefijo cancelado. No se introducen
líneas extra, ni reparto a partir de ellas, ni un campo de tiempos.

`AnisotropicTrace(metric_result,physical_lines,tensor,origin)` es inmutable:
metric_result es StreamlineResult en xi, con metadatos de unidad/cancelación;
physical_lines es tupla de Streamline con puntos físicos. steps cuenta pasos
métricos, no distancia física. Ambas representaciones se entregan juntas para
auditar la geometría de semillas, captura y terminación. No se deben mezclar
sus puntos como si estuvieran en el mismo sistema.

## Oráculos independientes

Fixture portable: `specs/cases/pattern-anisotropy.json`. K=diag(4,1), por tanto
`C=diag(2,.5)` y `A=diag(sqrt(2),1/sqrt(2))`. Fuente (0,0) con q=100, sumidero
(20,0) con q=-100. La semilla +x física está en sqrt(2), y la captura sobre el
eje ocurre en `20-.5*sqrt(2)=19.292893218813454`. Con paso métrico 2 son siete
avances; con un paso grande se recorta en el mismo extremo, sin saltar el sumidero.

Para la fuente aislada, la derivación directa da
`F=q*(x,y)/(2*(x²/4+y²))`: (2,0) da (100,0), (0,1) da (0,50) y (2,1) da (50,25).
En la elipse de presión `(2*cos(theta),sin(theta))`, `rho²=1` y el vector normal
por elemento de ángulo es `(cos(theta),2*sin(theta))`. Su producto con F es q
para todo theta. Integrar y dividir por 2*pi recupera el caudal: se verifica
en 128 ángulos, sin usar la transformación del código como oráculo geométrico.

Para un par métrico fuente/sumidero en 0/10, el semicírculo
`xi=(5+5*cos(theta),5*sin(theta))` es una línea de corriente exacta. La curva
física es su imagen afín, y su tangente hacia el productor es
`(sqrt(2)*sin(theta),-cos(theta)/sqrt(2))`. Se comprueba tangencia y signo de F
fuera de ejes principales. Se prueba además convergencia del trazador sobre
`psi=atan2(xi_y,xi_x)-atan2(xi_y,xi_x-10)`, constante en la curva exacta:
para longitud métrica 2, pasos .2/.1/.05 reducen el error aproximadamente a la
mitad; el último es menor que .006 radianes. Se valida el orden de Euler en ese
caso, sin garantía global.

Un tensor rotado 45 grados, `[[2.5,1.5],[1.5,2.5]]`, se contrasta contra su inversa
analítica y Darcy aplicado al gradiente de log(rho), y contra la rotación del
campo del tensor diagonal. Hay pruebas de isotropía exacta, escala común de K,
ida/vuelta afín, traslación, semillas, captura, borde, longitud física variable,
cancelación e entradas inválidas. Tolerancias: 1e-12 en oráculos ordinarios y
coordenadas; 1e-14 en comparación de transformaciones escaladas, además del
umbral explícito de convergencia.

## Errores, precisión y límites

AnisotropyError(ValueError) expone `.code`: invalid_number, invalid_point,
invalid_tensor_unit, not_spd, unrepresentable_tensor, invalid_tensor,
invalid_well, duplicate_well, singularity, nonfinite_result,
invalid_coordinate_space e invalid_rate_basis. Los errores de controles propios
del núcleo reutilizado siguen siendo StreamlineError con sus códigos públicos.
Omitir argumentos obligatorios produce TypeError. No hay salida parcial ante
error; la cancelación cooperativa sí devuelve un prefijo marcado por el trazador.

Aritmética float, sin predicados exactos ni reparación SPD. Tensores casi
singulares o razones que subdesbordan pueden rechazarse; coordenadas, campos y
sumas no representables fallan. Un tensor matemáticamente SPD puede perder esa
propiedad tras redondeo. Un origen adecuado ayuda con mapas trasladados, pero
no recupera precisión perdida en las entradas. Permeabilidad absoluta y presión
no se estiman a partir de estas líneas.

La convergencia de Euler debe estudiarse para cada geometría y contraste de K;
mapearla puede amplificar el error físico. No se demuestra precisión general
cerca de estancamientos/separatrices. Frentes, tiempos y reparto anisotrópicos
requieren contratos y validación propios; no se obtienen automáticamente al
mapear puntos. No hay promesa sobre campos reales o comportamiento de proveedor.

La validación de distribución instala el wheel en un venv nuevo y ejecuta
suite/fixtures copiados fuera del checkout con Python `-I`. Tras instalar el
paquete, usar `python -m unittest discover -s tests`.
