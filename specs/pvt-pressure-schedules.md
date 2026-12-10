# Cronogramas de presión fluyente en tanque PSS lineal monofásico

## Casillas, alcance y composición

Completa en este dominio las casillas de TODO.md en la base solicitada
`dbf55f801102b73a39aab3579fb46f351e4a4506`:

- L92: `Evaluación con cronograma de presión fluyente por escalones.`
- L93: `Evaluación con cronograma de presión fluyente por tramos lineales.`

Se actualizó la rama, sin recrearla, a la base descendiente
`f306cc6888f10a4ae7cda7e921151e4c34dd2e0c`, que contiene #59 ya fusionado como
`3142a6e6ee82a8bf539d99a2cd49bbc26c5f6651`. El cotejo constante usa su API pública
`petro_methods._kernels.pvt.pss_material_balance.pss_material_balance`. No se modifica ni
se importa ese módulo desde la implementación: el propagador es autónomo.

Ambas capacidades quedan completas para el contrato **S/J constantes, presión
absoluta y almacenamiento lineal** siguiente. No se generalizan a cualquier PVT,
fluido o geometría. Solo añade pressure_schedule.py y su test/ficha/fixture propios;
sin cambios en TODO, módulos vecinos, infraestructura, dependencias o material legacy.

## Modelo físico, unidades y límites hidrodinámicos

Se suministran almacenamiento S>0 y productividad J>0 constantes:

`S * dp_res/dt = -q`, `q=J*(p_res-p_wf(t))`.

p_res es presión media del tanque homogéneo cerrado; no es una presión espacial
local calculada por difusión. J se declara como productividad PSS ya resuelta,
sin inferir geometría, skin, permeabilidad o viscosidad. S es capacidad lineal de
almacenamiento, no un volumen por sí solo. No se estima su dependencia con p.

El sistema SI canónico compone con #59: presión absoluta en **Pa**, tiempo en **s**,
volumen de yacimiento en **m3**, S en m3/Pa y J en m3/(s*Pa). Tasas en m3/s y
acumulados en m3 son **a condiciones de yacimiento**, no volumen de tanque de
superficie ni stock-tank; no hay factor volumétrico implícito. Para presión Pa
se exige exactamente ScheduleUnits("m3","s","Pa").

También admite presión absoluta **psia** con etiquetas explícitas no vacías de
volumen de yacimiento y tiempo; en ese caso S/J y todas las entradas deben estar
ya expresadas en esas mismas unidades compatibles. No convierte números o unidades
ni acepta la etiqueta ambigua psi o presión manométrica. El caso SI y su equivalencia
con un caso psia convertido explícitamente están probados. Labels de volumen/tiempo
psia son declaraciones del cliente, no comprobación dimensional o conversión.

No modela multifase, fase variable, PVT/compresibilidad dependiente de presión,
acuífero, influjo externo, heterogeneidad, geometrías generales, almacenamiento de
pozo o transitorios de difusión. La respuesta instantánea de q a un salto de p_wf
es una propiedad del modelo lumped sin almacenamiento de pozo, no una validación
de hidrodinámica PSS a toda frecuencia. No incluye límites operativos, bombas o
calendario. La aplicabilidad de S y J constantes la resuelve el cliente.

## API, intervalos y presión absoluta

```python
from petro_methods._kernels.pvt.pressure_schedule import (
    ScheduleUnits, PressureInterval, evaluate_pressure_schedule,
)
r = evaluate_pressure_schedule(initial_pressure=200, storage=10, productivity=2,
    intervals=[PressureInterval(0,5,100,100), PressureInterval(5,10,50,50)],
    kind="step", queries=[(0,"right"),(5,"left"),(5,"right"),(10,"left")],
    flow_mode="production_only", units=ScheduleUnits("m3","s","Pa"))
left, right = r.states[1:3]
assert left.reservoir_pressure == right.reservoir_pressure
assert left.cumulative == right.cumulative
assert abs((right.rate-left.rate)-100) < 1e-12
```

`PressureInterval(start, stop, pressure_start, pressure_stop)` es dataclass
inmutable validada: start<stop y ambas presiones absolutas ≥0. Todos los números
son int/float Python exactos, sin bool/subtipos, finitos y dentro del rango float.
No acepta None, cadenas, NaN, infinitos o enteros fuera del rango float. Los ejes
se conservan como Fraction al validar/restar, incluidos enteros grandes próximos.
Presión absoluta cero es válida matemáticamente en este modelo; no significa null.

Los intervalos deben ser no vacíos, ordenados y **contiguos exactamente**: el stop
anterior coincide con el start siguiente, sin huecos, solapamientos, ordenación
implícita o relleno. El tiempo inicial es el start del primer intervalo; la
presión inicial se declara allí y debe ser ≥0. No exige que el origen numérico
sea cero y no interpreta fechas/horas.

- `kind="step"` exige pressure_start==pressure_stop en cada intervalo. El valor
  puede saltar entre intervalos vecinos.
- `kind="linear"` interpola afínmente entre los dos valores de cada intervalo.
  Admite pendiente cero y saltos entre intervalos: los extremos de cada tramo se
  declaran por separado. No fuerza continuidad de p_wf si no se suministra.

S y J deben ser estrictamente positivos: el caso J=0 aceptado por #59 no forma
parte de este contrato pedido. No hay parámetros faltantes o inferidos. `units`
debe ser ScheduleUnits; la salida los conserva como metadatos.

## Propagación analítica constante y afín

En un tramo de duración h, sea k=J/S, p_wf(u)=w0+m*u, δ0=p_res(0)−w0 y
z=k*u, 0≤u≤h. Define E=exp(−z), phi1=(1−E)/z y phi2=1−phi1, con sus límites
continuos en z=0. La solución exacta del modelo es:

- δ(u)=δ0*E−m*u*phi1.
- Δp=p_res(0)−p_res(u)=δ0*(1−E)−m*u*phi2.
- q(u)=J*δ(u).
- ΔN=S*Δp (producción neta firmada del tramo).

m=0 reduce exactamente al caso constante: p_res=w0+(p_res(0)−w0)E,
q=Jδ0E y ΔN=Sδ0(1−E). No se usan discretización temporal, interpolación de
presión del yacimiento o integración de tasas muestreadas. Las consultas dentro
del tramo se resuelven desde su estado inicial, no modifican la propagación ni
dependen del orden de queries.

En cada salto, p_res y N permanecen continuos; δ se actualiza por la diferencia
de p_wf entre lados. No hay volumen impulsivo. q salta en J*(p_wf_izq−p_wf_der).
Se acumulan Δp por tramo para N=S*ΣΔp; no se infiere producción de un salto.

## Lado de consulta y fin de tramo

`queries` es iterable de pares `(time, side)`, con side obligatorio `"left"` o
`"right"`. Se conserva el orden de consulta y sus repeticiones. En una frontera
interior, left evalúa el tramo que termina y right el que empieza. Dentro de un
tramo ambos lados coinciden físicamente, pero conservan su etiqueta de consulta.

El primer start solo tiene lado right; el último stop solo tiene left. Solicitar
el otro lado falla con `undefined_endpoint_side`, en lugar de inventar un tramo
antes/después. Queries fuera del cronograma se rechazan, sin extrapolación o
saturación. Cronograma válido y queries vacíos devuelven states=(), pero **se valida
y propaga todo el cronograma**, incluida política física y duración numérica.

Retorna `ScheduleEvaluation(units, states)`. Cada PressureState contiene time
Fraction exacto, side y floats flowing_pressure, reservoir_pressure, rate,
cumulative y pressure_drop. cumulative es producción neta desde el primer start,
no desde el query anterior; pressure_drop es la caída acumulada estable respecto
al inicio, no el resultado de restar dos presiones float exportadas. Puede quedar
una caída/volumen no nula aunque el float de presión absoluta no cambie por
redondeo. Conservación se verifica con cumulative=S*pressure_drop y, en escalas
nominales, S*(p_inicial−p_res). Ninguna entrada se muta.

## Diferencial no físico y contrato firmado

`flow_mode` es obligatorio:

- `production_only`: rechaza si p_res−p_wf<0 **en cualquier punto** del cronograma,
  incluso en un futuro no consultado o el lado derecho de un salto. No recorta
  presión o tasa a cero ni omite ese segmento.
- `signed`: admite q<0 como inyección neta en el mismo modelo lineal. N puede ser
  negativo y la presión del yacimiento puede aumentar. Es un contrato matemático
  firmado explícito; no añade física de inyección, otra fase o cambios de S/J.

En un tramo afín δ'(u)=−(kδ0+m)E, de signo constante: δ es monótona y sus extremos
están en los extremos del tramo. Por ello validar δ0 y δ(h) es suficiente para
production_only sobre todo el intervalo. En saltos se valida el δ del nuevo tramo.
Cero diferencial es permitido. Las presiones inicial/de fondo no negativas y la
solución de combinación convexa conservan presión absoluta del yacimiento no negativa.

## Estabilidad, dominio numérico y errores

Se propaga con Decimal de 80 dígitos dentro de un contexto local, sin modificar
el contexto global. La solución sigue siendo analítica, con evaluación numérica
finita. Para z pequeño calcula phi2=z/2−z²/6+z³/24−... hasta que el término no
cambia su suma; calcula 1−E=z*phi1 sin restar floats cercanos. Lleva δ, presión y
caída acumulada por separado para preservar tasas y volúmenes pequeños junto a
presiones absolutas grandes. Evalúa p_res mediante pesos no negativos:
p_res(0)*E+w0*((1−E)−phi2)+p_wf(u)*phi2, evitando cancelación en casos firmados.
Los tiempos y diferencias de extremos se forman racionalmente antes de pasar a
Decimal. Nunca divide por k para propagar el caso de k muy pequeño.

Se exige **k*h≤10000 en cada intervalo completo**; de otro modo falla con
`scaled_duration_out_of_range`, aun si los queries son tempranos o vacíos. No
hay recorte asintótico oculto. Cada valor expuesto debe caber en float finito;
si un resultado no cero se subdesborda a cero también falla con
`result_out_of_range`. Cero real sí es válido. Las entradas extremas son pruebas
de aritmética del modelo, no validación de S/J físicos a toda presión.

No se garantiza precisión relativa en cancelaciones firmadas arbitrariamente
extremas o equivalencia bitwise con otra implementación. Las identidades se
cotejan con tolerancias declaradas y pressure_drop estable; no se usa clipping
para esconder signos negativos por una política física. Los constructores de
resultados son contenedores; ScheduleUnits y PressureInterval validan su entrada.

ValueError con texto estable: `invalid_number`, `unit_required`,
`absolute_pressure_unit_required`, `si_units_required`, `invalid_interval`,
`negative_absolute_pressure`, `invalid_schedule_kind`, `invalid_flow_mode`,
`units_required`, `positive_storage_productivity_required`,
`pressure_interval_required`, `noncontiguous_intervals`, `nonconstant_step`,
`empty_schedule`, `invalid_side`, `query_outside_schedule`,
`undefined_endpoint_side`, `scaled_duration_out_of_range`, `negative_differential`,
`result_out_of_range`. Filas de queries mal formadas o iterables rotos conservan
su error Python original. No devuelve resultados parciales ante error.

## Evidencia reproducible y límites

[cases/pvt-pressure-schedules.json](cases/pvt-pressure-schedules.json) contiene
casos nuevos sintéticos SI, sin datos de proveedor. Un oráculo independiente
Decimal de 80 dígitos usa la fórmula directa para m constante:
`p(u)=w0+m*(u−1/k)+(p(0)−w0+m/k)*exp(−k*u)`, sin la representación phi ni sus
series. Las expectativas son constantes, no generadas llamando al módulo probado.
Una integración RK4 independiente de p' y N'=q contrasta un tramo lineal.

Las pruebas comprueban además continuidad en saltos, límites de consulta,
tendencia, equilibrio, partición de tramo, reducción m=0, firmado/rechazo total,
conservación, equivalencia SI/psia, ejes/valores extremos y rechazo de overflow o
underflow expuesto. La referencia pública de #59 se evalúa con Pa, m3 y s para
presión de fondo constante, comparando presión, tasa y acumulado. No se recreó
ni editó ese módulo vecino.

El PR registra base efectiva, SHA exacto y resultados de suite completa desde
fuente y contra wheel instalado sin dependencias en venv limpio. La prueba
instalada usa Python -I fuera del checkout y copias portables de tests/specs,
verificando importación desde site-packages sin fuente en sys.path. No se ha
verificado otro evaluador, versiones Python o sistemas operativos. Sin merge de
PR ni reintentos de CI.
