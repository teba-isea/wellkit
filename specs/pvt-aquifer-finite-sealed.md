# Difusión radial en un anillo con exterior sellado

## Contrato independiente y fuente

Dos problemas lineales diferentes sobre 1<r<R: presión interior fija produce
**acumulado adimensional Wd**; caudal interior fijo produce **caída de presión
adimensional en r=1**. Exterior impermeable en ambos. No son el mismo observable,
ni se obtiene uno invirtiendo punto a punto el otro.

Fuente primaria pública: A.F. van Everdingen y W. Hurst (1949), *The Application
of the Laplace Transformation to Flow Problems in Reservoirs*, Transactions AIME
186, 305–324, [DOI 10.2118/949305-G](https://doi.org/10.2118/949305-G),
[PDF público legible](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_19C/P620_19C_Reading_Portfolio_%28Refs%29/12_SPE_949305-G_%28van_Everdingen_Hurst%29.pdf).
Se verificaron las definiciones de las secciones II/IV, el límite temprano de VI,
el borde sellado y las transformadas de VII, y visualmente Tables II–III en
páginas impresas 315–316. VII-11–13, página 321, permiten cotejar la solución
tardía del modo de caudal. Las tablas solo reciben la comparación agregada
indicada al final; no son fixtures ni datos de ajuste.

Se supone medio radial homogéneo, monofásico ligeramente compresible, propiedades
constantes y Darcy lineal. No hay gravedad, almacenamiento/daño de pozo, variación
PVT ni cambio de fase. Esta entrega solo cubre el anillo sellado y los dos
escalones unitarios declarados; no acredita una familia general de acuíferos.
No modifica otros módulos, TODO, índice, dependencias o infraestructura.

## Normalización y condiciones de borde

Usar un sistema dimensional coherente: radio interior a>0, radio exterior Ra,
espesor h, k, mu, porosidad phi y compresibilidad/almacenamiento efectivo c_t
constantes positivos. El cliente resuelve esos datos físicos; esta API solo
recibe r, R y t_D adimensionales:

```
r=radio/a; R=radio_exterior/a
t_D=k*T/(phi*mu*c_t*a²)                 (sin factor 4)
u_t = (r*u_r)_r/r; u(r,0)=0; u_r(R,t)=0
```

**pressure_step**: u=(p_initial-p)/Delta_p, Delta_p>0 constante,
u(1,t>0)=1. El salto en el borde en t=0 no es una masa inicial:

```
Wd(t)=integral_1^R r*u(r,t)dr
Wd'(t)=-u_r(1,t)
W(T)=2*pi*phi*c_t*h*a²*Delta_p*Wd(t_D)
mean_drawdown_D=Wd/C; C=(R²-1)/2
```

W es volumen a condiciones de yacimiento en una base fija compatible con el
almacenamiento. No es stock-tank ni requiere un factor de volumen inferido.

**constant_rate**: q>0 total constante hacia el pozo desde T=0,
u=2*pi*k*h*(p_initial-p)/(q*mu), u_r(1,t)=-1:

```
P_D(t)=u(1,t)
integral_1^R r*u(r,t)dr=t_D
mean_drawdown_D=t_D/C
```

El factor 2*pi ya cuenta toda la circunferencia; no se multiplica de nuevo por
caras. El volumen retirado es q*T; P_D es presión normalizada, no ese volumen.
La normalización no se estima ni se ajusta con las tablas. La API no convierte
unidades y no puede detectar tiempo físico etiquetado erróneamente como t_D.

## Controles analíticos derivados

La conservación y el principio del máximo dan 0<=Wd<=C y Wd→C. En el modo de
caudal, la media crece exactamente con pendiente 1/C=2/(R²-1). Para el régimen
tardío escribir u=t_D/C+v(r), con media de v igual a cero:

```
A=R²-1
v'(r)=(r²-R²)/(A*r)
v(r)-v(1)=(r²-1)/(2*A)-(R²/A)*log(r)
I(R)=v(1)=R^4*log(R)/A²-(3*R²-1)/(4*A)
P_D(t_D)=t_D/C+I(R)+transitorios decrecientes
```

La prueba integra numéricamente el perfil logarítmico para comprobar I(R),
independientemente de la expresión cerrada. Para tiempo pequeño frente a la
escala del borde exterior, ambos observables tienen término principal
2*sqrt(t_D/pi). El término siguiente difiere por modo: este límite no es una
fórmula exacta para tiempos finitos. Las pruebas comprueban la aproximación
progresiva al reducir t_D hasta .001; allí la diferencia relativa es inferior
a 1.5%, incluyendo la tolerancia numérica del núcleo.

## Método y criterio de convergencia

Biblioteca estándar, sin funciones especiales externas. Volúmenes finitos en
anillos de paso radial uniforme: centro c_i, masa m_i=dr*c_i, conductancia
entre centros g_i=1/log(c_(i+1)/c_i). En presión fija se añade la conductancia
interior 1/log(c_0); en caudal fijo se añade una fuente unitaria, sin conductancia
hacia un reservorio de presión. En el exterior no se añade flujo ni presión fija.

La matriz simétrica M^-1/2 L M^-1/2 es tridiagonal. Se localizan autovalores
por conteos de Sturm y bisección; se refinan por disparo conservativo de flujo
con derivada analítica para Newton. Se rechazan raíces no fiables; se exige además residual normalizado del sistema
<=1e-7*max(1,lambda). Los vectores
se normalizan con la masa de anillos. En caudal se separa el modo cero exacto;
no se divide por un autovalor próximo a cero.

```
presión: Wd=C-sum a_n*exp(-lambda_n*t), a_n>=0, sum a_n=C
caudal:  P_D=t/C+I_mesh-sum b_n*exp(-lambda_n*t), b_n>=0
```

I_mesh se obtiene de la solución estacionaria discreta con media nula y la
reconstrucción logarítmica de la media celda interior. Converge hacia I(R);
no se fuerza el intercepto continuo ni una fila de tabla en la solución discreta.
Su reconstrucción tiene un salto de media celda a tiempo cero en una malla
finita; la API define el valor inicial exacto cero y solo evalúa tiempos positivos
a partir de .001, sujetos a convergencia de malla.

Se acota la cola del espectro **discreto** por peso total positivo multiplicado
por exp(-lambda_siguiente*t_min). Se refina la malla 32,64,128,..., como máximo
1024 celdas. Hacen falta al menos tres niveles; en cada muestra el cambio entre
las dos últimas mallas más ambas colas debe ser <=atol+rtol*abs(respuesta), y
el cambio debe contraerse (factor .6, con margen de redondeo .05 de la tolerancia).
Se devuelve la malla fina, sin extrapolación ni recorte a un benchmark.

La cola es una cota matemática para la descomposición discreta exacta; no incluye
el redondeo del cálculo espectral. El cambio de malla es una **estimación
observada**, no una cota rigurosa del error continuo. Los diagnósticos informan
ambos por separado. No se garantiza un número universal de cifras físicas.
Si las tolerancias o presupuestos no se satisfacen, toda la llamada falla.

## API y dominio numérico propio

```python
from petro_methods._kernels.pvt.aquifer_finite_sealed import sealed_annulus_response

wd = sealed_annulus_response([0, .1, 1, 10], radius_ratio=2,
                             mode='pressure_step')
pd = sealed_annulus_response([0, .1, 1, 10], radius_ratio=2,
                             mode='constant_rate')
assert wd.quantity == 'cumulative_influx_D'
assert pd.quantity == 'pressure_drop_D'
assert wd.capacity_D == 1.5
for result in (wd, pd):
    print(result.quantity, result.cells, result.mesh_change_D)
    for row in result.samples:
        print(row.time_D, row.response_D, row.mean_drawdown_D)
```

R entre 1.5 y 3 inclusive; t_D=0 o .001<=t_D<=100. Es una ventana propia de
verificación y coste numérico, no un rango empírico publicado. No se calcula
R→1, R→infinito ni se cambia la frontera para aceptar entradas fuera del dominio.

atol=3e-5 y rtol=1e-5 por defecto; se admite 1e-10<=atol<=1e-3 y
0<=rtol<=1e-3. max_cells es 128/256/512/1024 (defecto 1024) y max_modes es
entero entre 1 y 128 (defecto 128). Una tolerancia admisible puede exceder la
capacidad del presupuesto: eso produce error de convergencia, no una respuesta
con precisión fingida. No se extrapola a tiempo positivo inferior al mínimo.

Entradas numéricas int/float Python finitas, sin bool, texto, subtipos ni conversiones
implícitas. Las filas de salida y el resultado son inmutables. Se conserva orden
y repetidos, sin mutar el iterable; vacío y tiempos todos cero devuelven estados
analíticos sin malla. Un iterable ausente o no iterable conserva TypeError Python.
quantity identifica la magnitud; response_D tiene ese significado y
mean_drawdown_D corresponde a la normalización de **su propio modo**.
capacity_D y los diagnósticos rate_late_slope_D/rate_late_intercept_D describen
el anillo; estos últimos son del modo de caudal aunque se consulte presión.
No se expone el campo espacial ni la derivada singular inicial.

SealedAnnulusError(ValueError) expone code:

| code | condición |
| --- | --- |
| invalid_radius_ratio / invalid_time | tipo o finitud inválidos |
| radius_window / time_window | fuera de la ventana declarada |
| unsupported_mode | condición interior distinta de las dos admitidas |
| invalid_tolerance / invalid_budget | tolerancia o presupuesto inadmisible |
| eigensystem_not_converged | raíz o vector numérico no fiable |
| spectral_not_converged | presupuesto de modos insuficiente para la cola |
| mesh_not_converged | presupuesto de malla insuficiente para el criterio |

No hay null, resultados parciales, conversión a otro borde, ajuste de parámetros,
historias variables, superposición, acuífero abierto ni selección general de casos.

## Oráculos sintéticos y cotejo público honesto

[Fixture sintético independiente](cases/pvt-aquifer-finite-sealed.json): 24
referencias para R=1.5/2/3, t_D=.001/.1/1/10 y ambos modos, generadas por inversión
Talbot de las transformadas de Laplace con mpmath ya disponible como herramienta
de investigación; no es dependencia de la biblioteca o pruebas. Con z=sqrt(s):

```
N=K1(R*z)*I0(z)+I1(R*z)*K0(z)
D=I1(R*z)*K1(z)-K1(R*z)*I1(z)
Pbar=N/(s*z*D); Wbar=D/(s*z*N)
Pbar*Wbar=1/s³                         (relación en Laplace, no en tiempo)
```

No se importó el módulo para generar las referencias. Talbot grado 24, con
40 dígitos solicitados, se redondeó a 16 cifras significativas sin afirmar
exactitud de 40 dígitos. Tres controles a grado 36 (presión: R3/t.5 y R1.5/t.1;
caudal: R3/t1) cambiaron menos de 9e-17. Otra resolución por diagonalización
tridiagonal independiente comprobó refinamientos de 128 a 1024 celdas frente
a la inversión; ambas formulaciones convergen al mismo resultado. El mayor
error del refinamiento 1024 en esos 24 casos es aproximadamente 8.51e-6.

Las [pruebas](../tests/test_pvt_aquifer_finite_sealed.py) usan la API pública,
los oráculos de Laplace, capacidad, pendiente/intercepto, el límite temprano,
conservación por otra integración temporal explícita de flujos, ambos tipos de
presión media, orden/repetidos, no mutación y errores de presupuesto/dominio.
La integración explícita es una comprobación separada de conservación y
consistencia de malla gruesa, no la fuente de las referencias de 16 cifras.

Cotejo visual de Tables II–III: solo se conservan selectores y diferencias
agregadas; no se transcriben filas ni se usan como expectativas de pruebas.
Se comparó con una malla independiente de 2048 celdas, sin modificar la escala:

| Tabla/modo | Selectores (R; tiempos t_D) | Diferencia absoluta máxima | RMS de diferencias | Dentro de media unidad de .001 |
| --- | --- | --- | --- | --- |
| II / presión | 1.5: .05/.1/.2; 2: .1/.5/1; 3: .5/1/3 | .001327545 (R3,t.5) | .000602596 | 5 de 9 |
| III / caudal | 1.5: .1/.3/.6; 2: .3/1/3; 3: .6/1/3 | .000498302 (R3,t1) | .000299400 | 9 de 9 |

La Tabla II no se reproduce uniformemente a la última cifra impresa: cuatro
selectores exceden media unidad de .001, y el máximo supera una unidad. No se
atribuye una causa no demostrada ni se amplía la tolerancia para ocultarlo.
El núcleo se fundamenta en conservación y en la concordancia independiente de
PDE/Laplace, no en paridad tabular. Ese límite de cotejo queda explícitamente
abierto. La Tabla III cumple el umbral de redondeo en los selectores indicados,
sin afirmar que todos sus valores o radios estén cubiertos.

La entrega registra SHA, digest de wheel y suite instalada en venv limpio con
Python -I fuera del checkout. No verifica campo, no linealidad, otras fronteras,
otros sistemas/Python ni compatibilidad con otras implementaciones.
