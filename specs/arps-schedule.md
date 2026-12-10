# Pronóstico Arps por tramos de calendario

Completa «Pronóstico Arps por tramos de calendario.» en el dominio explícito:
tramos finitos y contiguos, fechas date, parámetros Arps diarios por tramo,
continuidad de tasa o reinicio declarado, integrales mensuales y acumulado.
No hay ajuste, elección automática de cambios, estados de UI, paridad legacy,
límites económicos ni corte automático de producción. No se modifica ningún
modelo previo, anclaje de #50, TODO ni archivos comunes. Sin nuevas dependencias.

## API y construcción

```python
from datetime import date
from math import log
from petro_methods._kernels.decline.arps_schedule import Segment, Schedule, forecast

schedule = Schedule([
    Segment(date(2024, 2, 1), date(2024, 2, 15), log(2)/14, 0, 'reset', 120),
    Segment(date(2024, 2, 15), date(2024, 3, 1), 1/15, 1, 'continuous'),
    Segment(date(2024, 3, 1), date(2024, 5, 1), 0, 0.5, 'reset', 90),
])
rows = forecast(schedule, as_of=date(2024, 1, 31), months=3)
for row in rows:
    print(row.month_end, row.volume_bbl, row.cumulative_bbl, row.rate_bbl_day)
```

`Segment(start, stop, decline_per_day, b, mode, q0_bbl_day=None)` es inmutable.
El intervalo es [start,stop), con duración positiva. start/stop son datetime.date
sin hora: pueden ser días intermedios de mes. D es nominal diario **en el inicio
del tramo**, b∈[0,1] adimensional, q0 bbl/d instantáneos al inicio. D>=0; q0, si
se declara, debe ser estrictamente positivo. Los números son int/float finitos,
excluyendo bool, cadenas y ausencias no autorizadas.

mode es obligatorio:

- `'reset'`: exige q0 explícito, incluso en el primer tramo. Puede cambiar la
  tasa discontinuamente respecto al final anterior. No se infiere un cierre o
  evento operativo; es un reinicio matemático declarado por el llamador.
- `'continuous'`: exige q0=None, sin valor alternativo que pueda ignorarse.
  Hereda la tasa del tramo anterior evaluada en el instante start mediante
  `anchoring.reanchor`, API pública de #50. No puede ser el primer tramo.

En ambos casos D y b se declaran de nuevo y se interpretan en ese nuevo origen.
Continuidad se refiere **solo a la tasa**, no a D, b o su derivada. Cambiar D/b
puede cambiar la forma desde la frontera. Los valores D/b no se toman del tramo
anterior por omisión ni se declaran respecto a un origen global desconocido.

`Schedule(segments)` toma una copia tuple de un iterable no vacío de Segment
concretos, ya ordenado. Es inmutable, igual que sus Model internos. Cada stop
debe coincidir exactamente con el siguiente start. Huecos, solapamientos,
duplicados y entradas fuera de orden se rechazan: no se ordenan, rellenan ni
resuelven por precedencia. Los intervalos nunca son abiertos al infinito.
`start` y `stop` son propiedades de cobertura global.

## Curva local, integral y partición de la misma curva

La tasa de un tramo con edad u=(fecha-start).days es la de `arps_general.Model`:

```
q(u) = q0 (1+b D u)^(-1/b)           b>0, [bbl/d]
q(u) = q0 exp(-D u)                 b=0, [bbl/d]
V(a,z) = sum_tramos Model.volume(max(a,start), min(z,stop))   [bbl]
```

Solo se suman intersecciones no vacías. Se llama a la integral pública, no se
duplica la matemática Arps, y se acumula con fsum. D=0 admite tramos constantes;
q0=0 no se utiliza para insertar cierres silenciosos. No se comprimen huecos.

Para partir una **misma curva** sin cambiarla, D del tramo nuevo debe ser su
valor local y b debe conservarse. Obtener esos parámetros con
`anchoring.reanchor(original, at=nuevo_start)` y pasarlos al Segment continuo:
q nuevo es heredado y D/b son los trasladados. #50 garantiza identidad de tasas,
volúmenes y D instantáneo desde esa fecha. Repetir sin más el D original de una
hipérbola en cada tramo **no** representa esa misma curva. No se añade otra API
para calcular o inferir esos parámetros.

## Fronteras, cierres y acumulado

`Schedule.rate(at)` devuelve la tasa del tramo que contiene at. En una frontera
interna at=stop_anterior=start_siguiente usa el **tramo nuevo**: continuidad por
la derecha, incluido cualquier reset explícito. No se devuelve la tasa izquierda
si hay un salto. El volumen [a,frontera) solo contiene producción anterior;
el punto de salto no añade volumen por sí mismo.

`Schedule.volume(start,stop)` exige duración positiva y cobertura completa dentro
del calendario. No se extrapola antes de schedule.start ni después de schedule.stop.
Para etiquetar el último cierre se admite además `rate(schedule.stop)`: es el
valor terminal del último modelo evaluado en ese instante, su límite izquierdo.
Esa excepción de lectura no habilita producción después de stop. No hay tramo
nuevo implícito, reset ni estado operativo en el fin del calendario.

ForecastRow y forecast se reutilizan del módulo mensual anterior. as_of debe ser
fin de mes y months entero no negativo, sin bool. La primera fila tiene volumen
y acumulado cero; su tasa es la del inicio del día siguiente a as_of. Después
integra cada mes natural completo, subdividiéndolo en todas sus fronteras de
tramo. Días reales, febrero bisiesto y cambios de año no se aproximan a meses
de duración constante. No se incluye acumulado histórico ni se reinicia el
acumulado por reset; empieza solo en la referencia del forecast.

**Ejemplo de frontera de cierre:** si se reinicia a 90 bbl/d el 1 de marzo, la
fila del 29 de febrero integra la curva anterior de febrero, pero su tasa de
cierre muestra 90 (el instante 1 de marzo). El forecast iniciado as_of=29 de
febrero tiene fila inicial con tasa 90 y volumen cero. El reset no vuelve a
integrar ningún día de febrero. En la última fila del calendario se usa el valor
terminal especial descrito arriba. months=0 puede leer esa referencia terminal;
un mes posterior se rechaza. No se prorratea un último mes parcialmente cubierto:
si falta cobertura hasta su siguiente inicio, se rechaza toda esa petición.

## Validación y límites

Se rechazan fechas con hora/cadenas, intervalos vacíos/invertidos, parámetros
no finitos, D negativo, b fuera de [0,1], q0 nulo/ausente en reset y parámetros
contradictorios con el modo. Las validaciones son ValueError. La continuidad
reutiliza los errores y límites de `reanchor`: si la tasa anterior subdesborda
a cero o no puede representarse, no se inventa una tasa positiva. Un reset sí
es independiente de aquella evaluación porque declara su propia tasa.

Cada integral conserva los límites del evaluador Arps público. Se rechazan
sumas no finitas con ValueError; desbordamientos/errores del modelo o del
calendario pueden producir ValueError/OverflowError. Binary64 puede producir
subdesbordamiento en tasas/volúmenes muy pequeños; no es un límite económico.
No se garantiza precisión para todos los parámetros finitos extremos. Años
permitidos por date: 1–9999. El constructor valida cobertura, no idoneidad
física del calendario de producción. La tolerancia de los casos ensayados es
3e-12 relativa/1e-10 absoluta, no una cota universal.

## Evidencia independiente y reproducción

`cases/arps-schedule.json`: febrero de 2024 con 14 días exponenciales
(q0=120, D=ln2/14), 15 días armónicos continuos (q0 heredado=60, D=1/15),
y reset a 90 bbl/d constantes el 1 de marzo hasta el 1 de mayo. El oráculo
Decimal de 70 dígitos calcula febrero como `840/ln(2)+900*ln(2)` bbl; marzo
es 2790 bbl y abril 2700. La tasa izquierda al 1 de marzo es 30, la derecha
90. No se llama a Schedule o a la integral de producción para crear el fixture.

Las pruebas de API ejercitan forecast, acumulado, mes bisiesto, cambio a mitad
de mes, continuidad con D/b nuevos, reset interno/de cierre, lectura terminal,
partición de la misma curva para b=0, casi 0, 0,5, casi 1 y 1, constante, año
nuevo, snapshot inmutable y rechazo de huecos/solapamientos/rango.

Desde checkout ejecutar `PYTHONPATH=src python -m unittest discover -s tests -v`.
Construir wheel sin deps y instalarla --no-deps en venv limpio sin system-site-packages.
Copiar tests/specs/cases fuera del repo y ejecutar allí
`python -I -m unittest discover -s tests -v`. Ejecutar también el ejemplo anterior
con -I; verificar import desde site-packages, hash fuente/instalado y Requires-Dist
vacío. SHA exacto, hash de wheel y resultados quedan en el PR. No verificados
otros sistemas/Python, datos de campo ni semánticas UI/legacy.
