# Reparto conservativo con pesos de flujo explícitos

## Alcance y estado

Núcleo autónomo para repartir caudales netos mediante llegadas declaradas y pesos
de flujo suministrados por semilla o tubo. No sustituye ni modifica la API
equiponderada de sweep_allocation. Conserva su convención de signos: inyector
no negativo, productor no positivo o desconocido, en una unidad y base comunes.

«Factores de reparto productor–inyector a partir del barrido» avanza al contrato
ponderado comprobado. El cálculo con pesos suministrados queda resuelto; la
casilla sigue **parcial** en cuanto a obtener pesos físicos generales del barrido
bajo interferencia. No se inventan mediciones ni se interpreta espaciado angular
uniforme como prueba de flujo uniforme. El único generador analítico de pesos de
este módulo se limita a una fuente radial isotrópica **aislada**.

El alcance de líneas homogéneas isotrópicas/SPD previamente probado se conserva;
no se modifica su implementación ni se cambia su estado. No se agregan modelos
de campo, multifase, pérdidas, anisotropía de flujo por tubo, geodesia, tiempos
o frentes. Solo código y datos sintéticos, sin dependencias nuevas.

## Contrato de pesos y conservación

Para cada inyector i de caudal Q_i>=0, el llamador declara una fracción de su
**caudal total** para cada semilla/tubo conocido, `w_is` en [0,1]. No es una
puntuación relativa a normalizar. Se permiten pesos cero y pesos ausentes.
La suma de todos los pesos declarados de ese inyector debe ser <=1, incluidas
semillas que no tienen resultado o no llegaron a productor.

Se usan fracciones racionales exactas, suministradas como numerador/denominador
enteros. No se aceptan pesos float ni se convierten silenciosamente decimales
binarios a fracciones. Esto permite rechazar un exceso arbitrariamente pequeño
sin tolerancia de balance o recorte. Si un origen tiene mediciones inciertas,
debe resolver y documentar su presupuesto antes de llamar a esta API.

Para las llegadas confirmadas a productor j:

```
W_ij = sum_{s arrived at j} w_is
Q_asignado_ij = Q_i * W_ij
factor_productor_ij = Q_asignado_ij / (-Q_productor_j)
Q_sin_asignar_i = Q_i * (1 - sum_j W_ij)
```

No se divide por el total de pesos reportados o llegados. Producción cero o
None deja factor None; la tasa asignada sigue visible. Factores mayores que 1
se conservan, sin recorte ni reajuste a producción observada. Tasa cero de
inyector produce tasas asignadas cero incluso con pesos/llegadas declarados.

La parte no asignada distingue fracciones exactas:

- terminated: peso de semillas terminadas sin llegada.
- incomplete: peso de semillas cuyo resultado final no se conoce.
- missing_outcome: peso declarado sin fila de terminación.
- unrepresented: uno menos todos los pesos declarados, sin atribuirlo a una semilla.

Con assigned, estas cinco partes suman exactamente 1 como Fraction. La fracción
unrepresented puede ser positiva aun si todas las semillas tienen peso: el
contrato permite representar solo una parte del caudal. No se reparte ese
remanente en proporción a otros pesos. Una semilla sin peso no recibe 1/N ni
cero: cualquier resultado reportado para ella falla, incluida llegada con peso
presuntamente cero. Cero conocido se declara con un peso explícito cero.

## API pública

```python
from petro_methods._kernels.patterns.sweep_allocation import Injector, Producer, SeedTermination
from petro_methods._kernels.patterns.weighted_allocation import SeedWeight, allocate_weighted

result = allocate_weighted(
    [Injector("I", 100, 3)], [Producer("A", -50), Producer("B", -25)],
    [SeedWeight("I", 0, 2, 5), SeedWeight("I", 1, 1, 5), SeedWeight("I", 2, 1, 5)],
    [SeedTermination("I", 0, "arrived", "A"),
     SeedTermination("I", 1, "arrived", "B")],
    rate_unit="m3/day", rate_basis="reservoir",
)
a, b = result.pairs
assert (a.assigned_rate, b.assigned_rate) == (40, 20)
assert result.injectors[0].balance.unassigned_rate == 40
```

Injector, Producer y SeedTermination son los registros públicos existentes,
sin cambios. seed_count declara la población total planeada, no la cantidad de
resultados exitosos. Índices de pesos/resultados deben estar en `[0,seed_count)`.
Identidades de pozos únicas por rol y disjuntas entre roles. Destinos de llegadas
conocidos y declarados. Una fila por resultado y una fila por peso para cada
`(injector_id,seed_index)`. No se suman duplicados ni se sobreescriben revisiones.

`SeedWeight(injector_id,seed_index,numerator,denominator)` es inmutable. Identidad
no vacía ni solo espacios; índice entero no negativo sin bool. Numerador y
denominador son int de Python sin bool, `0<=numerator<=denominator`, denominator>0.
Se reducen a forma canónica exacta; `.fraction` devuelve Fraction. Un índice
puede representar un tubo en lugar de una línea, pero debe conservar el vínculo
con su resultado y no duplicar el mismo flujo físico bajo otra identidad.

`allocate_weighted(injectors,producers,weights,terminations,*,rate_unit,rate_basis)`
copia iterables y valida todas las filas, incluso a tasa cero. rate_unit admite
m3/day o bbl/day; rate_basis exige reservoir. Todos los caudales deben estar en
la misma unidad y condiciones de yacimiento; no se convierten ni se infieren
factores PVT. Tasas y signos conservan las validaciones de los registros de
sweep_allocation: int/float finitos sin bool; productor negativo válido, positivo
inválido; None solo se permite en producción. El origen temporal/revisión de
pesos, tasas y llegadas debe ser coherente y lo garantiza el llamador.

## Resultados y equivalencia equiponderada

`WeightedAllocation(pairs,injectors,producers,rate_unit,rate_basis)` y todos sus
registros/tuplas son inmutables, ordenados por identidad:

- WeightedPair(injector_id,producer_id,arrivals,flow_fraction,assigned_rate,
  producer_factor,exact_fraction): producto cartesiano, incluso pares sin llegada.
  arrivals es conteo diagnóstico y no determina el flujo. flow_fraction es float
  para consumo numérico; exact_fraction conserva la suma Fraction antes de
  convertirla. Una llegada de peso cero cuenta una vez y asigna cero.
- WeightedInjectorBalance(balance,weighted_seeds,unweighted_seeds,declared_fraction,
  assigned_fraction,terminated_fraction,incomplete_fraction,missing_outcome_fraction,
  unrepresented_fraction): las seis fracciones son Fraction. balance es el registro
  público InjectorBalance con conteos, tasa asignada y remanente. missing_seeds
  cuenta resultados ausentes, aunque sus pesos sean conocidos o no; unweighted_seeds
  cuenta índices sin peso. Son ausencias distintas y no se suman como un mismo déficit.
- producers: ProducerBalance público, con total asignado y factor por productor.

El total asignado por productor suma las mismas tasas de pares que los balances
por inyector. Fracciones conservan masa exactamente; tasas son float, con math.fsum
y tolerancia numérica al comprobar balances. No se fuerza igualdad con producción
observada. Sin pesos/resultados, toda inyección queda unrepresented y sin asignar.
Con roles vacíos se devuelven tuplas vacías o balances cero según corresponda.

Para reproducir la API anterior, declarar **todas** las semillas con peso racional
exacto 1/N_i. Entonces la suma por par es n_ij/N_i antes de convertir a float:
flow_fraction es exactamente el float de seed_fraction anterior, y assigned_rate,
producer_factor, todos los InjectorBalance y ProducerBalance coinciden **exactamente**
con allocate_sweep. Los tipos de salida nuevos conservan además las fracciones
racionales y cobertura de pesos. La prueba compara sin tolerancia los campos
numéricos comunes para N=3,7,10,13, dos inyectores y dos productores, con resultados
incompletos/ausentes. No se suman N flotantes 1/N para luego normalizarlos.

## Partición radial aislada: fuente de pesos con sustento

`isolated_radial_partition(injector,boundaries_in_turns,*,rate_unit,rate_basis)`
acepta un Injector de tasa **positiva** y N+1 límites angulares int/Fraction,
estrictamente crecientes, empezando en 0 y terminando en 1 vuelta. Floats, bool,
huecos, solapes y círculos no cerrados se rechazan. Arc/tube k queda identificado
por seed_index=k; el llamador declara ese enlace, no se lee una posición de semilla.

Para una fuente isotrópica aislada, caudal impuesto q>0, espesor uniforme h y
círculo físico de radio r>0, conservación radial da flujo superficial
`u=q/(2*pi*r*h)`. Un elemento cilíndrico de arco tiene área `h*r*dtheta`, por tanto:

```
dQ = u*h*r*dtheta = q*dtheta/(2*pi)
w_arc = (theta_b-theta_a)/(2*pi) = turn_b-turn_a
```

No hacen falta h o r para el peso final porque se cancelan. No es una velocidad
de poro ni un frente multifásico. `IsolatedRadialPartition(weights,arc_rates,
boundaries_in_turns,rate_unit,rate_basis)` contiene pesos exactos y tasas de arco
float en la unidad declarada, sin conversiones. Las fracciones suman exactamente 1.
Ejemplo: q=80 y límites 0,1/8,1/2,1 producen pesos 1/8,3/8,1/2 y tasas 10,30,40.
Una fuente cero no define esta normalización física y se rechaza en el generador,
aunque sí sea un registro válido para el reparto general.

**No aplicar este generador bajo interferencia de otros pozos**, a arcos físicos
de un tensor anisotrópico, ni por observar semillas equiangulares del trazador.
Esas situaciones necesitan pesos de flujo suministrados y fundamentados por otro
modelo. La función no puede verificar el aislamiento a partir de un registro
Injector: el supuesto es explícito en su contrato y debe comprobarlo el llamador.
No se ofrece un valor por defecto para suplir pesos faltantes.

## Composición y evidencia

Fixture `specs/cases/pattern-weighted-allocation.json`: pesos sintéticos explícitos,
no mediciones ni resultados derivados de trazado. I=100, cinco semillas con pesos
.4/.2/.1/.1/.2. Dos llegadas asignan 40 a P1 y 20 a P2; .1 es incompleta, .1 termina
y .2 no tiene resultado. J=40, tres semillas: peso .25 llega a P1, peso .5 incompleto,
tercer peso ausente (fracción unrepresented=.25). Asigna 10 y deja 30. Productores
P1=-50/P2=-25: totales 50/20, factores 1/.8. Total 140=70 asignado+70 sin asignar.

La composición usa datos explícitos de las APIs públicas:

- Trazador isotrópico genera una llegada y una salida de borde. El temporizador
  multipozo recibe h/phi/tasas explícitos y produce SeedTermination. Pesos sintéticos
  suministrados 4/5 y 1/5 dan asignado 80 y sin asignar 20 para Q=100.
- Trazador SPD genera resultados físicos con clasificación conservada. Se adaptan
  explícitamente a SeedTermination y se suministran pesos 2/5 y 3/5: asignado 40,
  sin asignar 60. No se aplica el generador radial ni se calcula tiempo SPD.

Son pruebas de composición y contabilidad, no demostraciones de que esos pesos
sean el flujo físico de dichas configuraciones. No se mide flujo de campo ni se
extiende el generador aislado a la interferencia. La discretización y el criterio
de captura del trazador pueden cambiar el destino y por tanto el reparto.

Se prueban oráculos de dos productores, conservación exacta de pesos, balance de
tasas, ceros/signos, producción ausente, factores >1, duplicados, exceso menor que
la resolución float, fuentes de pesos incompletas, equivalencia uniforme exacta,
conversión común de tasas, invariancia de orden y errores de rango. Los pesos se
comparan exactamente; balances/transformaciones float usan 1e-12 donde corresponde.

## Errores y límites

WeightedAllocationError(ValueError) expone `.code`: invalid_record, invalid_unit,
invalid_rate_basis, invalid_identity, invalid_seed_index, invalid_weight,
duplicate_well, ambiguous_role, unknown_injector, duplicate_weight,
overallocated_weights, duplicate_seed, missing_weight, unknown_producer,
invalid_isolated_source, invalid_partition, nonfinite_result. Constructores
públicos reutilizados conservan SweepAllocationError y sus códigos. Argumentos
obligatorios omitidos producen TypeError. No hay resultado parcial ante error.

Suma de fracciones y validación conservativa son exactas en Fraction. Tasas y
factores usan doble precisión; razones muy pequeñas pueden convertirse o
subdesbordar a cero y las fracciones exactas siguen disponibles. Desbordamientos
en factores/totales se rechazan. Un origen que duplique el mismo tubo físico con
otros índices no es detectable: se exige identidad estable, pesos sin solape y
una sola revisión. No se prueba validez física de pesos externos ni de campos reales.

La distribución se valida instalando el wheel sin dependencias en venv nuevo y
ejecutando suite/fixtures copiados fuera del checkout con Python `-I`. Tras
instalar el paquete, usar `python -m unittest discover -s tests`.
