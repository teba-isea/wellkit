# Arps exponencial mensual

Implementación nueva, autocontenida, Python >=3.11 y biblioteca estándar. Solo
Arps exponencial; los casos son sintéticos. No requiere datos externos.

## Contrato y convenciones

`prepare(observations, *, start=None, stop=None)` recibe `MonthlyVolume(month,
volume_bbl, complete=True)`. `month` es un `datetime.date` del primer día del
mes. Cada volumen medido cubre exactamente `[month, siguiente_inicio)`.
La ventana opcional `[start, stop)` también usa inicios de mes. Se ordenan las
observaciones y se conserva el calendario: un mes ausente no es una observación
ni se sustituye por cero. Dentro de la ventana se rechazan duplicados, valores
booleanos, no finitos, negativos y cualquier `complete` distinto de `True`. Los ceros
medidos se conservan explícitamente. `prepare` exige una selección no vacía,
pero no impone el mínimo de observaciones del ajuste. Filas fuera de la ventana no
participan en la validación de volumen/completitud/duplicación; sus fechas sí
deben ser inicios de mes. Se rechaza una ventana vacía o invertida.

El ancla del modelo es `start`, o el inicio del primer mes seleccionado.
`Model(anchor, q0_bbl_day, decline_per_day)` usa días naturales transcurridos:

```
q(t) = q0 exp(-D t)                    [bbl/d]
V(a,b) = q0 exp(-D a) (-expm1(-D(b-a))) / D   [bbl], D > 0
V(a,b) = q0 (b-a)                            [bbl], D = 0
```

`D` es nominal diario, no efectivo ni mensual. `expm1` evita cancelación cerca
de cero. Las fechas anteriores al ancla no se admiten. El modelo constante
es exactamente `D=0`, con `q0>0`. No se modelan cierres operativos, cambios de
régimen ni producción creciente mediante un D negativo.

## Ajuste e identificación

La entrada pública es `wellkit.decline.fit_monthly(history, Exponential(max_decline_per_day=...),
start=..., stop=...)`. Devuelve `MonthlyFit` con un modelo `Arps` de `b=0`.
Los contratos de preparación y ajuste del núcleo `arps_monthly` se detallan a continuación.

`fit(prepared, *, start=None, stop=None, max_decline_per_day=1.0)` selecciona
su propia ventana opcional `[start, stop)` de inicios de mes sobre los datos
preparados. Si se especifica `start`, pasa a ser el ancla del ajuste; en otro
caso se conserva el ancla preparada. No se pueden recuperar observaciones
excluidas en preparación. El ajuste rechaza cualquier cero explícito dentro
de su ventana, aunque haya tres o más observaciones positivas. Exige al menos
tres observaciones positivas después de seleccionar la ventana. Ceros fuera
de esta ventana no impiden el ajuste. Luego minimiza la suma **sin ponderar** de
residuales al cuadrado entre volúmenes mensuales observados y sus integrales.
No transforma volúmenes a tasas promedio para ajustar ni hace regresión logarítmica.
Para cada D, si `A_i(D)` es la integral con q0 unitario:

```
q0(D) = sum(A_i V_i) / sum(A_i A_i)
SSE(D) = sum((q0(D) A_i - V_i)^2)
```

Internamente se escalan volúmenes y se desplaza temporalmente el perfil al
primer mes medido para reducir desbordamientos; se devuelve q0 en el ancla
original. Se explora `[0, max_decline_per_day]` con una malla uniforme de 256
intervalos más potencias de dos hasta 2^-52 del límite. Se refinan todos los
mínimos interiores detectados con 100 iteraciones de sección áurea y se comparan
los extremos. Una mejora sobre un ajuste constante exacto de orden de redondeo
conserva D=0.

`FitResult` declara SSE en bbl², límite usado, si D=0 e identificación limitada.
`FitError` declara fallo si el óptimo llega al límite superior (tolerancia relativa
1e-8), si el perfil varía menos de 1e-14 de la energía normalizada, si el perfil
no puede evaluarse o si q0/SSE no son finitos. Un límite debe ampliarse de forma
explícita y revisarse. No se devuelve el extremo superior como ajuste exitoso.

Tres observaciones permiten intentar el ajuste, pero no garantizan información
suficiente con ruido o una ventana corta. La malla y la precisión finita no
certifican unicidad ni un mínimo global, y no se calculan intervalos de confianza.
El límite superior es numérico y configurable; no constituye una restricción
física universal. D=0 puede ser un óptimo restringido para datos crecientes y no
prueba que el yacimiento tenga producción constante. La bandera de límite cero
permite reconocer esa situación. No se infiere un cero medido a partir de una
observación ausente.

## Proyección y cierres

`forecast(model, as_of=fecha_fin_de_mes, months=N)` devuelve una tupla de filas
con etiqueta `month_end`, volumen incremental `volume_bbl`, volumen acumulado
desde `as_of` `cumulative_bbl` y tasa instantánea `rate_bbl_day`.
La primera fila es el cierre de referencia con incremento y acumulado cero.
Las siguientes integran meses completos, con sus duraciones reales y años
bisiestos. El cierre de un día representa el instante inmediatamente posterior
a ese día: cierre de 31 de enero = inicio de 1 de febrero; cierre de febrero =
inicio de marzo. El acumulado es de la proyección, no producción histórica.
`months=0` devuelve solamente la fila inicial. Cada cierre requiere que el
primer día siguiente sea representable, incluido el cierre de referencia.
El último mes proyectable completo es noviembre del año 9999.

En el límite exponencial se evalúa el producto de D por días en coma
flotante, también si D se entregó como entero. Para D positivo muy grande,
la tasa puede redondear a cero y la integral desde el ancla tiende a q0/D.
Con q0 = 100 bbl/d, D = 10³⁰⁸ d⁻¹ y dos días, la integral es aproximadamente
10⁻³⁰⁶ bbl. Es un control de aritmética binaria, sin interpretación de campo.
El [caso de regresión](../tests/test_dca_rejections.py) usa tolerancia relativa
10⁻¹⁴ y absoluta cero para distinguir esta integral de cero. En cambio, se
rechaza cualquier fila cuya tasa, volumen o acumulado resulte no finito,
incluso si el desbordamiento se produce solo al sumar los meses.
Cuando el decaimiento o la tasa al inicio son subnormales, se emplea el
producto en precisión extendida antes de redondear. La integración constante
usa una razón exacta en ese extremo. En el control con q0 = 100 bbl/d,
D = 0,5 d⁻¹ y ancla en enero de 2024, la integral de febrero de 2028
es aproximadamente 2,08 × 10⁻³²² bbl. El oráculo Decimal de
[la prueba de disponibilidad](../tests/test_monthly_forecast_methods.py)
exige un error absoluto de hasta un ULP subnormal. La escala corresponde
a un control numérico de extrapolación.

## Casos y evidencia reproducible

Desde la raíz del checkout:

```sh
PYTHONPATH=src python -m unittest discover -s tests -p test_arps_monthly.py -v
PYTHONPATH=src python examples/arps_monthly.py
```

- `cases/arps-monthly-forecast.json`: q0=80 al cierre de 2025-01-31,
  D=ln(2)/28. Febrero integra 1615.818445795639 bbl y cierra a 40 bbl/d.
- `cases/arps-monthly-fit.json`: ancla 2024-02-01, q0=128,
  D=ln(2)/29. Febrero=2677.6419958899164, marzo ausente,
  abril=653.2356053642561 y mayo=326.08803467783173 bbl.
  Mayo cierra a 7.098854316124155 bbl/d; junio integra
  152.00883237283335 bbl y cierra a 3.4655959168331627 bbl/d.
- `cases/arps-monthly-constant.json`: D=0, q0=10 bbl/d, con meses
  de 29, 30 y 31 días y marzo ausente.
- `cases/arps-monthly-measured-zero.json`: marzo es un cero medido;
  `prepare` lo conserva y `fit` lo rechaza dentro de su ventana.

Las pruebas también cubren meses duplicados/parciales, negativos y no finitos,
ventanas, mínimo de tres observaciones, límites de identificación, SSE sin
ponderar con ruido, cambio de año y validación de fechas de proyección.
El ejemplo contiene los tres valores sintéticos de febrero/abril/mayo en el
propio script; no lee fixtures ni depende de `specs`. El fixture JSON
interoperable se conserva por separado. Muestra las filas de mayo/junio con
unidades. Después de instalar el wheel puede copiarse fuera del checkout y
ejecutarse con `python -I arps_monthly.py`, sin `PYTHONPATH`.

## Códigos de rechazo

`decline.fit_monthly`, `decline.forecast` y `production.forecast_monthly`
comunican los rechazos mediante `WellkitError`, subclase de `ValueError`.
El atributo `code` permite actuar sin depender del texto del mensaje.

| Condición | Código |
| --- | --- |
| Historial o registro incompatible | `invalid_observation` |
| Fecha mensual inválida o ventana vacía por sus límites | `invalid_month` o `invalid_window` |
| Mes repetido o incompleto en la ventana | `duplicate_month` o `partial_month` |
| Volumen negativo, booleano, no numérico o no finito | `invalid_volume` |
| Cero medido dentro de la ventana de ajuste | `measured_zero` |
| Selección sin filas o ajuste con menos de tres meses positivos | `insufficient_data` |
| Modelo o parámetros fuera de dominio, incluidos booleanos | `invalid_model` |
| Óptimo en el límite superior de D o perfil numéricamente plano | `upper_boundary` o `unidentifiable` |
| Horizonte inválido o mes sin cierre representable | `invalid_horizon` o `calendar_domain` |
| Proyección anterior al ancla de Arps | `before_anchor` |
| Perfil, ajuste o proyección fuera de rango numérico | `numeric_range` |

La preparación conserva el cero medido. El ajuste lo rechaza antes de
contar las observaciones positivas. Los [casos de admisión](cases/arps-monthly-rejections.json)
se aplican también al ajuste con b fijo y al experimental con b libre.
Este último exige cinco meses y conserva sus [criterios de identificación](arps-free-b.md).
El código identifica la condición detectada, sin atribuir causas operativas.
