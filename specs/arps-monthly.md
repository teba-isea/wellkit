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
`months=0` devuelve solamente la fila inicial.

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
La verificación realizada en este cambio fue solo en Linux; no se verificaron
Windows ni macOS. No se modifican configuración de empaquetado ni otros métodos.


## Tabla de errores por capa

| Capa | Condición | Resultado |
| --- | --- | --- |
| prepare | Cero medido dentro de la ventana | Se conserva como observación explícita |
| prepare | Ninguna observación seleccionada | ValueError |
| prepare | Una o dos observaciones válidas | Se conservan; fit decide suficiencia |
| prepare | Duplicados, negativos, no finitos o parciales explícitos seleccionados | ValueError |
| prepare / fit | Fecha no inicial de mes o ventana invertida | ValueError |
| fit | Cualquier cero explícito dentro de su ventana | FitError |
| fit | Menos de tres observaciones positivas en su ventana | FitError |
| fit | Cero fuera de su ventana | No participa |
| fit | Límite superior alcanzado, perfil plano o identificación no finita | FitError |
| forecast | Referencia fuera de fin de mes, meses inválidos o fecha anterior al ancla | ValueError |

Las pruebas separan explícitamente conservación en `prepare` de rechazo en
`fit`, y ejercitan ceros antes de `start` y en `stop` (extremo excluido).
