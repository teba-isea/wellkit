# Ajuste clásico sobre tasas instantáneas y tiempos explícitos

## Alcance y evidencia consultada

Base `0e32e4814613aa1c0084703c896c9ebbd5fb142b`, Python >=3.11, biblioteca estándar.
Casilla L11 de TODO.md: `Ajuste clásico tasa–tiempo en las familias y restricciones
cotejadas.` **Permanece parcial.** Este PR aporta ajustes exponencial, armónico
e hiperbólico con b fijo mediante el criterio transformado y las dos restricciones
que se definen abajo. No afirma paridad con todas las familias/restricciones del
cierre, ni que su objetivo coincida con el de un evaluador anterior.

Se consultaron exclusivamente resúmenes descriptivos del repo ofm-recovery en
ref `47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef`:

- [tests/final-ratetime/summary.json](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/dca-schedule-closure/tests/final-ratetime/summary.json):
  declara 828 casos, 7057 comparaciones, cero fallos y cero diferencias de bits.
- [docs/final-validation-summary.json](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/dca-schedule-closure/docs/final-validation-summary.json):
  confirma el grupo rateTime y distingue otros frentes del cierre.
- El encabezado descriptivo de docs/native-regressions-summary.json enumera otros
  grupos; no proporciona aquí un contrato completo de restricciones tasa–tiempo.

Esos conteos no especifican el objetivo ni demuestran la equivalencia de este
ajuste nuevo. No se leyó/copió implementación, selectores ni datos/resultados
por caso del proveedor. El fixture es nuevo y sintético. No se añaden dependencias
ni se modifican otros Arps, TODO o infraestructura.

Como contexto primario de las familias, [Gentry, 1972, Decline-Curve Analysis,
SPE-3356-PA](https://doi.org/10.2118/3356-PA) describe exponencial, hiperbólica y
armónica y el uso semilogarítmico de la exponencial. No se atribuye a ese artículo
el estimador restringido diseñado aquí; las fórmulas y el criterio siguientes
son un contrato autónomo derivado algebraicamente.

## API, pares y unidades

```python
from petro_methods.decline.classic_rate_time import fit_rate_time
model = fit_rate_time([(0, 12), (1, 6), (3, 2.4)], anchor=0, b=1,
                      reference_rate=12, rate_bounds=(1, 30),
                      decline_bounds=(0, 3), missing="raise")
assert abs(model.initial_rate-14) < 1e-12
assert abs(model.decline-19/12) < 1e-12
rates = model.rates([0, 1, 3, 5])
```

`fit_rate_time(pairs, *, anchor, b, reference_rate, rate_bounds, decline_bounds,
missing)` recibe pares numéricos `(tiempo, tasa instantánea)` ya emparejados,
de una sola magnitud/serie. **No** son volúmenes mensuales ni tasas promedio de
un intervalo. No integra volúmenes, no interpreta fechas ni comprime huecos.
Los tiempos pueden ser dispersos, desordenados o repetidos. Cada fila completa
pesa igual: no pondera por duración y no fusiona duplicados.

El cliente declara unidades compatibles: tiempo y anchor en la misma unidad,
q y reference_rate en una unidad de tasa, D en inversa de la unidad temporal.
Ejemplo: t en días, q en m³/día, D nominal en día⁻¹. b y las transformaciones
son adimensionales. No convierte declinación efectiva, porcentajes o calendario.
La tasa inicial se refiere exactamente a anchor, que puede preceder la primera
observación y es fijo; no es un parámetro de inicio ajustable.

Numéricos: int/float Python exactos, sin bool ni subtipos, finitos y dentro del
rango float. Se conservan enteros y floats binarios como Fraction al operar en
ejes/sistemas. None es faltante solo en pares. Rechaza NaN, infinitos y cadenas.
`missing="omit"` omite un par con cualquiera de sus miembros None;
`"raise"` falla. Un cero medido se reconoce como observación, pero **se rechaza**
con `nonpositive_rate`: estas transformaciones exigen q>0 y no pueden usarlo.
No se omite como null ni se convierte a epsilon. También rechaza q<0.
Valores no-null se validan incluso cuando su compañero es None. Un tiempo
anterior a anchor se rechaza incluso si su q falta.

Necesita al menos dos pares completos y dos tiempos distintos; si no falla con
`insufficient_points` o `unidentifiable_time_axis`. Se mantiene este requisito
incluso con parámetros fijados por límites iguales. No produce incertidumbre ni
afirma identificabilidad práctica ante ruido, escasa amplitud temporal o b libre.

## Familias y criterio de error explícito

Para τ=t−anchor ≥0 y D≥0:

- b=0: q(t)=q0*exp(−Dτ), exponencial.
- b=1: q(t)=q0/(1+Dτ), armónica.
- 1e−6 ≤ b <1: q(t)=q0/(1+bDτ)^(1/b), hiperbólica con b **fijo**.

Se rechaza cualquier otro b. El corte explícito 1e−6 evita ofrecer aquí el
límite numérico cercano a cero de la potencia inversa como si fuera una regresión
logarítmica estable. No hay transición automática a exponencial, optimización de
b, búsqueda de familia ni soporte de b>1. La sensibilidad de una transformación
para tasas casi iguales no desaparece con ese corte.

Sea s=max(t−anchor)>0, x=τ/s. La referencia qref>0 es obligatoria y explícita.
Se ajusta una recta y=A+C*x, donde las observaciones transformadas son:

- Exponencial: y=ln(q/qref), A=ln(q0/qref), C=−D*s.
- b>0: y=(q/qref)^(−b), A=(q0/qref)^(−b), C=b*D*s*A.

El objetivo es **Σ(y_observado−A−C*x)²**, sin pesos y sobre el mismo conjunto
completo. No minimiza Σ(q_observado−q_predicho)², error relativo en tasa, error de
volumen ni residuo porcentual. No es el ajuste de volúmenes integrados de otros
módulos Arps. Este criterio supone errores comparables en el espacio transformado;
no se afirma que sean homocedásticos en tasa original ni apropiados para cualquier
histórico. Cambiar b cambia la métrica: no se comparan SSE entre distintas b para
seleccionar automáticamente familia.

Se calcula ln(q/qref) mediante log1p para cocientes cercanos a uno y diferencia
de logaritmos para el resto, evitando cocientes float que desborden. Para b>0
aplica exp(−b*ln(q/qref)); si resulta cero/no finito se rechaza con
`transform_out_of_range`. Transformaciones son float y se conservan después como
Fraction; no se garantiza recuperar distinciones que esas transformaciones hayan
redondeado. El rango temporal se evalúa exactamente, sin un epsilon de rank.

## Límites y solución restringida fundamentada

`rate_bounds=(qmin,qmax)` exige 0<qmin≤qmax finitos en la tasa **inicial q0**,
no en cada observación. `decline_bounds=(Dmin,Dmax)` exige 0≤Dmin≤Dmax finitos
para la declinación nominal inicial. Igualdad fija ese parámetro; no hay límites
implícitos/infinito. Las observaciones pueden quedar fuera de los límites de q0;
no se recortan tasas, tiempos ni observaciones para forzarlas a entrar.

En exponencial la región en (A,C) es el rectángulo:
ln(qmin/qref)≤A≤ln(qmax/qref), −Dmax*s≤C≤−Dmin*s.
En b>0 es el cuadrilátero convexo:
(qmax/qref)^(−b)≤A≤(qmin/qref)^(−b),
b*Dmin*s*A≤C≤b*Dmax*s*A. A siempre es positivo.
Si límites de q distintos colapsan a la misma transformación float, falla con
`collapsed_rate_bounds` en lugar de afirmar que el intervalo se conservó.

Con dos x distintos, la suma de cuadrados es una cuadrática estrictamente
convexa en (A,C). Su único mínimo factible se encuentra en el punto estacionario
interior o en la frontera. La implementación resuelve la regresión sin restricciones
en forma cerrada; la incluye solo si es factible. Después minimiza exactamente
sobre cada uno de los cuatro lados: para P=P0+w*v, calcula
w=Σ[(y−P0·[1,x])*(v·[1,x])]/Σ(v·[1,x])² y lo limita al intervalo [0,1].
Un lado de longitud cero aporta su vértice. Evalúa todos los candidatos y escoge
el de menor SSE; empates exactos usan orden lexicográfico de (A,C).

Esto cubre también límites iguales, segmentos degenerados y esquinas. No usa
iteraciones, tolerancia de convergencia, malla como optimizador o clipping posterior
de parámetros. El recorte de w es la solución analítica del mínimo unidimensional
en un segmento. Optimiza nuevamente A cuando D está limitado y viceversa: limitar
D después de ajustar q0 libre no sería el mismo problema.
Sumas, región y candidatos se calculan racionalmente sobre transformaciones
float, evitando cancelación/desbordamiento intermedio; no hay dependencias nuevas.

## Resultado, predicción y errores

Dataclass inmutable `RateTimeFit`:

- anchor, time_scale, reference_rate, intercept=A y slope=C son Fraction.
- b es float fijo; initial_rate y decline son parámetros físicos float derivados.
- transformed_sse es Fraction del objetivo definido, no error cuadrático en tasa.
- active_constraints enumera igualdades exactas de la solución con rate_lower,
  rate_upper, decline_lower y decline_upper, en ese orden. Un parámetro fijo
  puede activar ambos extremos. No usa una tolerancia para etiquetar límites.
- count cuenta pares completos usados; omitted cuenta pares incompletos omitidos.

La representación autoritativa es (A,C,s,qref,b,anchor), reproducible ante
permutación de filas con los mismos valores de entrada. Los parámetros físicos
float y predicciones incorporan redondeo de log/exp, de modo que su comparación
con límites requiere tolerancia de redondeo; no se fuerza una equivalencia de
bits con otro software ni se presenta precisión exacta en las transformaciones.
Si un D racional positivo se redondea a cero, se rechaza como parámetro fuera de
rango en lugar de presentarlo como D=0.

`model.rates(times)` devuelve tupla de tasas instantáneas float en el orden pedido.
Exige tiempos finitos ≥anchor, permite extrapolación del modelo y queries vacíos.
No asegura aplicabilidad física fuera de los datos, no añade tasa terminal ni
cortes económicos. Evalúa la representación transformada con log/exp; si una
predicción desborda **o subdesborda a cero**, falla con `prediction_out_of_range`.
No devuelve un cero que pueda confundirse con tasa medida. No hay volumen mensual,
pronóstico por calendario, R² implícito, sesgo corregido de logaritmos ni estado global.

ValueError con texto estable: `invalid_number`, `unsupported_b`,
`invalid_reference_rate`, `invalid_missing_policy`, `invalid_bounds`,
`time_before_anchor`, `nonpositive_rate`, `incomplete_pair`, `insufficient_points`,
`unidentifiable_time_axis`, `transform_out_of_range`, `collapsed_rate_bounds`,
`parameter_out_of_range`, `invalid_model_domain`, `prediction_out_of_range`.
Opciones se validan antes de pares; cada fila se valida antes de omitirla.
Pares mal formados y no iterables conservan errores Python. No hay resultados
parciales ante error. Los constructores de resultado son contenedores; no validan
instancias manuales. Materializa pares y usa fracciones potencialmente costosas.

## Oráculos independientes, evidencia y partes abiertas

[cases/decline-classic-rate-time.json](cases/decline-classic-rate-time.json) es
sintético, sin datos de proveedor. En tiempos [0,1,3], la transformación [1,2,5]
tiene recta 6/7+(19/14)t y SSE=1/14. Con qref=12, b=1 corresponde a tasas
[12,6,2.4], q0=14, D=19/12. Con b=1/2 las tasas [12,3,0.48] dan q0=49/3 y
D=19/6. La transformación exponencial [3,2,−1] da A=22/7, D=19/14 y el mismo
SSE=1/14. Expectativas son constantes analíticas, no generadas por la función.

Con D≤1 para el armónico, el óptimo de frontera es A=25/21, q0=252/25=10.08,
D=1 y SSE=5/21. Con q0 fijo en 12, óptimo D=13/10 y SSE=1/10. Con ambos fijados
q0=12, D=1, SSE=1. Una referencia por momentos brutos y proyección escalar
independiente comprueba esos parámetros; una malla factible sirve solo como cota
de verificación de SSE, no como algoritmo de ajuste. Las pruebas cubren ruido,
tiempos dispersos, distintas b fijas, reparametrización de unidades, permutaciones,
repeticiones, null/cero, fronteras y magnitudes extremas/rechazos.

Quedan abiertos otros criterios de error, ajuste libre de b, restricciones o
familias adicionales y paridad caso por caso con el cierre de 828 casos. Los
resúmenes consultados no establecen aquí esos contratos: no se infiere su detalle
a partir de conteos. No es necesaria una decisión irreversible para entregar
este subconjunto; no se amplía el claim de la casilla completa.

El PR registra SHA exacto, versión de Python, hash del wheel y suite completa en
fuente y contra wheel instalada. Esta última usa venv nuevo sin paquetes del
sistema, copias de tests/specs fuera del checkout y Python -I, verificando que el
módulo se importa desde site-packages sin fuente en sys.path. No se verifica el
evaluador proveedor, otras versiones Python ni sistemas operativos.
