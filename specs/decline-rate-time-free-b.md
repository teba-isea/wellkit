# Ajuste tasa–tiempo con b buscado y error común de tasa

## Alcance y fuentes

Base `e2a4c5038ed0a5c125a2640c31d163e69f7c4f53`, biblioteca estándar Python >=3.11.
Añade una API separada; conserva sin cambios el ajuste transformado con b fijo y
los demás módulos Arps. La casilla L11, `Ajuste clásico tasa–tiempo en las familias
y restricciones cotejadas.`, **permanece parcial**. Este PR busca b en un dominio
acotado mediante una malla explícita y perfila q0 analíticamente usando error de
tasa. No afirma un mínimo continuo certificado ni cubre restricciones históricas
no especificadas aquí. No cambia TODO, infraestructura o dependencias.

Fuentes históricas/públicas consultadas:

- [Arps, 1945, Analysis of Decline Curves, SPE-945228-G](https://doi.org/10.2118/945228-G):
  contexto histórico de relaciones tasa–tiempo, acumulado y declinación. Se consultó
  su descripción bibliográfica/abstract, no implementación o datos de proveedor.
- [Shirman, 1998, Universal Approach to the Decline Curve Analysis](https://doi.org/10.2118/98-50):
  su abstract distingue exponencial, hiperbólica y armónica y describe un enfoque
  por derivadas. **No se implementa ese enfoque** ni se atribuye este objetivo a él.
- [Resumen histórico tasa–tiempo](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/dca-schedule-closure/tests/final-ratetime/summary.json),
  ref `47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef`: declara 828 casos y 7057
  comparaciones, sin especificar aquí todas las restricciones/objetivos.

No se copiaron código, selectores, datos o salidas por caso. No se busca paridad
con UI o los 828 casos. La optimización y el diagnóstico siguientes son un
contrato nuevo y autónomo sobre datos sintéticos.

## Entrada, dominio físico y unidades

```python
from petro_methods.decline.classic_rate_time_free_b import fit_rate_time_free_b
model = fit_rate_time_free_b([(0,12.3), (1,9.2), (4,5.6), (8,2.8)],
    anchor=0, reference_rate=12, rate_bounds=(1,20), decline_bounds=(0,0.5),
    b_bounds=(0,1), decline_steps=8, b_steps=8,
    profile_atol=1e-12, profile_rtol=0, missing="raise")
assert model.b == 0.5 and model.decline == 0.25
predictions = model.rates([0,1,4,8])
```

`fit_rate_time_free_b(pairs, *, anchor, reference_rate, rate_bounds,
decline_bounds, b_bounds, decline_steps, b_steps, profile_atol, profile_rtol,
missing)` recibe pares explícitos `(tiempo, tasa instantánea)` de una serie. No
usa volúmenes mensuales, tasas medias integradas, fechas o datos de sesión.
Permite orden arbitrario, tiempos dispersos y repetidos; cada fila completa pesa
igual, sin ponderar por duración, comprimir huecos o fusionar observaciones.

Tiempo y anchor comparten unidad, tasas y reference_rate otra, D usa inversa de
la unidad temporal y b es adimensional. El cliente resuelve unidades/identidades;
no se convierten porcentajes efectivos, calendario o restricciones de otra API.
q0 es tasa exactamente en anchor; no se ajusta anchor y puede preceder al primer
punto. Todos los tiempos no-null deben ser >=anchor, incluso si su tasa falta.

Numéricos int/float Python exactos, excluidos bool/subtipos, finitos y dentro del
rango float. Rechaza cadenas, NaN, infinitos y enteros fuera de rango. Se conserva
el valor exacto de cada int o float binario como Fraction. None representa
faltante; `missing="omit"` omite el par entero y `"raise"` falla. Valida ambos
valores no-null antes de omitir: datos inválidos no quedan ocultos por un null.

Tasas observadas **cero son medidas y se incluyen**, a diferencia del objetivo
logarítmico de la API anterior; tasa negativa se rechaza. Se exige al menos tres
pares completos y tres tiempos distintos para evitar ofrecer un ajuste libre de
tres parámetros con menos soporte. Esa condición es necesaria, no suficiente
para identificación práctica. Se aplica también con D o q0 fijados.

Límites obligatorios y finitos:

- `rate_bounds=(qmin,qmax)`: 0≤qmin≤qmax y qmax>0. Son límites de q0, no recortes
  de cada dato. q0=0 está permitido y activa falta de identificación de D y b.
- `decline_bounds=(Dmin,Dmax)`: 0≤Dmin≤Dmax. Igualdad fija D.
- `b_bounds=(bmin,bmax)`: 0≤bmin<bmax≤1. Debe haber un intervalo real para b;
  para b fijo puede usarse la API anterior, con su **otro criterio** de error.

El dominio numérico se limita explícitamente a Dmax*max(t−anchor)≤600. Así todas
las formas de decaimiento evaluadas en la muestra son positivas y representables
como float. Se valida **toda la caja** antes de buscar; no se saltan candidatos
fallidos ni se amplía el dominio automáticamente. Ejes extremos pueden ser válidos
si su D está escalado coherentemente. No admite crecimiento (D<0), b>1 o cambios
de régimen; no es una selección automática de familia.

## Modelo y objetivo comparable para todo b

Para τ=t−anchor y g(D,b,τ):

- b=0: g=exp(−Dτ).
- b>0: g=(1+bDτ)^(−1/b).
- q(t)=q0*g, siempre con el mismo significado de tasa instantánea.

El objetivo común es L=Σ[(q_observado−q0*g)/qref]². qref es un escalar positivo
fijo para **todos** los candidatos, no la tasa predicha ni una función de b.
Dividir por qref² solo cambia la escala de SSE en tasa original: no cambia su
mínimo. El ruido se pesa igualmente en tasa, sin pesos relativos por observación.
No compara SSE de ln(q) y q^(−b), ni usa sus valores para clasificar familia.
Si el cliente cambia unidades de tasa y escala también qref/límites, L conserva
su significado. R² o incertidumbre no se infieren de L.

Por cada (D,b), normaliza y=q_observado/qref y a=q0/qref. La solución exacta del
subproblema cuadrático es a*=Σ(g*y)/Σ(g²), limitada al intervalo
[qmin/qref,qmax/qref]. Esta proyección es el mínimo analítico en q0, no clipping
posterior de una solución de tres parámetros. Calcula L con ese mismo a.
La suma de cuadrados se resuelve racionalmente sobre g float; las razones y
sumatorios no necesitan caber en float. L y q0 quedan como Fraction.

Para evaluar g establemente alrededor de b=0, usa
exp(−Dτ*[log1p(u)/u]), u=bDτ, con cociente 1 cuando u redondea a cero. Es el
límite continuo de la fórmula, no una decisión de clasificación. Las funciones
transcendentes son float; la aritmética racional posterior no recupera información
que estas ya hayan redondeado. No se promete reproducibilidad bit a bit entre
libm/plataformas.

## Búsqueda explícita y resolución

`decline_steps` y `b_steps` son números de **subintervalos uniformes**, enteros
exactos entre 1 y 500. Se incluyen ambos extremos, sin semillas aleatorias,
inicialización oculta o refinamiento implícito. El producto nominal
(decline_steps+1)*(b_steps+1) debe ser ≤250000; este control es conservador incluso
si D está fijado. Si Dmin=Dmax evalúa un solo D por b. El cliente controla el
coste y la resolución; no se silencian presupuestos excedidos.

Se enumeran todos los puntos racionales Dmin+i*(Dmax−Dmin)/decline_steps y
bmin+j*(bmax−bmin)/b_steps. Por cada b se conserva el menor L entre los D, con
empates exactos por menor D y luego q0. Entre esos perfiles escoge menor L,
menor b, menor D y luego q0. Los empates se deciden de modo reproducible, sin
interpretar que el menor b sea una familia preferida.

El mínimo es global **en esa malla y con q0 perfilado**, no en el rectángulo
continuo D/b. Un óptimo fuera de la malla puede quedar mejor. Una malla anidada
más fina no empeora el mínimo calculado, pero puede dejarlo igual; ni mejora ni
estabilidad entre dos mallas certifican identificación, convergencia continua,
error en parámetros o confianza estadística. No se reporta un success continuo,
Hessiano, intervalo de confianza o probabilidad de modelo. Este límite es parte
del resultado público mediante el diagnóstico `grid_minimum_only`.

## Perfil y diagnóstico de identificación

`profile_atol` y `profile_rtol` son no negativos, finitos y explícitos. Define
T=profile_atol+profile_rtol*abs(Lmin). Son tolerancias numéricas de comparación
de **este objetivo normalizado**, sin calibración estadística. Un b de la malla
es cercano si su mínimo perfilado satisface L≤Lmin+T.

Retorna dataclass inmutable `FreeBFit` con anchor, reference_rate, initial_rate,
decline, b y loss como Fraction; b_step y decline_step registran separación de
malla. `profile` es tupla ordenada de `ProfilePoint(b, decline, initial_rate, loss)`
para **cada b**: es perfil sobre D discreto, no una verosimilitud perfilada continua.
`near_b_bounds` son el menor y mayor b cercanos; si hay grupos separados, los
valores intermedios pueden no ser cercanos, por lo que debe conservarse profile.
No es un intervalo de confianza.

`active_constraints` enumera igualdades exactas con rate_lower/rate_upper,
decline_lower/decline_upper y b_lower/b_upper. Límites iguales de q0/D pueden
activar ambos. `diagnostics` puede contener:

| Diagnóstico | Significado limitado a esta búsqueda |
| --- | --- |
| grid_minimum_only | Siempre: ninguna certificación del mínimo continuo |
| constraint_limited | Solución toca un límite; no prueba óptimo interior ni identificación |
| zero_rate_unidentified | q0=0 hace D y b no identificables por tasas |
| zero_decline_b_unidentified | D=0 hace b no identificable por tasas |
| flat_b_profile | Todos los b muestreados están dentro de T del mínimo |
| b_unresolved_at_tolerance | Más de un b muestreado está dentro de T |
| separated_b_alternatives | Hay al menos dos grupos cercanos separados por b no cercanos |

Frontera activa no demuestra por sí sola falta estadística de identificación;
indica que los límites condicionan la inferencia y no permite afirmar una solución
interior. Perfil plano/ambiguo es una advertencia numérica sobre las resoluciones
y tolerancias elegidas; no sustituye análisis de ruido, diseño de experimento o
incertidumbre. Un solo b cercano tampoco prueba identificación real.
`count`, `omitted` y `grid_evaluations` registran pares usados, pares incompletos
omitidos y puntos D/b evaluados. No hay datos/resultados globales de sesión.

## Predicción, errores y límites abiertos

`model.rates(times)` devuelve floats en el orden solicitado, con repeticiones y
queries vacíos permitidos. Valida t≥anchor y D*(t−anchor)≤600 usando D elegido;
permite extrapolación del modelo en ese dominio, sin garantía de aplicabilidad
física. Para q0=0 devuelve cero válido. Si un q positivo calculado racionalmente
se redondea a cero al exportar, falla con `prediction_out_of_range`, sin presentar
un cero artificial. Las predicciones float pueden tener redondeo diferente del
residuo racional interno, que usa g float y amplitud racional.

Errores ValueError con texto estable: `invalid_number`, `invalid_reference_rate`,
`invalid_bounds`, `invalid_grid_steps`, `grid_budget_exceeded`,
`invalid_profile_tolerance`, `invalid_missing_policy`, `time_before_anchor`,
`negative_rate`, `incomplete_pair`, `insufficient_points`,
`unidentifiable_time_axis`, `scaled_time_out_of_range`, `prediction_out_of_range`.
Valida opciones antes de datos; cada par antes de omitir. Filas mal formadas o
iterables rotos conservan errores Python. No muta entradas ni devuelve resultados
parciales tras error. Constructores dataclass no validan instancias manuales.

Tiempo O(n*N_D*N_b) y aritmética racional potencialmente costosa; materializa filas
y perfil. No hay dependencias nuevas, ajuste de meses integrados, pesos variables,
parámetros acoplados adicionales o restricciones históricas completas. Quedan
abiertos óptimos continuos certificados, b>1, otros criterios/restricciones,
cortes por régimen y equivalencia con evaluadores/UI/828 casos. L11 sigue parcial.

## Oráculos y verificación

[cases/decline-rate-time-free-b.json](cases/decline-rate-time-free-b.json) contiene
perfiles sintéticos constantes generados por un oráculo independiente Decimal de
60 dígitos: usa exp o potencia directa (1+bDt)^(−1/b), proyección de q0 y sumas en
Decimal. Las pruebas incluyen ese oráculo reproducible, sin llamar a la función
probada para generar expectativas.

El caso exacto q0=12,D=1/4,b=1/2 en t=[0,1,4,8] da tasas [12,256/27,16/3,3].
El caso con ruido [12.3,9.2,5.6,2.8] en los mismos tiempos elige b=1/2,D=1/4 en
la malla declarada, q0≈12.077541466768448 y L≈0.001868146447105822.
Se cotejan **todos** los b del perfil, no solo el ganador. Hay pruebas de frontera,
parámetros fijados, perfiles planos, alternativas separadas, constante/cero,
refinamiento, datos dispersos, unidades, ejes extremos/rechazo y API anterior.

El PR registra SHA exacto, hash del wheel y resultados separados de suite completa
desde fuente y suite instalada. El wheel se instala sin dependencias en venv nuevo,
con copias externas de tests/specs y Python -I fuera del checkout. Se comprueba
importación desde site-packages sin fuente en sys.path. No se verifica software
proveedor, otras versiones Python, sistemas operativos o confianza estadística.
