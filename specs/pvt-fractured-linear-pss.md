# Fractura ideal entre dos losas cerradas: productividad lineal PSS

## Estado y alcance

Entrega **parcial** de «Pronóstico físico para geometría fracturada en los casos
cotejados»: una fractura plenamente penetrante, conductividad infinita, presión
uniforme y dos losas homogéneas, monofásicas, cerradas e iguales, con flujo lineal
perpendicular. Se deriva resistencia de Darcy y presión media a partir del perfil
triangular especificado; se compone el balance público #59 con J derivado y S
**total explícito**. No se toca vertical, horizontal, PSS_MB, TODO ni infraestructura.
Solo biblioteca estándar; sin código/datos recuperados o de proveedor.

No cubre conductividad finita, caída de presión dentro de la fractura, penetración
parcial, forma rectangular con drenaje parcial, alas/fracturas múltiples, flujos
bilineal/pseudorradial, interferencia, heterogeneidad ni transitorios de difusión.
No se atribuye cobertura a escenarios recuperados no cotejados. Para ampliar la
casilla se necesitan contratos geométricos y oráculos independientes de esas
otras configuraciones; no se extrapola una corrección por su nombre. No hay skin:
no se traslada el skin radial ni se añade una resistencia ad hoc a esta geometría.

## Derivación desde el perfil impuesto

A es el área de flujo de **cada cara/lado** [m²], L la distancia desde la fractura
hasta el límite exterior cerrado de **cada losa** [m]. El bloque completo tiene
dos volúmenes geométricos A*L, total 2*A*L. A no es la suma de las dos caras, ni
L el ancho de ambas losas. No se vuelve a multiplicar por dos alas de fractura.
El llamador declara A y L; no se infieren de un rectángulo parcialmente drenado.

k>0 [m²] es la permeabilidad normal constante y mu>0 [Pa*s] la viscosidad
constante. x=0 está en la fractura y x=L en el límite exterior. q_side(x) [m³/s]
es positivo **hacia** la fractura; el componente de Darcy en dirección +x es
negativo. Se desprecia gravedad en esa dirección, multifase y no-Darcy:

```
q_side(x) = q_side(0) * (1-x/L),  0<=x<=L
q_side(L)=0
q_side(x) = (k*A/mu) * dp/dx
p(x)-pf = (mu*q_side(0)/(k*A)) * (x-x²/(2L))
```

La presión media de las dos losas iguales, con sección/propiedades uniformes,
es la misma media 1D de cualquiera de ellas:

```
p_bar = [2*A*integral_0^L p(x) dx]/(2*A*L)
p_bar-pf = (mu*q_side(0)/(k*A*L)) * integral_0^L (x-x²/(2L)) dx
         = (mu*q_side(0)/(k*A)) * (L/2-L/6)
         = q_side(0) * mu*L/(3*k*A)
R_side = mu*L/(3*k*A)                                  [Pa*s/m³]
```

Conductividad infinita y ausencia de resistencia adicional implican pf=pwf.
Los dos lados tienen el mismo salto de presión y se conectan **en paralelo**:

```
q_total = q_side(0)+q_side(0) = 2*q_side(0)
R_total = (p_bar-pwf)/q_total = R_side/2 = mu*L/(6*k*A)  [Pa*s/m³]
J_total = 1/R_total = 6*k*A/(mu*L)                     [m³/(Pa*s)]
```

Usar la presión del borde p(L) en vez de p_bar daría otra resistencia (3/2 de
la correcta para esta media). Tampoco corresponde usar una tasa constante en
x para un bloque cerrado en este perfil PSS. Los factores 1/3 y 2 provienen de
la integración/media y de dos caudales en paralelo, respectivamente.

La ley constitutiva de Darcy presión–flujo puede consultarse en la investigación
primaria pública [Nordbotten et al. (2007), *Interpretation of macroscale variables
in Darcy's law*, ecuación 1](https://agupubs.onlinelibrary.wiley.com/doi/full/10.1029/2006WR005018).
La resistencia anterior se deriva aquí del perfil y las fronteras declaradas;
no se atribuye a esa fuente una solución de fracturas ni se toman sus datos.

## Composición dinámica y significado de PSS

La resistencia anterior es un cierre espacial pseudoestacionario instantáneo,
no una solución transitoria del campo de presión. Se impone el perfil de flujo
especificado para derivar la relación entre media y presión de fractura. Al
componerlo con un tanque cuya tasa cambia, se usa una aproximación de forma
PSS con productividad constante; **no se afirma que el perfil resultante sea
una solución exacta de la ecuación de difusión con pwf constante**.
No se predice cuándo empieza a ser válido PSS. t=0 significa origen del cierre
ya elegido, no inicio físico de producción ni estado espacial uniforme inicial.

Se llama directamente a `pss_material_balance` de #59 con:

```
S_total*dp_bar/dt = -q_total
q_total = J_total*(p_bar-pwf)
N(t) = S_total*(pi-p_bar(t))
p_bar(t) = pwf+(pi-pwf)*exp[-(J_total/S_total)*t]
q_total(t) = J_total*(pi-pwf)*exp[-(J_total/S_total)*t]
N(t) = S_total*(pi-pwf)*(1-exp[-(J_total/S_total)*t])
```

S_total [m³/Pa] se suministra explícitamente para **ambas losas juntas**. No se
multiplica por dos, no se infiere de A/L y no se identifica con volumen geométrico.
Si un modelo de almacenamiento compatible justifica S=2*A*L*phi*c_eff, el cliente
puede declararlo; phi/c_eff no se estiman aquí. Aumentar A/L puede exigir revisar
S de forma coherente. El código no lo cambia silenciosamente.

pi y pwf son Pa absolutos; pi es presión **media**, no presión del borde. N es
volumen extraído desde t=0, en m³ a condiciones de yacimiento en una base fija
compatible con S y la tasa. No es volumen inicial de petróleo ni stock-tank m³.
No se introduce B, conversión a superficie o correlación PVT. Propiedades y fase
constantes en todo el rango de presión son hipótesis del llamador. Sin acuífero,
inyección, presión de fondo variable, límites económicos o factores ajustados.

## API y unidades explícitas

```python
from math import log
from petro_methods._kernels.pvt.fractured_linear_pss import FracturedLinearPSS

geometry = FracturedLinearPSS(
    permeability_m2=1e-13, area_per_side_m2=1000, half_spacing_m=100,
    viscosity_pa_s=0.001,
    context='closed_equal_slabs_infinite_conductivity_linear_pss',
    permeability_unit='m2', area_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
J = geometry.productivity_m3_per_pa_s
S = 0.001  # almacenamiento total, m3/Pa, declarado por el llamador
rows = geometry.forecast(
    [0, S/J*log(2), S/J*log(4)],
    initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=S, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
print(J, geometry.resistance_pa_s_per_m3)
for state in rows:
    print(state.time_s, state.average_pressure_pa, state.rate_m3_per_s, state.cumulative_m3)
```

FracturedLinearPSS es inmutable. Expone resistencia por lado, resistencia total
y productividad total con sufijos SI. El contexto debe ser exactamente el
indicado: declaración de hipótesis, no detección automática. Etiquetas de
geometría exactamente m2/m2/m/Pa*s. No se convierten mD, ft², ft o cP. Las
etiquetas no detectan un número incorrectamente rotulado por el cliente.

Cada dimensión/propiedad es int/float Python finito positivo; no bool, subtipos,
None o texto. k=0, A=0, L=0 o mu=0 no son una losa de resistencia finita y se
rechazan. No se simula impermeabilidad por subdesbordamiento de J.

Forecast exige S>0, 0<=pwf<=pi y etiquetas Pa/m3/s; hereda los estados inmutables,
orden/repetidos/tiempos vacíos y validación completa de #59. Los tiempos son
segundos transcurridos no negativos, incluidos fraccionarios, no fechas/meses.
Con pi=pwf devuelve presión constante y tasa/N cero. No duplica las fórmulas
dinámicas ni los comportamientos singulares del núcleo en este módulo.

## Rango y errores

La resistencia y J se forman como cocientes racionales exactos de los floats
suministrados antes de convertirlos: productos intermedios enormes/pequeños no
borran un resultado representable. Se exige R_side, R_total y J_total positivos
finitos representables. El redondeo final binary64 no acredita precisión física.

FracturedLinearPSSError(ValueError) expone code:

| code | Condición |
| --- | --- |
| unsupported_context | Contexto distinto del caso de dos losas ideales |
| unsupported_units | Etiquetas geométricas distintas de SI declarado |
| invalid_permeability_m2 / invalid_area_per_side_m2 / invalid_half_spacing_m / invalid_viscosity_pa_s | Tipo, finitud o positividad inválida |
| resistance_range | Resistencia por lado/total desbordada o redondeada a cero |
| productivity_range | J desbordado o redondeado a cero |

Se valida contexto, unidades, entradas y rango, antes de construir el objeto.
Los errores de presión/S/tiempos/etiquetas de forecast son MaterialBalanceError
del núcleo público, conservando sus códigos. Omitir parámetros o suministrar
skin conserva TypeError Python; no hay parámetro de skin ignorado. Los límites
de productos J*H, S*H, exponentes, colas y conservación son los de #59: se pueden
redondear colas a cero y presiones a pwf; no representan un nuevo evento operativo.

## Evidencia independiente y reproducción

`cases/pvt-fractured-linear-pss.json` usa k=1e-13 m², A=1000 m² por lado,
L=100 m, mu=0,001 Pa*s. El oráculo Decimal de 80 dígitos evalúa los momentos del
perfil integrado `int_0^1(y-y²/2)dy=1/3`, no llama al módulo. R_side=333333333,333…,
R_total=166666666,666… Pa*s/m³ y J_total=6e-9 m³/(Pa*s). Con pi=20 MPa,
pwf=10 MPa y S=0,001 m³/Pa, q(0)=0,06 m³/s; a S/J*ln2: p=15 MPa, q=0,03 m³/s,
N=5000 m³; a S/J*ln4: p=12,5 MPa, q=0,015 m³/s y N=7500 m³.

Las pruebas también integran **numéricamente** q_side(x) por trapecios para
obtener p(x), y promedian p con Simpson: oráculo independiente para R/J y dos
caras. Se comprueban presión/tasa/N, conservación, conexión exacta con #59,
k duplicado y escala temporal, A duplicada con S total duplicado explícitamente,
L/mu duplicados, unidades, contextos excluidos, rango y gradiente nulo.
Tolerancia ordinaria 3e-12 relativa/1e-12 absoluta, no cota universal.

Ejecutar suite del checkout; construir wheel sin deps; instalar --no-deps en venv
limpio sin system-site-packages; copiar tests/specs/cases fuera y ejecutar allí
`python -I -m unittest discover -s tests -v`. Ejecutar el bloque público anterior
con -I y verificar site-packages, hash fuente/instalado y Requires-Dist vacío.
El PR registra SHA exacto y digest de wheel. No verificados otros sistemas/Python,
datos de campo, validez monofásica de un fluido real ni las geometrías excluidas.
La casilla general de geometría fracturada permanece parcial.
