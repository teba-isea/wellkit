# Anclaje y reanclaje explícitos de curvas Arps

Entrega parcial de «Anclaje y reanclaje de una curva al histórico»: traslado
matemático hacia delante para Arps exponencial/hiperbólico/armónico y reescalado
a una observación positiva declarada, de tasa instantánea o volumen mensual
completo. No hay ajuste ni selección de observaciones/familia. No se reciben ni
modifican series históricas. No incluye pronóstico por tramos ni límites.

## Alcance documental pendiente

Se solicitó consultar exclusivamente el alcance de
`dca-schedule-closure/docs/final-history-proof.json`. Ese archivo no estaba en el
workspace y no se pudo recuperar de la ubicación GitHub inferida ni por búsqueda
del nombre. Se pidió un localizador accesible mientras se implementaba el núcleo
matemático independiente. **No se considera completada la casilla amplia sin
contrastar ese documento.** No se atribuyen al documento requisitos o semánticas
no leídos, ni se importa comportamiento de UI o de estados singulares. La
pendiente es la validación de alcance, no una petición de cambios de infraestructura.

El contrato siguiente es propio, explícito y limitado a los dos tipos Model Arps
ya existentes. No se extiende a Duong/SEPD/PLE, ni se promete un reanclaje inverso
fuera del dominio anterior. No se modifica código de modelos, TODO ni archivos
comunes, y no hay dependencias nuevas o datos/código de proveedor.

## Derivación: traslado matemático del origen

Fuente de las ecuaciones: contratos existentes `arps-monthly.md` y
`arps-general.md`. Esta operación es una identidad algebraica, no necesita
observar ni ajustar datos. Con origen/ancla original A, qA en bbl/d, D_A nominal
en 1/día, b en [0,1] y nuevo origen B>=A, delta=(B-A).days:

```
q(t) = qA (1+b D_A t)^(-1/b)             b>0
q(t) = qA exp(-D_A t)                   b=0
D(t) = D_A/(1+b D_A t)

qB = q_original(B)
D_B = D_A/(1+b D_A delta)
b_B = b
1+b D_A(delta+s) = (1+b D_A delta)*(1+b D_B s)
```

La última identidad prueba `q_nueva(B+s)=q_original(B+s)`. Para b=0 se usa
`exp[-D_A(delta+s)]=exp(-D_A delta)*exp(-D_A s)`. Por integración, todos los
volúmenes [start,stop) con start>=B permanecen iguales, y también la declinación
instantánea D en cualquier fecha futura. b=1 es el armónico; D=0 mantiene la
curva constante. La operación no conserva un acumulado histórico como estado:
forecast siempre acumula desde su propia referencia explícita.

`reanchor(model, *, at)` devuelve un nuevo Model **del mismo tipo exacto**
(exponencial anterior o general). El modelo original permanece intacto. at es
el inicio de una fecha, no un cierre implícito. Solo se permite at>=model.anchor:
no se extrapola hacia un origen anterior ni se atraviesan polos matemáticos.
El parámetro original model.anchor debe conservarse por el llamador si necesita
proveniencia; el nuevo Model contiene únicamente su nuevo origen y parámetros.

## Reescalado explícito: cambia la curva, no ajusta datos

`scale_to_rate(model, *, at, rate_bbl_day)` traslada primero a at, mantiene D_B
y b, y sustituye qB por la tasa instantánea positiva declarada Y en bbl/d.
Equivale a multiplicar la curva futura por alpha=Y/q_original(at). La forma y
la declinación instantánea se conservan; tasas y volúmenes cambian por alpha.
No se llama a fit ni se altera el histórico o el modelo de entrada.

`scale_to_monthly_volume(model, *, observation)` exige un `Observation` mensual
existente de arps_monthly: month primer día, volume_bbl positivo y complete=True.
Se traslada al inicio de ese mes M y se calcula la integral mensual A_M con
q0=1 y los D_M/b conservados:

```
q_nuevo(M) = volumen_observado_bbl / A_M
A_M = integral_[M,siguiente_inicio) curva_con_q0_unitario
```

Es una normalización explícita del modelo a una **integral**, sin convertir
silenciosamente una medición en otra. `V/días` es la tasa promedio mensual, no la
tasa instantánea al inicio o al cierre de un mes con declinación. Solo con D=0
coinciden. Se devuelve un Model cuyo origen es M, desde el que pueden proyectarse
meses futuros. El mes observado puede evaluarse retrospectivamente, pero no se
sobrescribe la observación ni se añade producción al histórico.

Las dos funciones son distintas, con unidades en sus nombres/argumentos. Pasar
Observation como tasa, o un escalar como Observation, se rechaza. No se puede
detectar que el llamador etiquete falsamente como instantánea una tasa promedio:
el contrato exige que declare correctamente qué ha observado. No se escoge
«último mes», no se comprimen ausencias ni se fabrican ceros.

## Ejemplo de API y cierres

```python
from datetime import date
from petro_methods._kernels.decline.arps_general import Model, forecast
from petro_methods._kernels.decline.arps_monthly import Observation
from petro_methods._kernels.decline.anchoring import reanchor, scale_to_rate, scale_to_monthly_volume

original = Model(date(2024, 2, 1), 128, 2/29, 0.5)
shifted = reanchor(original, at=date(2024, 3, 1))
rate_scaled = scale_to_rate(original, at=date(2024, 3, 1), rate_bbl_day=200)
measured = Observation(date(2024, 3, 1), 1500)
volume_scaled = scale_to_monthly_volume(original, observation=measured)
print(shifted)
print(volume_scaled.volume(date(2024, 3, 1), date(2024, 4, 1)))
print(forecast(volume_scaled, as_of=date(2024, 3, 31), months=1)[-1])
```

Todas las fechas son datetime.date sin hora y los tiempos días naturales reales.
Las tasas se evalúan al inicio del día; para observar el **cierre de 29 de febrero**
se debe pasar explícitamente at=1 de marzo. No se suma un día implícitamente a
los argumentos del anclaje. En forecast, por su contrato anterior, las etiquetas
sí son cierres: la primera fila as_of tiene volumen/acumulado cero y tasa de
as_of+1 día. Luego integra meses completos con sus días reales, años bisiestos y
cambio de año. Un modelo anclado el 1 de marzo no puede proyectarse desde una
referencia de enero. Un ancla a mitad de mes no admite normalizar una observación
del mes completo cuyo inicio sea anterior a ese ancla.

## Validaciones y precisión

Entradas numéricas int/float finitas, sin bool/cadenas. q0/observaciones deben
ser estrictamente positivos; D>=0 y b∈[0,1]. D=0 es válido; una observación cero
no lo es: no se infieren cierres operativos o un ajuste nulo. None, ausencia,
volumen parcial y fechas no iniciales de mes se rechazan. Meses con inicio
exclusivo siguiente no representable (diciembre de 9999) también se rechazan.
Tipos Model ajenos, subclases y objetos con API parecida no se interpretan.

AnchoringError(ValueError) tiene un code estable:

| code | Condición |
| --- | --- |
| unsupported_model | Tipo distinto de los dos Model Arps concretos |
| invalid_date | Hora/cadena, mes no inicial o final exclusivo no representable |
| before_anchor | Solicitud fuera del dominio temporal del modelo original |
| invalid_number | Medición/parámetro no finito, nulo, negativo, ausente o tipo incorrecto |
| invalid_observation | Observación mensual no explícita o incompleta |
| numeric_range | Fuente no evaluable, tasa subdesbordada a cero, declinación perdida, integral unitaria nula/no finita o nuevos parámetros no representables |

No se transforma una tasa predicha subdesbordada a cero en un ajuste exitoso a
una observación positiva. Se rechaza el traslado que no puede representar su
curva fuente. El reescalado mensual usa integral unitaria para evitar dividir
observación por un volumen predicho enorme y después multiplicar tasas.
Los cambios de unidades/fecha no están inferidos. Tolerancia ensayada 3e-12
relativa/1e-10 absoluta, no garantía universal para parámetros extremos binary64.
Evaluaciones futuras y acumulado/calendario conservan los límites y errores de
los modelos originales. No se devuelve evidencia de ajuste o calidad estadística.

## Casos y verificación

`cases/anchoring.json` es sintético portable. Origen 2024-02-01, nuevo origen
2024-03-01 (29 días bisiestos), q0=128. Casos: exponencial D=ln(2)/29,
hiperbólico b=0,5 y D=2/29, armónico b=1 y D=1/29. El oráculo Decimal a 70
dígitos deriva tasa local, D local e integral de marzo directamente de las
fórmulas; no llama al módulo. Incluye reescalados a 200 bbl/d instantáneos y
1500 bbl mensuales, con resultados diferentes del promedio mensual.

Pruebas de API: identidad de tasa/integral y D instantáneo, composición de dos
traslados, forecast, b→0/b→1, constante, no mutación, escalado explícito por
integral vs tasa, cero/ausencia/parcial/fechas y rechazo numérico.

Ejecutar suite del checkout, construir wheel sin deps, instalar con --no-deps en
venv limpio, copiar tests/specs/cases fuera del repo y ejecutar allí
`python -I -m unittest discover -s tests -v`. Ejecutar también el ejemplo anterior
con -I, comprobar site-packages, hash fuente/instalado y Requires-Dist vacío.
SHA y hash de wheel quedan en el PR. No verificados otros sistemas/Python ni
series de campo. Sigue pendiente contrastar el JSON de alcance solicitado.
