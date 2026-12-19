# Revisión cruzada de los dos modos radiales de exterior infinito

Revisión de las APIs públicas integradas por #99 y #106, sin cambiar sus
núcleos ni ampliar sus dominios. Los dos problemas tienen radio interior
finito, exterior infinito, difusión lineal, propiedades constantes y caída
positiva; sus condiciones interiores y magnitudes de salida son distintas.
No es el problema de exterior finito sellado ni una acreditación de la casilla
amplia Wd o de los 13 casos Pressure/Rate.

## Fuente y relación exacta

A.F. van Everdingen y W. Hurst (1949), T.P.2732,
[original TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf).
Se cotejó visualmente VI-31, PDF p.11 (impresa 315), su derivación desde
IV-4/IV-11 y VI-32 en p.12 (impresa 316). PDF SHA256:
`322a7846582e037878c5b5891ce5e1982d9f2a879d130e41f7b74313101a6020`.
Con P=pD, Q=Wd y tiempo adimensional común:

```text
VI-31: integral_0^t Q(t-s) dP(s) = t
       = integral_0^t P'(s)*Q(t-s) ds
Laplace[P] = K0(sqrt(z))/(z*sqrt(z)*K1(sqrt(z)))
Laplace[Q] = K1(sqrt(z))/(z*sqrt(z)*K0(sqrt(z)))
z*Laplace[P]*Laplace[Q] = 1/z²   (P(0)=0)
```

La relación es de convolución, no P(t)=Q(t), Q(t)=1/P(t) ni producto
puntual P(t)*Q(t)=1. Integrándola una vez también se obtiene
`integral_0^t P(s)*Q(t-s) ds = t²/2`; aquí se contrasta directamente
VI-31 en forma de Stieltjes, sin derivar numéricamente P.

## Normalización y unidades

| Modo | Condición en rD=1 | Salida y escala física |
| --- | --- | --- |
| Caudal fijo, #106 | derivada radial pD_r=-1 | P=pD; caída Δp=q*mu*P/(2*pi*k*h) |
| Presión fija, #99 | caída normalizada u=1 | Q=Wd; volumen W=2*pi*phi*c*h*rb²*Δp*Q |

Ambos usan `tD=k*T/(phi*mu*c*rb²)` y estado inicial cero para la caída;
la perturbación tiende a cero en el exterior infinito. En SI: k[m²], T[s],
mu[Pa*s], c[Pa^-1], rb/h[m], phi fraccional, Δp[Pa], q[m³/s] y W[m³].
q y W son a condiciones de yacimiento. No hay B oculto, caudal estándar,
elección de almacenamiento efectivo ni inferencia de propiedades.

Sustituyendo la caída a caudal fijo en la respuesta de presión y usando
VI-31, el acumulado físico es
`W = (q*phi*mu*c*rb²/k)*tD = q*T`.
El test verifica esa cancelación con insumos SI sintéticos explícitos y dos
caudales, usando el intervalo de la convolución. No interpreta pD como volumen
ni suma ambas condiciones de frontera en un mismo problema.

## Cuadratura por monotonía y tratamiento de extremos

[Prueba reproducible](../tests/test_pvt_aquifer_infinite_crosscheck.py), solo
biblioteca estándar y APIs públicas. Tiempos propios t={0.37,3.7,37}, sin
valores de tablas. Los resultados esperados son t por VI-31, no resultados
generados por uno de los núcleos para hacer pasar el otro.

Se corta el intervalo en a=1e-4 y b=t-1e-4. En [a,b], nodos
`s_i=a+(b-a)*sin(pi*i/(2*N))²`, N=128. Se calculan P(s_i), Q(t-s_i)
y los incrementos exactos de los valores evaluados de P. En cada subintervalo,
para los kernels matemáticos monótonos:

```text
Q(t-s_i)*[P(s_i)-P(s_(i-1))]
 <= integral_(s_(i-1))^(s_i) Q(t-s) dP(s)
 <= Q(t-s_(i-1))*[P(s_i)-P(s_(i-1))]
```

No se toma una diferencia finita como aproximación puntual de P'(s), no se
interpola una fila ni se extrapola un núcleo debajo de su dominio. Los
extremos completos se conservan como intervalos:

```text
Q(t-a)*P(a) <= integral_0^a Q(t-s) dP(s) <= Q(t)*P(a)
0 <= integral_b^t Q(t-s) dP(s) <= Q(t-b)*[P(t)-P(b)]
```

P(0)=Q(0)=0; sus derivadas iniciales son singulares, con límite acumulado
plano `P(t),Q(t) ~ 2*sqrt(t/pi)`. Las cotas usan monotonía, no sustituyen el
intervalo inicial por cero ni por una prolongación asintótica. Su aporte
inicial es apreciable (aproximadamente 2.6% del total en t=0.37); no se omite.
La cola usa t-b calculado, evitando asumir una resta decimal exacta en float.

El mismo conjunto de evaluaciones permite sumar N=64 y 128 paneles. Se exige
que ambos intervalos numéricos contengan t, que el ancho relativo final sea
<0.008 y que se reduzca por un factor <0.51 al refinar. Se registra además el
residuo del punto medio, con aceptación absoluta relativa <5e-4. La incertidumbre
de los extremos es el ancho inicial más la cota de cola: relativa <6.1e-6 en
estos tres casos. No se confunde ese ancho pequeño con el error de la suma
interior, que se informa por separado.

**Las desigualdades son matemáticas para funciones exactas.** Se evalúan aquí
con APIs numéricas: pD tiene aceptación previa 2e-9 en sus puntos cotejados y
Wd usa cambio de malla por defecto 1e-4. El máximo de ese diagnóstico también
se registra; no es una cota rigurosa del error de Wd. Por tanto, los intervalos
calculados son evidencia de consistencia/refinamiento, no un encerramiento
certificado que incluya todo redondeo y error de los núcleos. No se ajusta
ningún resultado para colocar t dentro del intervalo.

## Dominios, límites y rechazos

| API | Tiempo positivo admitido | Cero |
| --- | --- | --- |
| `constant_rate_pressure_dimensionless` | [1e-4,1e3] | 0 exacto |
| `wd_infinite_pressure` | [1e-8,1e6] | 0 exacto |

El helper de revisión solo acepta los tres tiempos y 128 paneles anteriores;
no se publica como nueva API de convolución general. Todas sus consultas P
y Q permanecen dentro de sus respectivos dominios, comprobado en la prueba.
Las cotas de los extremos hacen posible revisar VI-31 sin consultar P en
0<s<1e-4. No se afirma una prueba para todo el intervalo de ambas APIs.

Se comprueban ambos extremos positivos de cada API con controles por defecto,
ceros, límite temprano común en t=1e-4 y distinción de salidas en t=1.
Se conserva la asimetría de dominios: Wd admite t=1e-5 y un tiempo apenas
superior a 1e3, mientras pD los rechaza. Ambos rechazan negativos, tiempos
positivos bajo sus mínimos, bool, textos, None, NaN e infinito. No se exige
igualdad de códigos de error de contratos distintos. Se verifica también el
rechazo de presupuesto insuficiente de Wd. No se extiende el límite tardío
de pD más allá de 1e3 ni se identifica como line-source todo tiempo del contrato.

## Reproducción y alcance documental

Con una wheel instalada --no-deps en venv limpio, copiar tests y specs/cases
fuera del checkout y ejecutar con PYTHONPATH inactivo:

```sh
python -I -m unittest discover -s tests -p test_pvt_aquifer_infinite_crosscheck.py -v
```

La suite completa y los ejemplos se ejecutan también contra esa instalación;
SHA de fuente, digest wheel y resultados en el PR. La función interna
`convolution_review` devuelve intervalos, residuo, incertidumbre de extremos
y diagnóstico de malla para registrar la evidencia sin archivos de datos nuevos.
No necesita SciPy, mpmath ni un fixture de tabla.

No se hace un nuevo cotejo de Table I. Los selectores y discrepancias agregadas
del modo de presión fija permanecen en su [ficha](wd-infinite-pressure.md);
la causa de sus discrepancias sigue sin establecerse y ese cotejo no es gold.
La [ficha de pD](pvt-aquifer-rate-pressure.md) mantiene su oráculo sintético.
Esta revisión no resuelve esas discrepancias mediante una identidad forzada.
Sin cambios a núcleos, TODO, índice, dependencias, datos previos ni al problema
finito sellado. No acredita historiales generales, campo, multifase o los demás
casos Pressure/Rate.
