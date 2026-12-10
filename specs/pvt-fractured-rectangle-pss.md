# Rectángulo cerrado con fractura de conductividad finita: cierre PSS

## Alcance y procedencia

Ampliación independiente y **parcial** de «Pronóstico físico para geometría
fracturada en los casos cotejados» (TODO.md:90 en la base del PR). Se elige solo **conductividad finita**, sin penetración
parcial: fractura vertical de espesor hidráulico despreciable, plenamente
penetrante en altura y que atraviesa el rectángulo completo de extremo a extremo.
Matriz homogénea isótropa, fluido monofásico ligeramente compresible, Darcy,
propiedades constantes, sin gravedad, sin almacenamiento de fractura ni pozo.
No cambia #71 ni sus validaciones. No se afirma paridad con un selector o núcleo
histórico. La evidencia descriptiva anterior delimita escenarios; no constituye
un oráculo del efecto de conductividad finita ni se incorporan sus expresiones,
constantes, datos o software.

Fuente primaria pública del problema acoplado: [Luo, Wang, Liu y Tian (2018),
*A simple and accurate calculation method for finite-conductivity fracture*,
DOI 10.1016/j.petrol.2017.11.053](https://www.sciencedirect.com/science/article/pii/S0920410517309415),
ecuación 1 y apéndice A, A-1–A-12, consultables en el HTML indexado. Ese apéndice
considera el medio ilimitado **normal** a la fractura y acotado a su longitud;
no se le atribuye la fórmula cerrada rectangular siguiente. El PDF editorial
no fue accesible (HTTP 403). Se deriva aquí la variante de **frontera normal
cerrada finita**, desde Darcy y conservación, y se contrasta por otro método.
No se utiliza la corrección aproximada para otras geometrías ni un punto de
presión equivalente de flujo uniforme del artículo. El dominio PSS cerrado
también se distingue del transitorio en [Xing et al. (2019), sección 2 y
apéndice A](https://www.mdpi.com/1996-1073/12/12/2449); se consultó su PDF público,
pero no se implementan sus fórmulas de azimut, anisotropía o pseudo-skin.

## Geometría, caras y condiciones de borde

En planta, el bloque es [-L,L] en dirección normal x, [-H,H] en dirección y a lo
largo de la fractura, y tiene altura h. La fractura es x=0, -H<=y<=H; el pozo de
ancho cero está en (0,0), comunicado con toda la altura h. Las dos alas iguales
y las dos caras son explícitas. L=half_width_m, H=half_length_m y h=thickness_m.
El área de **cada cara completa** es 2Hh. El volumen de matriz idealizado es
4LHh; no se suma volumen/almacenamiento de una apertura finita.

k [m²] es permeabilidad de matriz. F=kf*w [m³] es el producto de permeabilidad
axial de fractura por apertura, constante y positivo, no kf solo ni un caudal.
No se infiere w, porosidad o almacenamiento. mu [Pa*s] es viscosidad. En la
simetría 0<x<L, 0<y<H, para q>0 **total** retirado por el pozo:

```
C = mu*q/(4*k*h*L*H)
p_xx+p_yy = -C                         (PSS: descenso temporal uniforme)
p_x(L,y)=0; p_y(x,0)=p_y(x,H)=0         (matriz cerrada/simetría)
p(0,y)=pf(y)                           (continuidad de presión)
F*pf_yy + 2*k*p_x(0,y) = 0             (dos caras alimentan cada ala)
pf_y(H)=0; pf_y(0)=mu*q/(2*F*h)         (cada ala lleva q/2 al pozo)
pwf=pf(0)
```

La segunda ecuación de fractura se obtiene de Qf(y)=F*h*pf_y/mu hacia el pozo
y Qf'(y)=-2*k*h*p_x/mu. No se introduce skin radial, presión de borde en lugar
de media, ni un factor extra por alas después de utilizar q total.

## Derivación espectral del cierre

Utilizar coeficientes coseno fn=(1/H) integral_0^H pf(y)cos(n*pi*y/H)dy y
pf=f0+2 sum fn cos(n*pi*y/H). Para lambda_n=n*pi/H:

```
p0(x) = f0+C*(L*x-x²/2)
pn(x) = fn*cosh(lambda_n*(L-x))/cosh(lambda_n*L), n>=1
pbar = f0+C*L²/3                       (media de volumen de toda la matriz)
```

Al integrar pf_yy por partes queda el término de borde -g/H, g=mu*q/(2Fh).
Omitirlo impondría por error flujo cero en el pozo. Por continuidad y conservación:

```
fn = -g/[H*(lambda_n²+(2k/F)*lambda_n*tanh(lambda_n*L))], n>=1
pbar-pwf = C*L²/3-2*sum fn
r=L/H; c=F/(k*H)
b=(k*h/mu)*(pbar-pwf)/q
b = r/12 + sum_{n=1}^infinity 1/[c*pi²*n²+2*pi*n*tanh(pi*n*r)]
R=(pbar-pwf)/q=mu*b/(k*h); J=1/R
```

b es una resistencia sin dimensión con **esta** normalización, no un skin.
El término r/12 es el límite de conductividad infinita. En #71, A=2Hh por
cara y L por losa dan R=mu*L/(6kA)=mu*L/(12kHh), exactamente el mismo límite.
La suma es positiva y decrece estrictamente con c:

```
r/12 < b < r/12+1/(6c),  0<c<infinity
lim_{c->infinity} b = r/12
```

La cota superior corresponde a sumar una resistencia de fractura alimentada
uniformemente. Es **solo una cota**, no la solución acoplada: el flujo de la
matriz se redistribuye cuando pf varía. El límite c=0 es singular; no se simula
con un J pequeño o un parámetro infinito. Tampoco se simula conductividad
infinita suministrando float('inf'); #71 conserva ese modelo separado.

## Evaluación numérica y ventana conservadora

Se admiten 1/4<=r<=4 y 1/100<=c<=1e6. Son límites **propios de verificación
numérica**, no rangos empíricos de una roca ni restricciones extraídas de las
fuentes. Fuera se rechaza el contexto numérico; no se extrapola ni recorta.
Los cocientes se comparan como fracciones exactas de los floats suministrados;
una combinación dimensional redondeada al límite puede quedar fuera incluso
si su cociente redondeado parecería igual al límite.

Para evitar una cola 1/n² costosa, se suma analíticamente la parte tanh=1:

```
a=2/(pi*c)
S0=sum 1/[c*pi²*n²+2*pi*n] = [psi(1+a)+EulerGamma]/(2*pi)
b=r/12+S0+sum delta_n
z=pi*n; t=tanh(z*r)
delta_n=2*(1-t)/[z*(c*z+2*t)*(c*z+2)] > 0
```

Se evalúan 32 correcciones usando exp(-2zr) y expm1; no se resta tanh de uno.
La cola después de N está acotada por
4*exp(-2*pi*r*(N+1))/(c²*pi³*(N+1)³*(1-exp(-2*pi*r))). En la ventana, N=32
la hace menor que 2e-23 (cota conservadora). No es una cota del redondeo total.

psi se evalúa por recurrencia hasta x>=16 y expansión de Bernoulli hasta x^-14:
[recurrencia DLMF 5.5.2](https://dlmf.nist.gov/5.5.E2),
[expansión y resto DLMF 5.11.2/ii](https://dlmf.nist.gov/5.11).
El primer término omitido tiene magnitud <=3617/(8160*16^16)<2.5e-20.
La biblioteca estándar basta. Las fracciones exactas evitan productos
intermedios desbordados al formar R y J, pero b utiliza binary64. Se exige
R y J positivos finitos representables. No se acredita precisión física por
el número de dígitos del resultado.

## API y composición dinámica

```python
from math import log
from petro_methods._kernels.pvt.fractured_rectangle_pss import FracturedRectanglePSS

g = FracturedRectanglePSS(
    permeability_m2=1e-13, fracture_conductivity_m3=1e-11,
    half_width_m=100, half_length_m=100, thickness_m=10,
    viscosity_pa_s=0.001,
    context='closed_rectangle_full_span_finite_conductivity_pss',
    permeability_unit='m2', fracture_conductivity_unit='m3',
    length_unit='m', viscosity_unit='Pa*s',
)
S = 0.001  # almacenamiento TOTAL de la matriz, m3/Pa, declarado
half_life = S*g.resistance_pa_s_per_m3*log(2)
rows = g.forecast(
    [0, half_life, 2*half_life],
    initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=S, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
print(g.resistance_pa_s_per_m3, g.productivity_m3_per_pa_s)
for row in rows:
    print(row.time_s, row.average_pressure_pa, row.rate_m3_per_s, row.cumulative_m3)
```

Objeto inmutable; etiquetas exactas SI. Expone r, c, b, R [Pa*s/m³] y J
[m³/(Pa*s)] con los nombres de la API. Int/float Python finitos positivos;
no bool, subtipos, texto, None o infinitos. No hace conversiones ni comprueba
que el usuario haya rotulado correctamente una magnitud física.

El cierre espacial se deriva para tasa constante y descenso uniforme ya en
PSS. `forecast` compone sin duplicación el tanque público `pss_material_balance`:
S*pbar'=-q, q=J*(pbar-pwf). Con pwf constante y tasa variable es una
**aproximación de forma PSS**, no solución exacta de difusión transitoria.
No determina el comienzo de PSS ni describe flujo bilineal temprano. t=0 es
el origen elegido dentro del cierre, no una matriz inicialmente uniforme.
S>0 total se declara explícitamente; no se multiplica de nuevo por caras/alas.
Si se justifica S=4LHh*phi*c_eff, corresponde al llamador hacerlo coherente.

Presiones medias y de fondo en Pa absolutos, 0<=pwf<=pi. Tasa y acumulado son
m³/s y m³ a condiciones de yacimiento, en una base fija compatible con S. No
son stock-tank ni se añade B, correlación PVT, acuífero o cambio de fase. Se
conservan orden/repetidos, tiempos fraccionarios no negativos, entrada vacía,
pi=pwf y errores MaterialBalanceError del núcleo público.

## Errores y exclusiones

FracturedRectanglePSSError(ValueError) expone `code`:

| code | condición |
| --- | --- |
| unsupported_context | hipótesis diferentes del rectángulo declarado |
| unsupported_units | etiquetas distintas de m2/m3/m/Pa*s |
| invalid_<campo numérico> | tipo, finitud o positividad inválidos |
| aspect_window / conductivity_window | cociente exacto fuera de la ventana |
| resistance_range / productivity_range | R/J infinito o redondeado a cero |

No hay parámetros ignorados de skin: argumentos desconocidos dan TypeError.
Quedan fuera penetración parcial, fractura que termina antes del límite,
altura parcial, anisotropía, pozo desplazado o radio finito, otras fronteras,
múltiples fracturas, apertura con almacenamiento, daño/no-Darcy, interferencia
y todo transitorio. La casilla general permanece parcial.

## Oráculos independientes y verificación

Fixture nueva `cases/pvt-fractured-rectangle-pss.json`: 15 combinaciones de
r=.25/1/4 y c=.01/.1/1/100/1e6. Se generaron con aritmética de 80 dígitos,
cuadratura de integral_0^1 (1-x^a)/(1-x)dx, dividida entre 2*pi, y 200
correcciones positivas. La [identidad integral DLMF 5.9.16](https://dlmf.nist.gov/5.9.E16)
permite verificar psi sin usar la recurrencia/expansión de la implementación.
La cola de 200 correcciones es inferior a 1e-137 en esos casos. Se comparan
con tolerancia relativa 3e-13; no se instala mpmath ni se requiere en las pruebas.

Otra prueba resuelve Poisson en una malla de volúmenes finitos 2D, conectada
a una fractura 1D por conductancias Darcy. No contiene funciones espectrales.
El cuarto de bloque tiene fuente uniforme y descarga q/4; asignar F/2 a su
fractura comparte la conductancia axial entre las dos caras, evitando contarla
dos veces. Gradientes conjugados precondicionados verifican residual absoluto
<1e-9, relativo iterativo 1e-11. Para r=1,c=1 las resistencias sin dimensión en
mallas 12²/24²/48² son .203392606376/.201231243322/.200563451520, hacia el
oráculo .200280535929. Para r=.25,c=.1, el error fino sigue siendo .009765
(aprox. 2.03%); para r=4,c=10 es .00009151. Se exige reducción del error
por un factor <.4 con cada refinamiento, sin afirmar precisión de muchos dígitos
de estas mallas. La singularidad de la esquina pozo/fractura limita la convergencia.

También se comprueban el límite #71, dos caras y dos alas, cotas/monotonía con
conductividad, que la suma de resistencias uniformes no es exacta, invariancia
de r/c por escalado, estados de vida media y conservación del tanque, unidades,
fronteras de la ventana, inmutabilidad, entradas inválidas y productos extremos.

El PR registra SHA exacto, digest de wheel y suite instalada: wheel sin nuevas
deps, venv limpio sin system-site-packages, tests/fixtures fuera del checkout y
`python -I -m unittest discover -s tests -v`. Se ejecuta además el ejemplo público
con -I, verificando importación desde site-packages e identidad del módulo.
No se verifican datos de campo, otras versiones/plataformas, transitorios ni
geometrías excluidas. Ninguna equivalencia histórica queda acreditada.
