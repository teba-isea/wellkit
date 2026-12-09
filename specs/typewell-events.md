# Consulta y relleno de eventos numéricos sobre calendario explícito

## Alcance

Contrato nuevo, independiente, biblioteca estándar y casos sintéticos. Delimita
la capacidad de TODO.md línea 27 en la base
`ccf407d892ef1231eb63a18408c25ac2774be57e`:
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
selección de registros por índice, variantes de interpolación con respaldo,
comportamiento dependiente de cursor, conversiones de zona horaria y cualquier
certificación de paridad completa. No convierte valores condicionales a cero:
no admite expresiones condicionales ni infiere sus resultados.

## API y unidades

```python
from datetime import date, datetime
from petro_methods.typewell.events import NumericEvent, fill_events

rows = fill_events(
    [NumericEvent('A', datetime(2024, 1, 2, 12), 0),
     NumericEvent('A', datetime(2024, 1, 4, 12), 16)],
    [date(2024, 1, 3), date(2024, 1, 4)],
    completion_ids=['A', 'B'], mode='linear',
)
assert [(r.completion_id, r.value) for r in rows] == [
    ('A', 4), ('A', 12), ('B', None), ('B', None)]
```

`fill_events(events, queries, *, completion_ids, mode)` recibe iterables finitos:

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

El cliente suministra una magnitud y unidad coherentes para cada serie y sus
consultas. El resultado conserva la unidad del valor; el peso de interpolación
es adimensional. No se infieren ni convierten unidades. En particular, una
presión interpolada sigue siendo presión; una tasa puntual sigue siendo tasa.
No debe pasarse directamente a forecast_p50 como si fuera volumen mensual bbl.

## Reglas y extremos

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
uniformes. No hay extrapolación ni respaldo en otro modo. Con un único evento
numérico solo su coincidencia exacta devuelve valor. Un null posterior no crea
un extremo numérico para interpolar. En febrero bisiesto se cuenta su duración
real, sin comprimir meses ausentes.

La interpolación usa suma convexa de float para evitar el desbordamiento de
v1−v0 con signos opuestos. Se permite el redondeo/subdesbordamiento de float;
una separación muy grande puede perder resolución relativa. Se rechaza un
resultado no finito. No se mutan entradas; permutaciones válidas dan igual salida.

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
Orden de validación: modo, cohorte (ID/duplicado/vacío), consultas (tipo/duplicado),
eventos (tipo/ID/pertenencia/timestamp/duplicado/valor), resultados por ID y fecha.
No se devuelve salida parcial. Iteradores rotos y argumentos no iterables
conservan sus excepciones Python. Se valida todo aunque queries esté vacío.

| Código | Condición |
| --- | --- |
| invalid_mode | Modo fuera de los cinco admitidos |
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

`tests/test_typewell_events.py` prueba los cinco modos por API pública, cero,
valores negativos, prioridades, extremos, nulls, ausencia, duplicados, horas
distintas en un día, microsegundos, fechas mensuales con huecos y año bisiesto,
tipos, valores no finitos, calendario mínimo/máximo, inmutabilidad y permutación.
La suite también vuelve a probar el pronóstico P50 independiente. El PR registra
SHA exacto, wheel y suite desde la API instalada con Python -I fuera del checkout.
No se declara cotejo exhaustivo con software externo ni verificación de otras
versiones de Python o sistemas operativos.
