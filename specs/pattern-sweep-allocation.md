# Reparto por llegadas de semillas declaradas

## Estado y alcance

Casilla exacta «Factores de reparto productor–inyector a partir del barrido»:
**parcial**. Este núcleo calcula factores contables a partir de terminaciones
suministradas y caudales netos explícitos. No ejecuta ni valida el modelo físico
del barrido. Las líneas del núcleo isotrópico se pueden adaptar explícitamente,
sin que ello complete el comportamiento general de la casilla.

No hay datos reales, código externo, dependencias nuevas, anisotropía, frentes,
calendarios, pérdidas, factores volumétricos, selección temporal ni multiplicadores
implícitos. Los caudales se reciben ya resueltos en una misma unidad. No se
infieren caudales a partir del número de líneas ni se calibran porcentajes físicos.
Ninguna otra casilla queda completa.

## Fórmulas y significado

Para cada inyector i, el llamador declara N_i semillas equiponderadas. Una semilla
solo puede tener un resultado. n_ij cuenta llegadas confirmadas al productor j:

```
f_ij = n_ij / N_i
q_asignado_ij = q_inyector_i * f_ij
factor_productor_ij = q_asignado_ij / (-q_productor_j)
```

Convención de signos obligatoria: q_inyector >= 0; q_productor <= 0. Las tasas
negativas de productores son válidas y su magnitud es el denominador positivo.
Una tasa positiva en un productor se rechaza, sin corregir su signo. Cero o None
en el productor deja el factor **indefinido (None)**; la cantidad asignada por
las llegadas sigue reportada. No se convierte cero/desconocido en un denominador
ficticio. Un inyector sin tasa conocida se rechaza; un inyector con tasa cero es
válido y asigna cero, aunque tenga llegadas declaradas.

El denominador es siempre N_i, no solo las semillas reportadas o exitosas. Las
terminadas sin llegada, incompletas y ausentes permanecen en la parte sin asignar:

```
q_sin_asignar_i = q_inyector_i * (N_i - sum_j n_ij) / N_i
sum_j q_asignado_ij + q_sin_asignar_i ~= q_inyector_i
```

El código evalúa primero las fracciones, luego multiplica por el caudal para
reducir el riesgo de desbordamiento. La suma de tasas asignadas usa math.fsum.
El balance asignado de cada productor es la suma de aportes de todos los
inyectores; su factor total divide esa suma por su producción conocida no nula.
La suma por productores coincide, dentro de precisión float, con la suma de
partes asignadas por inyectores. No se exige que coincida con toda la producción
observada: esta operación no cierra ni reajusta un modelo de yacimiento.

Un factor de productor no es una probabilidad ni una fracción de semillas:
puede superar 1. No se recorta ni normaliza. Los factores totales de productores
no tienen por qué sumar 1. Fracciones de semillas están entre 0 y 1 y suman como
máximo 1 por inyector. Declarar llegadas hacia un productor con caudal cero o
None permite auditar la entrada, pero no demuestra compatibilidad física.

## API pública

```python
from petro_methods.sweep import EqualSeeds, Injector, Producer, SeedTermination, allocate

result = allocate(
    [Injector("I", 100, 10)],
    [Producer("P1", -60), Producer("P2", -25)],
    [SeedTermination("I", 0, "arrived", "P1"),
     SeedTermination("I", 1, "arrived", "P1"),
     SeedTermination("I", 2, "arrived", "P1"),
     SeedTermination("I", 3, "arrived", "P2"),
     SeedTermination("I", 4, "arrived", "P2"),
     SeedTermination("I", 5, "terminated"),
     SeedTermination("I", 6, "incomplete"),
     SeedTermination("I", 7, "incomplete")],
    EqualSeeds(), rate_unit="m3/day", rate_basis="reservoir",
)
p1, p2 = result.pairs
assert (p1.flow_fraction, p1.assigned_rate, p1.producer_factor) == (.3, 30, .5)
assert (p2.flow_fraction, p2.assigned_rate, p2.producer_factor) == (.2, 20, .8)
assert result.injectors[0].balance.unassigned_rate == 50
assert result.injectors[0].balance.missing_seeds == 2
```

Todos los registros de entrada/salida son dataclasses inmutables:

- `Injector(injector_id, net_rate, seed_count)`: tasa finita no negativa y número
  entero positivo de semillas planeadas. N_i se declara incluso si el trazado
  fue cancelado antes de generar todas las líneas.
- `Producer(producer_id, net_rate)`: tasa finita no positiva o None.
- `SeedTermination(injector_id, seed_index, status, producer_id=None)`:
  seed_index entero en `[0,N_i)`. status es `arrived`, `terminated` o `incomplete`.
  Solo arrived admite y exige identidad de productor. terminated afirma fin
  conocido sin llegada; incomplete no afirma el resultado final de esa semilla.
  Una semilla sin fila es ausente, no una llegada ni una pérdida física conocida.

Identidades: cadenas no vacías ni solo espacios, conservadas literalmente. El
llamador debe calificarlas si su origen tiene nombres ambiguos. Cada pozo se
declara una sola vez y las identidades de inyectores/productores son disjuntas.
Cada par `(injector_id,seed_index)` aparece como máximo una vez, incluso si se
repiten resultado o destino, o se pretende reclasificar una fila incompleta.
No se unen revisiones: se debe proporcionar una instantánea coherente.

Los números son int o float finitos de Python, sin bool, convertidos a float.
Las cantidades/índices de semillas son int de Python sin bool. No hay semillas
ponderadas, intervalos temporales ni series. `allocate(..., EqualSeeds(), rate_unit=..., rate_basis=...)` toma copias de los
tres iterables. Cada llegada debe referir un inyector y productor declarados.
No se modifica ninguna entrada ni se mantiene estado.

`rate_unit` es obligatorio y acepta exactamente `m3/day` o `bbl/day`. Todas las
tasas usan la misma unidad y base volumétrica declaradas por el llamador. No hay
conversión automática al cambiar una etiqueta. Un factor positivo común aplicado
a todos los caudales conserva factores y fracciones, escalando las tasas asignadas.
No se mezclan barriles/día y metros cúbicos/día dentro de una llamada.

## Salida y composición

`WeightedAllocation(pairs, injectors, producers, rate_unit, rate_basis)` contiene tuplas:

- `WeightedPair(injector_id, producer_id, arrivals, flow_fraction, assigned_rate,
  producer_factor, exact_fraction)`: todos los pares del producto cartesiano, incluso sin llegada,
  ordenados por inyector y productor. Cero llegadas da tasa/fracción cero; factor
  cero si la producción es conocida no nula, y None si es cero o desconocida.
- Cada `WeightedInjectorBalance` contiene `balance` de tipo `InjectorBalance(injector_id, net_rate, seed_count, reported_seeds, arrived_seeds,
  terminated_seeds, incomplete_seeds, missing_seeds, assigned_rate,
  unassigned_rate)` y fracciones exactas por estado, como en el
  [reparto ponderado](pattern-weighted-allocation.md). Los balances se ordenan por identidad. arrived+terminated+incomplete es
  reported; reported+missing es seed_count. assigned_rate suma las filas de pares.
- `ProducerBalance(producer_id, net_rate, assigned_rate, producer_factor)`:
  ordenado por identidad. Mantiene la tasa declarada para identificar el caso
  cero o desconocido, sin ocultarlo en los factores.

Sin llegadas, todos los pares son cero y toda la inyección queda sin asignar.
Sin productores, los pares son vacíos y no puede haber llegadas válidas. Sin
inyectores, los productores declarados tienen asignación cero. Sin ningún pozo
ni resultado, las tres tuplas son vacías. El orden de entrada no cambia salidas.

La composición con `trace_streamlines` no cambia su API. El llamador puede
convertir explícitamente `producer_reached` en arrived, copiando source_id,
seed_index y target_id. Una línea cancelled se representa como incomplete; las
semillas no generadas no tienen fila y se cuentan como missing. Los demás motivos
se clasifican explícitamente según la política del llamador. La prueba usa un
caso de borde terminado y otro cancelado; no se ofrece un adaptador que imponga
clasificaciones silenciosas para todas las aplicaciones.

## Errores, límites y evidencia

La asignación usa `WeightedAllocationError` y los constructores de entrada usan
`SweepAllocationError`. Ambos exponen `.code`.

| code | Condición |
| --- | --- |
| invalid_identity | Identidad no válida |
| invalid_rate | Tasa no numérica, bool, no finita o fuera del rango float |
| invalid_rate_sign | Inyector negativo o productor positivo |
| invalid_seed_count | Población de semillas no entera positiva |
| invalid_seed_index | Índice no entero no negativo o fuera de la población |
| invalid_termination | Estado no admitido o destino en estado sin llegada |
| invalid_unit | Unidad diferente de m3/day o bbl/day |
| invalid_rate_basis | Base distinta de reservoir |
| invalid_record | Entrada no iterable o de tipo de registro incorrecto |
| duplicate_well | Identidad repetida dentro de un rol |
| ambiguous_role | Misma identidad como inyector y productor |
| unknown_injector | Resultado de inyector no declarado |
| unknown_producer | Llegada a productor no declarado |
| duplicate_seed | Más de una fila para una semilla de un inyector |
| nonfinite_result | Suma o factor no representable |

Una llegada sin identidad de destino produce invalid_identity. Omitir `rate_unit` o `rate_basis` produce `TypeError`. Se rechazan errores incluso en filas de tasa cero, sin omitir
silenciosamente duplicados o destinos desconocidos.

Fixture sintético: `specs/cases/pattern-sweep-allocation.json`. Inyector I con
100 y 10 semillas: tres llegan a P1, dos a P2, una termina, dos son incompletas y
dos faltan. Asigna 30/20 y deja 50. Inyector J con 40 y cuatro semillas: una llega
a P1, dos a P2, una termina; asigna 10/20 y deja 10. Productores P1/P2 con tasas
-60/-25: totales asignados 40/40, factores 2/3 y 1.6. Total de inyección 140,
asignado 80 y sin asignar 60. Son oráculos de conteo analítico, no porcentajes
físicos observados.

Las pruebas invocan la API pública, cotejan fixture y cierre, permutan entradas,
comprueban no doble conteo, resultados parciales, tasa cero/None, signos,
factores mayores que 1, escala común de unidades, roles vacíos, desbordamientos
y composición con streamlines. Conteos y ceros exactos; factores y balance con
fracciones no binarias se cotejan con tolerancia relativa/absoluta 1e-12 según
prueba. La validación de distribución instala el wheel en venv nuevo, copia
suite y fixtures fuera del checkout y ejecuta Python `-I`.

La resolución de fracción es 1/N_i: pocas semillas no justifican alta precisión
física. Equiponderar supone que el conjunto planeado representa porciones iguales
del caudal; semillas de pesos distintos requieren otro contrato. Llegadas pueden
ser sensibles al paso, disco de captura y terminación del trazado. No se corrigen
esos errores aquí. Un origen que duplique físicamente una línea con identidades
distintas no puede detectarse a partir de estos registros. El llamador garantiza
identidades estables, instantánea única y caudales netos coherentes.

Aritmética de doble precisión: sumas y productos redondean; cierre contable se
interpreta con tolerancia, no igualdad binaria universal. Razones extremas pueden
subdesbordar a cero; índices/conteos siguen exactos. Desbordamientos en factores
o totales se rechazan. No hay validación geológica ni paridad externa. Ejecutar
la suite con `python -m unittest discover -s tests` tras instalar el paquete.
