# Wd acumulado: escalón de presión, radio interior finito y exterior infinito

## Un único contrato, estado y lectura primaria

Entrega **parcial** de «Respuesta adimensional del acuífero (Wd) en los casos
cotejados». `wd-infinite-pressure/v1` define solo el acumulado positivo ante
un escalón unitario de caída de presión en una frontera circular de radio
finito, con medio exterior infinito y difusión lineal radial. No es una
familia general Pressure/Rate ni acreditación de sus 13 casos. TODO.md,
transitorio y demás módulos permanecen intactos.

Fuente: A.F. van Everdingen y W. Hurst (1949), *The Application of the Laplace
Transformation to Flow Problems in Reservoirs*, T.P. 2732,
[original completo TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf).
Se inspeccionaron visualmente PDF pp. 3 y 10 (impresas 307 y 314): condiciones
del escalón, Ecs. IV-1–4, encabezado de Table I y columnas t, Q(t), P(t).
Q(t) es acumulado de presión terminal constante; P(t) es respuesta de presión
a caudal terminal constante y **no** se intercambia con Q(t).

### Discrepancias de la tabla, sin calibración forzada

El PDF permite leer las filas y la normalización. Para reproducir el cotejo,
abrir PDF p. 10 (impresa 314), Table I, bloque superior izquierdo de tres
columnas t/Q(t)/P(t); seleccionar Q(t), no P(t), en los tiempos adimensionales
{0.01, 0.1, 1, 10}. Resolver las comillas de repetición y potencias de diez
contra la columna t. Comparar las lecturas visuales con la inversión de VI-27
mediante mpmath, 60 dígitos y Stehfest de grado 80, con
`F(s)=K1(sqrt(s))/(s**1.5*K0(sqrt(s)))`. Así se identifica el cotejo sin
distribuir una transcripción de sus filas.

Sobre esos cuatro selectores, la desviación absoluta media es
0.00581861115491 y la raíz de la desviación cuadrática media es
0.00830162134454. El máximo absoluto es 0.01547830625312, en t=10, con signo
negativo para ecuación menos tabla. La mayor desviación relativa al valor
impreso es aproximadamente 5.13358%, en t=0.01. Estos son resúmenes del cotejo
documental, **no tolerancias de aceptación ni gold**. Las diferencias mayores
no se explican por el último dígito impreso y **no se atribuyen solo a redondeo**.

Se revisó además «Computation of P(t) and Q(t)», PDF pp. 12–13 (impresas
316–317), Ecs. VI-33–39 y párrafo anterior a «Limited Reservoirs». Los autores
describen Simpson para la integración, la aproximación
`1-exp(-u²*t) ≈ u²*t` cuando u²*t<=0.02, simplificaciones de Bessel/logaritmo
cerca del origen y el uso de tablas de Bessel; indican tres cifras
significativas para Table I. Son aproximaciones explícitas del cálculo, pero
no una errata o una explicación cuantitativa del truncamiento que establezca
la causa de las discrepancias de este cotejo. La búsqueda adicional de errata
o corrección no la localizó; esto no prueba su inexistencia. **La causa sigue
sin establecerse.** No se corrige el modelo con factores, offsets o tolerancias
ajustadas para hacer pasar la tabla. Las filas primarias no se distribuyen en
esta ficha, fixtures o pruebas. La implementación representa la ecuación y el
problema físico verificados, **no reproducción exacta de la tabla impresa**.

## Convención exacta y vínculo con el gradiente de #83

Derivación propia desde difusión y conservación. Sea r=r_físico/r_i, con r_i
el radio interior, y t_D=k*T/(phi*mu*c*r_i²). Una caída de presión positiva
DeltaP en la frontera define u=(p_inicial-p)/DeltaP:

```text
u_t = (r*u_r)_r/r, r>1
u(r,0)=0, u(1,t>0)=1, u(infinity,t)=0
q_D(t)=-u_r(1,t)
Wd(t)=Q(t)=integral_0^t q_D(s) ds
```

Integrando la PDE con peso r se obtiene

```text
Wd(t) = integral_1^infinity u(r,t)*r dr, Wd(0)=0
dWd/dt = [r*u_r]_1^infinity = -u_r(1,t) = q_D(t)
Laplace[Wd](s) = K1(sqrt(s))/(s^(3/2)*K0(sqrt(s)))
```

La ecuación IV-4 fija el acumulado físico **en condiciones de yacimiento**:

```text
W(T) = 2*pi*phi*c*h*r_i²*DeltaP*Wd(t_D)
```

phi fraccional, c en Pa^-1, h/r_i en m y DeltaP en Pa dan W en m³. El artículo
expresa el resultado por unidad de espesor; aquí h se muestra explícito.
El factor es 2*pi, no pi ni 4*pi. No hay un B o una conversión a superficie
ocultos. Si se desea volumen de superficie, B y su base requieren otro
contrato explícito. Esta API adimensional no estima ninguno de esos insumos.

q_D de #83 tiene la misma condición normalizada y signo; en la parte común
de su dominio, Q(b)−Q(a)=(b−a)*interval_mean(a,b). Esa identidad se verifica
por las APIs públicas, sin modificar o duplicar el transitorio. No se integra
#83 desde cero: ese módulo no cubre 0<t_D<1 y su tasa es singular en cero.
El acumulado inicial completo se calcula por conservación, no se descarta ni
se sustituye por un rectángulo con q_D(0) inventado.

## Método numérico independiente del transitorio

El módulo nuevo usa solo biblioteca estándar y no importa el transitorio,
sus series de Bessel, su cuadratura ni una tabla. Resuelve la difusión con
volúmenes finitos conservativos en x=log(r):

```text
exp(2*x)*u_t = u_xx
almacenamiento de celda = integral_celda exp(2*x) dx
flujo entre centros = diferencia de u / DeltaX
Wd = suma(almacenamiento * u_celda)
```

Presión interior unitaria impuesta desde el inicio, estado interior inicial
cero y caída cero en el borde numérico lejano. El radio de truncación se elige
1+16*sqrt(t_D): es un **corte computacional**, no una frontera finita física.
Se contrasta con un corte 1+32*sqrt(t_D). No se entrega el modelo de un acuífero
cerrado o finito; el contrato es el límite exterior infinito.

Se avanza con nodos temporales T*(j/N)^4, dos semipasos iniciales Euler
implícitos y después Crank–Nicolson. La singularidad inicial de q_D es
integrable: el método evoluciona almacenamiento desde Q(0)=0 sin evaluar un
caudal infinito. Se resuelven sistemas tridiagonales propios, sin scipy.

Espacio y tiempo se refinan conjuntamente, N=64,128,256,..., hasta que el
cambio entre dos acumulados sea <= relative_tolerance*Q_fino. El cambio de
malla es un diagnóstico de convergencia, **no una cota rigurosa** de error
total, truncación exterior o redondeo. No se extrapola el valor con Richardson
ni se ajusta a una referencia. Presupuesto insuficiente falla sin devolver la
última aproximación como respuesta aceptada.

## API, dominio y rechazos

```python
from petro_methods._kernels.pvt.wd_infinite_pressure import wd_infinite_pressure

assert wd_infinite_pressure(0).wd == 0
state = wd_infinite_pressure(3.7)
assert state.wd > 0 and state.relative_mesh_change <= 1e-4
print(state.wd, state.cells, state.relative_mesh_change)
# Volumen de yacimiento solo con todos los insumos suministrados:
from math import pi
phi, c, h, radius, drop = .2, 1e-9, 10., 100., 1e6  # SI explícito
volume_m3 = 2*pi*phi*c*h*radius**2*drop*state.wd
print(volume_m3)
```

`wd_infinite_pressure(t_d, *, relative_tolerance=1e-4, max_cells=2048)`:

- t_D adimensional: exactamente cero o [1e-8,1e6]. No extrapola a tiempos
  negativos, al intervalo (0,1e-8) o por encima del dominio verificado.
- int/float Python exactos finitos; no bool, subclases, NaN, None o textos.
- `relative_tolerance` en [2e-5,1e-3], control de cambio de malla.
- `max_cells`: uno de 128,256,512,1024,2048. También determina el presupuesto
  temporal. En tiempos pequeños puede ser necesaria la malla más fina.
- Devuelve `WdResponse` inmutable: tiempo, acumulado `wd`, cambio absoluto,
  `relative_mesh_change`, celdas, pasos realmente realizados y radio numérico.
  No devuelve presión P(t), tasa inicial ni parámetros físicos inferidos.

`WdError(ValueError).code`: `invalid_number`, `outside_time_domain`,
`invalid_tolerance`, `invalid_budget`, `numerical_failure`,
`mesh_not_converged`. Controles inválidos fallan también al consultar t=0.
No hay estado persistente, archivos requeridos o resultados parciales.

Comprobación explícita de extremos con el presupuesto por defecto
`max_cells=2048`: t=0 devuelve el acumulado exacto cero; t=1e-8 y t=1e6
convergen con los controles por defecto y con ambos extremos permitidos de
tolerancia. Las celdas consumidas fueron:

| relative_tolerance | t=1e-8 | t=1e6 |
| --- | --- | --- |
| 1e-4 (defecto) | 1024 | 256 |
| 2e-5 | 2048 | 512 |
| 1e-3 | 256 | 128 |

No se necesita aumentar el presupuesto por defecto en estos extremos.
Reducirlo a 128 falla con `mesh_not_converged` en ambos extremos a tolerancia
por defecto; para t=1e-8, también falla a 1e-3. A tolerancia 2e-5, t=1e-8
requiere 2048 y t=1e6 requiere 512. Un presupuesto admitido no garantiza
convergencia para todo tiempo/control; el fallo explícito sigue siendo parte
del contrato. La comprobación de extremos no prueba convergencia uniforme
en todos los reales intermedios.

## Oráculos sintéticos y aceptación

[Fixture](cases/wd-infinite-pressure.json): once tiempos propios no tomados de
las filas del cotejo primario. Referencias por otra cuadratura de la solución
espectral acumulada VI-28, con scipy/Bessel y cortes superiores 10000/20000.
Se resta el término asintótico de radio grande en el integrando y se integra
su contribución inicial exactamente como 2*sqrt(t/pi); el resto converge como
1/u^4. Se conserva la discrepancia entre cortes. No se usa la PDE de producción
como expectativa ni se reutiliza el código de #83.

Tres tiempos iniciales se contrastan además por inversión de la transformada
**acumulada** K1/(s^(3/2)*K0), mpmath de 80 dígitos, grados Stehfest 80/96.
El cotejo documental en tiempos de la tabla también se calculó con esta
transformada. scipy y mpmath son herramientas externas de referencia, no
dependencias del paquete o de sus pruebas.

Se verifican arranque integral 2*sqrt(t_D/pi) como límite, acumulado cero,
monotonía, refinamiento, fallos de presupuesto y controles numéricos. La
relación con el gradiente de #83 se contrasta solo sobre su dominio, usando
diferencias acumuladas bien condicionadas e intervalos explícitos. No se
introduce una constante inicial proveniente de una fila impresa.

La comparación con la transformada usa tolerancia relativa 1e-4 para el
control por defecto y 2e-5 en casos refinados. Es una aceptación numérica de
estos casos y dominio, no prueba uniforme sobre todos los reales ni
reproducción de las cifras discrepantes de Table I. Cotejo primario, scripts,
capturas, sensibilidad al borde y resultados instalados se conservan en
`/workspace/evidence-wd-infinite-pressure/`; SHA/hash y comandos en el PR.

## Qué no se acredita

Solo escalón positivo unitario de caída de presión, frontera interior circular
de radio finito, exterior infinito y propiedades constantes en la ecuación
lineal. No incluye frontera exterior finita, caudal impuesto, respuesta P(t),
historiales Pressure/Rate, superposición de varios escalones, los 13 casos
anteriores, PVT variable, gas/multifase, geometría no radial, ajuste inverso,
paridad externa ni validación de campo. La discrepancia con algunas cifras
primarias permanece declarada. La casilla amplia Wd queda parcial y sin marcar.
