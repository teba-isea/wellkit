# Consulta y relleno de eventos numéricos sobre calendario explícito

## Alcance

Contrato nuevo, independiente, biblioteca estándar y casos sintéticos. Delimita
la capacidad de TODO.md línea 27 en la base
`f7652ef3d95ece93511828f4d7ca0b404c15e699`:
`- [ ] Relleno de eventos numéricos en el alcance mensual documentado.`
No modifica el inventario ni afirma paridad completa con otro producto.

Implementa consultas puntuales de eventos por completación en fechas calendario
suministradas. Para uso mensual se suministran, por ejemplo, los días 1 de los
meses deseados: son **valores puntuales a medianoche**, no volúmenes mensuales,
promedios ni sumas. No genera meses ni agrupa eventos en un mes. No altera fechas,
no alinea completaciones, no comprime huecos, no interpreta índices de UI.
El consumidor selecciona las completaciones y todas las fechas de consulta.

El cotejo de comportamiento permite delimitar las direcciones anterior/siguiente,
la prioridad siguiente del modo combinado y el uso de distancia temporal para
interpolar. Este contrato hace explícitas sus propias reglas de consulta,
validación, extremos y duplicados. Quedan fuera el calendario automático de grupo,
selección de registros por índice, comportamiento dependiente de cursor,
conversiones de zona horaria y cualquier
certificación de paridad completa. No convierte valores condicionales a cero:
no admite expresiones condicionales ni infiere sus resultados.

## API y unidades

```python
from datetime import date, datetime
from petro_methods._kernels.typewell.events import NumericEvent, fill_events

rows = fill_events(
    [NumericEvent('A', datetime(2024, 1, 2, 12), 0),
     NumericEvent('A', datetime(2024, 1, 4, 12), 16)],
    [date(2024, 1, 3), date(2024, 1, 4)],
    completion_ids=['A', 'B'], mode='linear',
)
assert [(r.completion_id, r.value) for r in rows] == [
    ('A', 4), ('A', 12), ('B', None), ('B', None)]
```

`fill_events(events, queries, *, completion_ids, mode, linear_fallback="none")`
recibe iterables finitos:

- `events`: `NumericEvent(completion_id, at, value)` inmutables. `completion_id`
  es str Python no vacío ni solo espacios; se conserva exacto y distingue
  mayúsculas. Debe estar en la cohorte explícita.
- `at`: estrictamente datetime.datetime sin tzinfo, con hora y microsegundos.
  Todos los eventos pertenecen al mismo calendario definido por el cliente.
  No se mezclan zonas, no se resuelve horario estacional ni se truncan horas.
- `value`: int/float Python finito (no bool ni subtipos) o None. Se permiten
  negativos y cero. None es desconocido e indisponible como candidato; NaN,
  infinitos, tipos no numéricos y enteros fuera del dominio float se rechazan.
- `queries`: fechas estrictamente datetime.date, sin hora, sin duplicados.
  Cada fecha se evalúa a las 00:00:00; no se admite datetime como sustituto.
  Se permite una lista vacía: devuelve tupla vacía tras validar las entradas.
- `completion_ids`: cohorte explícita no vacía de IDs únicos; puede incluir
  completaciones sin eventos. Eventos para IDs no incluidos se rechazan.
- `mode`: obligatorio, uno de none, forward, backward, next_then_previous, linear.
- `linear_fallback`: none por defecto; admite next, previous o next_then_previous
  solo si mode es linear. Ningún respaldo se activa implícitamente.

El cliente suministra una magnitud y unidad coherentes para cada serie y sus
consultas. El resultado conserva la unidad del valor; el peso de interpolación
es adimensional. No se infieren ni convierten unidades. En particular, una
presión interpolada sigue siendo presión; una tasa puntual sigue siendo tasa.
No debe pasarse directamente a forecast_p50 como si fuera volumen mensual bbl.

## Reglas y extremos sin respaldo

Se ordenan los eventos disponibles de cada completación por timestamp completo.
Eventos None no son candidatos en ningún modo, tampoco reinician un estado
arrastrado. Esto se aplica también a nulls iniciales, interiores y finales.
La consulta exacta de un evento numérico siempre devuelve ese valor, incluido
cero, en los cinco modos. Un evento None exacto se trata como ausencia de candidato
numérico y cada modo aplica su regla habitual. No se generan valores cero por
ausencia de eventos.

| Modo | Entre eventos numéricos | Antes del primero | Después del último |
| --- | --- | --- | --- |
| none | None salvo coincidencia exacta | None | None |
| forward | Valor anterior | None | Último valor |
| backward | Valor siguiente | Primer valor | None |
| next_then_previous | Siguiente; anterior solo si no hay siguiente | Primer valor | Último valor |
| linear | Interpolación de ambos extremos | None | None |

`none` es una **consulta exacta** sobre las fechas solicitadas. No elimina ni
crea fechas de consulta. Una fecha con evento al mediodía no coincide con la
consulta a medianoche de ese mismo día. No es un algoritmo de generación del
calendario ni de conservación selectiva de registros null de una tabla original.

Para `linear`, con t0 < t < t1 y valores v0,v1 disponibles:
w=(t−t0)/(t1−t0), v=(1−w)v0+w*v1. Las diferencias son temporales en segundos
con resolución de microsegundos. No se usan distancias de índices ni meses
uniformes. Con linear_fallback="none" no hay extrapolación ni respaldo. Con un único evento
numérico solo su coincidencia exacta devuelve valor. Un null posterior no crea
un extremo numérico para interpolar. En febrero bisiesto se cuenta su duración
real, sin comprimir meses ausentes.

La interpolación usa suma convexa de float para evitar el desbordamiento de
v1−v0 con signos opuestos. Se permite el redondeo/subdesbordamiento de float;
una separación muy grande puede perder resolución relativa. Se rechaza un
resultado no finito. No se mutan entradas; permutaciones válidas dan igual salida.

## Respaldo lineal explícito y acotado

El respaldo solo se considera si no hay coincidencia numérica exacta ni dos
vecinos numéricos que permitan interpolar. Conserva los cinco modos y sus
salidas por defecto. Esta extensión selecciona un valor, nunca prolonga una
recta más allá de sus dos puntos.

Cada completación tiene un intervalo **observado cerrado** [primero, último],
usando todos sus timestamps suministrados, incluidos eventos None. No usa las
fechas de otras completaciones ni las consultas para ampliarlo. Dentro de ese
intervalo, si falta un vecino numérico para interpolar:

| linear_fallback | Regla de selección |
| --- | --- |
| none | None |
| next | Primer valor numérico siguiente; si no existe, None |
| previous | Último valor numérico anterior; si no existe, None |
| next_then_previous | Prueba siguiente; si falta, prueba anterior; si faltan ambos, None |

Antes del primer timestamp observado y después del último, **linear devuelve
None con cualquier política**. Los modos forward/backward/next_then_previous
mantienen sus propios extremos históricos sin esta cota. No se aplica un
respaldo de linear a otro modo.

Un evento null terminal observado no vale cero ni es un extremo numérico de
interpolación. Puede recibir el valor anterior con previous o next_then_previous
hasta su timestamp inclusive. Después de él, linear devuelve None. Si se quita
ese null terminal, se acorta el intervalo observado: ya no autoriza ese respaldo.
Un null inicial permite el respaldo next desde su timestamp inclusive; antes
sigue faltante. Nulls interiores entre valores numéricos no impiden interpolar.
Una serie sin eventos o solo con nulls siempre devuelve None. Con un único valor
numérico se permite seleccionarlo por respaldo dentro del intervalo observado,
pero no se inventa una pendiente.

Ejemplo mensual nuevo: eventos null el 1 de enero, cero el 1 de febrero, 60 el
1 de abril y null el 1 de mayo de 2024. Con linear y respaldo next_then_previous,
enero=0 por siguiente, febrero=0 exacto, marzo=29 por interpolación (29/60 del
intervalo febrero–abril), abril=60 exacto, mayo=60 por anterior y junio=None por
estar fuera del intervalo observado. No se crean consultas para meses omitidos.

```python
monthly = fill_events(
    [NumericEvent('A', datetime(2024, 1, 1), None),
     NumericEvent('A', datetime(2024, 2, 1), 0),
     NumericEvent('A', datetime(2024, 4, 1), 60),
     NumericEvent('A', datetime(2024, 5, 1), None)],
    [date(2024, m, 1) for m in range(1, 7)],
    completion_ids=['A'], mode='linear', linear_fallback='next_then_previous',
)
assert [r.value for r in monthly] == [0, 0, 29, 60, 60, None]
```

La cota por timestamps es una decisión explícita de este contrato para expresar
un límite reproducible. El comportamiento útil del null terminal y las
selecciones anterior/siguiente están delimitados; no se reproduce un cursor ni
un estado de UI. Una consulta aislada y la misma consulta dentro de un lote dan
igual resultado. No se atribuyen estas reglas nuevas a paridad exhaustiva con
otro programa. No queda una modalidad mensual requerida pendiente de definición
dentro de este alcance explícito; permanecen fuera compresión, formatos y UI.
La aceptación o cierre global de la casilla del inventario no se modifica aquí.

## Duplicados y salidas

Dos eventos de la misma completación en el **mismo timestamp** se rechazan,
incluso si tienen igual valor, ambos null o uno null. No hay desempate por índice,
orden de entrada, promedio ni último escrito. Distintas horas del mismo día son
eventos distintos permitidos y se utilizan con su distancia temporal completa.
Un timestamp compartido por completaciones distintas es válido. Se rechazan
fechas de consulta repetidas e IDs de cohorte repetidos para evitar ambigüedad.

Se devuelve tupla de `EventValue(completion_id, date, value)` inmutables, ordenada
por ID de cadena Python y luego fecha. Hay exactamente una fila por par de la
cohorte y fechas consultadas. Una completación sin eventos o solo con nulls tiene
None en todas las consultas, para cualquier modo. El resultado no distingue
medición exacta, valor calculado y null explícito de ausencia; el cliente conserva
los eventos de entrada para trazabilidad. Los constructores dataclass son
contenedores; fill_events valida el contrato.

## Rechazos

`EventError(ValueError)` expone `.code` estable; el mensaje es informativo.
Orden de validación: modo, política de respaldo y compatibilidad, cohorte (ID/duplicado/vacío), consultas (tipo/duplicado),
eventos (tipo/ID/pertenencia/timestamp/duplicado/valor), resultados por ID y fecha.
No se devuelve salida parcial. Iteradores rotos y argumentos no iterables
conservan sus excepciones Python. Se valida todo aunque queries esté vacío.

| Código | Condición |
| --- | --- |
| invalid_mode | Modo fuera de los cinco admitidos |
| invalid_fallback | Política fuera de none/next/previous/next_then_previous |
| unexpected_fallback | Respaldo distinto de none fuera de modo linear |
| invalid_completion | ID inválido en cohorte o evento |
| duplicate_completion | ID de cohorte repetido |
| empty_completions | Cohorte vacía |
| invalid_query | Consulta no es date estricta |
| duplicate_query | Fecha de consulta repetida |
| invalid_event | Elemento no es NumericEvent |
| unknown_completion | Evento para ID fuera de la cohorte |
| invalid_time | Timestamp no es datetime estricto sin zona |
| duplicate_event | ID/timestamp repetido, incluso null |
| invalid_value | Valor fuera del dominio numérico finito o None |
| interpolation_domain | Resultado interpolado no finito |

## Casos y aceptación

[cases/typewell-events.json](cases/typewell-events.json) es nuevo y sintético.
Los eventos numéricos son 0 a las 12:00 del 2 de enero y 16 a las 12:00 del 4:
entre ellos hay 48 horas. Las consultas del 3 y 4 a medianoche están a 12 y 36
horas del primero, por lo que dan 4 y 12 en linear. Los otros modos se comprueban
por selección directa de vecinos. Hay nulls inicial, interior y final y una
completación sin eventos; las salidas esperadas son constantes del fixture.
La matriz adicional comprueba los cuatro respaldos: next selecciona cero en el
extremo inicial, previous selecciona 16 en el null terminal y todas las políticas
lineales devuelven None después del último timestamp observado. Las consultas
interiores siguen dando 4 y 12, incluso si hay respaldo configurado.

`tests/test_typewell_events.py` prueba los cinco modos por API pública, cero,
valores negativos, prioridades, extremos, nulls, ausencia, duplicados, horas
distintas en un día, microsegundos, fechas mensuales con huecos y año bisiesto,
tipos, valores no finitos, calendario mínimo/máximo, inmutabilidad y permutación.
Añade oráculos mensuales bisiestos, cota observada inclusiva con horas, null
terminal frente a consulta posterior, eliminación del null terminal, único
valor disponible, series vacías/solo nulls, duplicados con respaldo, validación
de políticas y compatibilidad de las salidas anteriores por defecto.
La suite también vuelve a probar el pronóstico P50 independiente. El PR registra
SHA exacto, wheel y suite desde la API instalada con Python -I fuera del checkout.
No se declara cotejo exhaustivo con software externo ni verificación de otras
versiones de Python o sistemas operativos.
