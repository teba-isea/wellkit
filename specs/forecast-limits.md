# Corte definitivo por tasa, fecha o acumulado

Completa «Corte de un pronóstico por límites de tasa, tiempo o acumulado, según
el caso definido» para las curvas Arps existentes y el calendario finito de #53,
en el dominio numérico declarado. Cruce **continuo**, incluido dentro del día,
con paro definitivo en el primero. No hay reinicio por un reset posterior,
selección de familia, ajuste ni interpretación económica/operativa del umbral.
No se cambia la convención de cierre de #53 ni ningún módulo previo, TODO,
infraestructura o dependencia.

## API mínima y observaciones temporales

```python
from datetime import date
from math import log
from petro_methods._kernels.decline.arps_schedule import Segment, Schedule
from petro_methods._kernels.decline.forecast_limits import forecast

schedule = Schedule([
    Segment(date(2024, 2, 1), date(2024, 2, 15), log(2)/14, 0, 'reset', 120),
    Segment(date(2024, 2, 15), date(2024, 3, 1), 1/15, 1, 'continuous'),
    Segment(date(2024, 3, 1), date(2024, 5, 1), 0, 0.5, 'reset', 90),
])
result = forecast(schedule, start=date(2024, 2, 1), horizon=date(2024, 5, 1),
                  minimum_rate_bbl_day=40)
print(result.stop, result.causes, result.volume_bbl)
print(result.rows[-1])
```

Acepta los tipos concretos Model exponencial, Model general Arps (0<=b<=1) y
Schedule. No acepta otros modelos/objetos parecidos. start y horizon son date
sin hora, start<horizon, dentro del dominio fuente. Para Schedule se exige toda
la cobertura [start,horizon]; sus huecos/solapamientos ya están rechazados por
#53. Fechas de entrada son instantes al **inicio del día**. Para cortar al cierre
del 29 de febrero, time_limit es 1 de marzo. No se suma un día automáticamente.

El tiempo continuo es días naturales de 24 h, sin zonas horarias/DST. stop y
los extremos de las filas son datetime sin zona, redondeados a microsegundos.
elapsed_days y duration_days conservan la evaluación float anterior al redondeo.
No se afirma resolución menor de un microsegundo: un corte positivo que redondee
al inicio se rechaza. No se consulta ni recorta una lista de filas mensuales.

Límites opcionales, inclusivos:

| Argumento | Condición de corte |
| --- | --- |
| minimum_rate_bbl_day | Primer instante q<=umbral, en bbl/d |
| time_limit | Primer instante t>=fecha explícita; si ya pasó al inicio, corta allí |
| cumulative_limit_bbl | Primer instante con volumen>=objetivo, en bbl, según base explícita |

Sin límite alcanzado se produce hasta horizon; el horizonte es una cota de
consulta, no un evento económico. q0 debe ser positivo por los contratos Arps.
El umbral de tasa puede ser cero: ninguna curva Arps positiva lo alcanza en un
tiempo finito, aunque una operación float pueda subdesbordar. No se trata ese
subdesbordamiento como cruce: se rechaza si una tasa necesaria no es representable.
Una tasa inicial ya <=umbral produce paro inmediato, volumen cero y filas vacías.
No se admiten curvas de tasa inicial cero ni cierres operativos implícitos.

## Base del volumen y resultado

Si se declara cumulative_limit_bbl es obligatorio cumulative_basis:

- `'incremental'`: objetivo desde start, sin histórico. historical_bbl debe estar
  ausente, para no ignorar datos que el llamador pudiera creer incluidos.
- `'total'`: exige historical_bbl finito no negativo, acumulado histórico **al
  inicio de start**. Objetivo incremental=max(0,límite-histórico). Un objetivo
  ya cubierto corta inmediatamente; el histórico real no se reduce al límite.

Sin objetivo acumulado no se aceptan base/histórico. El objetivo cero es válido
y corta en start. None es ausencia de límite, nunca cero inferido. Entradas
numéricas int/float finitas, sin bool/cadenas, y no negativas. No se modifica
modelo, calendario ni histórico; las curvas/cambios deben estar declarados antes.

Result inmutable contiene stop, elapsed_days, causas y not_reached, volumen
incremental, histórico/total cuando fueron declarados y tupla de LimitedRow.
`causes` incluye todos los límites simultáneos en orden tasa, fecha, acumulado,
horizonte (`rate`, `time`, `cumulative`, `horizon`). not_reached enumera límites
configurados que no fueron causa antes del paro; no afirma que sean imposibles
para una extrapolación posterior que aquí no se realiza. `horizon` es causa si
se termina en él, también cuando empata con un límite real.

Las filas son ventanas reales [start,stop), por mes natural; no hay fila inicial
ficticia. La última puede terminar dentro de un día. volume_bbl es su integral,
cumulative_bbl siempre incremental desde start y partial_month indica si no es
un mes completo. Ni un reset ni un nuevo mes reinician el acumulado. No se
multiplica volumen mensual por fracción de días transcurridos.

## Fronteras de calendario y paro definitivo

Se recorre cada curva local, no la tasa de cierre mensual de Schedule. Los
modelos locales se obtienen con parámetros públicos del tramo, su tasa al inicio
y `anchoring.reanchor` de #50. Los D/b y la continuidad/reset siguen siendo los
que #53 declaró. Se examinan los dos lados de una frontera:

- Un cruce por la izquierda detiene definitivamente aunque el tramo siguiente
  reinicie a una tasa más alta en la misma fecha.
- Un salto descendente con q_derecha<=umbral detiene en esa frontera, aun cuando
  q_izquierda fuese mayor. Puede empatar con fecha o acumulado.
- No se produce volumen instantáneo en un salto. No se evalúan resets posteriores
  como una autorización para reactivar producción después del primer paro.

Result declara rate_before_bbl_day (izquierda, None si el paro es inmediato) y
rate_after_bbl_day (derecha, del calendario fuente, **no producción reactivada**).
Cada LimitedRow.rate_bbl_day es la tasa izquierda de la ventana que produjo su
volumen. Así no se atribuye al tramo previo una tasa reiniciada posterior.
Esta presentación es propia de la salida de cortes; `Schedule.rate` y su cierre
mensual continúan usando el lado derecho, sin cambios. En el fin terminal de
Schedule la tasa derecha disponible es su valor terminal definido por #53.

## Evaluación, tolerancias y rango

Para cada curva se usa la tasa/declinación local de #50. Si q es su tasa inicial,
D local y b, el tiempo para alcanzar r>0 por debajo de q es:

```
t = ln(q/r)/D                                  b=0, D>0
t = ln(q/r)*exprel(b*ln(q/r))/D                  b>0, D>0
exprel(x)=expm1(x)/x, exprel(0)=1
```

ln(q/r) se evalúa con log1p de la diferencia relativa para tasas casi iguales.
Para D=0 no hay cruce futuro de tasa menor. Umbrales iguales/superiores cortan
al inicio. Los volúmenes de días completos se evalúan con Model.volume público;
se derivan únicamente los extremos fraccionarios (<1 día) a partir del Model
reanclado al día anterior, usando las mismas identidades analíticas Arps:
expm1 para exponencial, log1p/expm1 para 0<b<=1. Se suman intersecciones de tramos,
sin prorrateo. Los extremos de un corte pueden ser fraccionarios y los tramos
siguen limitados a fechas enteras explícitas.

Para acumulado se busca el residuo incremental dentro del tramo actual: constante
usa t=V/q; los demás usan 80 bisecciones de la integral unitaria, con prueba de
residuo relativa <=1e-10. La normalización por q evita desbordar la integral de
un horizonte sin cortar cuando el volumen producido hasta el corte sí cabe.
Se limita la búsqueda a la primera fecha/tasa ya candidata. No se calcula un
límite de EUR ni se convierte un objetivo asintótico en cruce finito.

Empates temporales: tolerancia absoluta 1e-9 días (86,4 microsegundos). Candidatos
así próximos al extremo del tramo se normalizan a esa frontera; se informa el
conjunto de causas y se conserva el primer tiempo resultante. Si la integral
unitaria al extremo queda por debajo del objetivo por <=1e-12 relativo, se toma
esa frontera como cruce numéricamente equivalente. No se fuerza artificialmente
el volumen devuelto al número objetivo: se devuelve la integral producida.

Tolerancias de prueba 3e-11 relativa/1e-9 bbl absoluta para los casos publicados,
no una garantía universal. Raíces pequeñas no resueltas, tasas/integrales
subdesbordadas a cero, parámetros o acumulados no representables se rechazan con
ValueError (prefijo numeric_range cuando lo detecta este módulo) o los errores
públicos de #50/modelos. fsum/calendario también pueden lanzar OverflowError.
No se silencian esos fallos como límites alcanzados. Años de date: 1–9999.
Un horizonte positivo es obligatorio, incluso si después se corta inmediatamente.

## Regresión de aceptación y evidencia independiente

`cases/forecast-limits.json` contiene tres oráculos Decimal a 70 dígitos:
exponencial q0=80, D=ln2/10,5, umbral40 a los 10,5 días; constante10 bbl/d,
objetivo incremental305 bbl a los30,5 días; y el calendario de #53 del ejemplo.

**Aceptación #53:** febrero bisiesto, cambio el15 a q(u)=60/(1+u/15), reset a90
el1 de marzo. El umbral40 se cruza tras7,5 días de ese tramo, el22 de febrero a
las12:00. Volumen=`840/ln(2)+900*ln(1.5)`=**1576,7824316440774 bbl**. La fila
sin cortar de #53 publica tasa de cierre90 y volumen1835,69629685068; ninguno
se usa para detectar el corte. Un reset posterior no reactiva la curva.

Las pruebas de API cubren esta regresión, ambos sentidos de salto, igualdad por
izquierda antes de reset ascendente, empate fecha/tasa/acumulado, acumulado
histórico explícito, límites ya cubiertos/no alcanzados, tasa cero como umbral,
ventanas parciales integradas, bisiesto/año nuevo, rango y entradas inválidas.

## Verificación de paquete

Suite del checkout; construir wheel sin deps, instalar --no-deps en venv limpio
sin system-site-packages, copiar tests/specs/cases fuera y ejecutar allí
`python -I -m unittest discover -s tests -v`. Ejecutar el ejemplo literal con -I,
comprobar import de site-packages, hash fuente/instalado y Requires-Dist vacío.
SHA exacto y digest de wheel quedan en el PR. No se verifican otros sistemas/
versiones de Python, datos de campo o idoneidad económica/física de umbrales.
