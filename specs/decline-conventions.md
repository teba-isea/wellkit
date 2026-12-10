# Conversión de declinación nominal y efectiva

## Estado y alcance

Contrato e implementación nuevos, Python >=3.11, solo biblioteca estándar.
Cubre la casilla «Conversión entre declinación nominal y efectiva con intervalo
explícito» para exponencial (`b=0`), hiperbólica (`0<b<1`) y armónica (`b=1`).
Incluye efectiva secante y tangente, con ventana positiva explícita. No modifica
Arps mensual. No declara paridad con ningún producto. Quedan fuera `b>1`,
producción creciente, conversiones mixtas, cambios de régimen, ajustes de datos
y tasas promediadas de volumen. Estos límites son decisiones del contrato,
no restricciones universales de los métodos de declinación.

## API y entradas

Importar desde `petro_methods._kernels.decline.conventions`:

```python
from petro_methods._kernels.decline.conventions import (
    nominal_to_effective, effective_to_nominal,
)

# Nominal diario fraccional, pérdida efectiva secante de una ventana de 30 días.
e = nominal_to_effective(0.01, interval=30, b=0.5)
d = effective_to_nominal(e, interval=30, b=0.5)
# d ≈ 0.01 por día; e ≈ 0.2438563327032136 (fracción de pérdida).
percent = nominal_to_effective(0.01, interval=30, b=0.5,
                               effective_unit="percent")
```

Ambas funciones reciben una tasa posicional y las siguientes opciones por nombre:

| Entrada | Dominio y significado |
| --- | --- |
| `nominal` | `int` o `float` finito >=0, **fraccional** por unidad de tiempo; 0.1/año significa 10% nominal/año |
| `effective` | Pérdida en la ventana, [0,1) o [0,100) según unidad explícita |
| `interval` | Obligatorio, `int` o `float` finito >0, en la unidad temporal recíproca de nominal |
| `b` | `int` o `float` finito en [0,1], por defecto 0 |
| `convention` | `"secant"` por defecto, o `"tangent"` |
| `effective_unit` | `"fraction"` por defecto, o `"percent"`; afecta exclusivamente la efectiva |

No se admiten booleanos, cadenas, `None` ni otros tipos numéricos. Las entradas
numéricas se convierten a `float`. No hay inferencia de año/mes/día ni calendario:
por ejemplo, nominal 0.36/año e intervalo 1 año equivalen a 0.03/mes y 12 meses.
Un porcentaje nominal debe dividirse explícitamente por 100 antes de llamar.
Una efectiva porcentual de 50 requiere `effective_unit="percent"`.

## Definición, ventana y límites continuos

`D` es la tasa nominal **instantánea al inicio de la ventana**, `T` su duración
y `e` la efectiva fraccional. Para secante se mide la pérdida real entre las
tasas instantáneas de ambos extremos, no entre volúmenes mensuales:

```
q(T)/q(0) = exp(-D*T)                  b = 0
q(T)/q(0) = (1 + b*D*T)^(-1/b)        0 < b <= 1
e = 1 - q(T)/q(0)

D = -log(1-e)/T                      b = 0
D = expm1(-b*log1p(-e))/(b*T)         0 < b <= 1
```

Para tangente, `e=1-exp(-D*T)` y `D=-log(1-e)/T`, independientemente de `b`.
Es el equivalente exponencial de la pendiente logarítmica inicial; para `b>0`
no representa la pérdida secante de la curva hiperbólica. Se valida `b` incluso
cuando la convención tangente no lo usa.

En `b=1`, la secante cumple `e=D*T/(1+D*T)` y
`D=e/((1-e)*T)`. El límite `b→0` es exponencial. `D=0` y `e=0` convierten a
cero exactamente. Para una ventana posterior de una misma curva hiperbólica,
la tasa inicial cambia a `D(t)=D(0)/(1+b*D(0)*t)`; no debe reutilizarse la
nominal inicial sin desplazarla. La efectiva no se anualiza multiplicando por
la duración ni se divide por T para producir una tasa efectiva por tiempo.

## Salidas, precisión y rechazos

Cada llamada devuelve un solo `float`, sin estado ni resultados parciales.
Usa `log1p` y `expm1`; evalúa los cocientes `log1p(x)/x` y `expm1(x)/x`
con límite 1 cuando x es cero, evitando dividir por b subnormal. No redondea
a porcentajes enteros ni impone un umbral arbitrario para sustituir b por cero.

`DeclineConventionError(ValueError)` expone `.code` estable:

| Código | Condición |
| --- | --- |
| `invalid_number` | Tasa, intervalo o b con tipo inválido, no finito o entero no convertible a float finito |
| `invalid_interval` | Intervalo <=0 |
| `invalid_b` | b fuera de [0,1] |
| `invalid_convention` | Opción distinta de secant/tangent |
| `invalid_unit` | Opción distinta de fraction/percent |
| `invalid_nominal` | Tasa nominal negativa |
| `invalid_effective` | Efectiva negativa o >= pérdida completa en la unidad elegida |
| `numeric_range` | Exposición D*T no finita o redondeada a cero, resultado positivo no representable, conversión de porcentaje que subdesborda a cero o efectiva calculada que redondea a 1/100 |

La validación se hace en este orden: tipo/finitud de la tasa, intervalo, b,
convención, unidad, dominio de la tasa, cálculo. La omisión de argumentos
obligatorios o nombres de argumentos inválidos produce `TypeError` de Python.
No se promete conversión para toda combinación de floats finitos: se rechaza
un producto D*T desbordado aunque otra evaluación algebraica pudiera evitarlo.
Tampoco se garantiza exactitud relativa de tasas nominales recuperadas cuando
e está tan cerca de 1 que su precisión original se perdió. El redondeo y
subnormales dependen de la aritmética float de la plataforma.

## Fixture y aceptación

[cases/decline-conventions.json](cases/decline-conventions.json) es JSON estándar
sin NaN/Infinity. Contiene entradas completas, identificadores únicos, resultados
sintéticos analíticos y rechazos con código esperado. Los resultados de referencia
son: exponencial con `D*T=ln(2)` pierde 1/2; hiperbólica con b=1/2 y D*T=2
pierde 3/4; armónica con D*T=1 pierde 1/2. Los casos no provienen de un producto.
Las pruebas adicionales incluyen no finitos, tipos inválidos, saturación, límites
continuos, cambio de unidad, ventanas consecutivas y tasas de orden 1e-20.
Comparación ordinaria: tolerancia relativa 1e-12 y absoluta cero; no se compara
una tasa pequeña usando solo tolerancia absoluta.

Verificación desde el checkout para desarrollo:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
```

Validación de entrega: construir wheel e instalarlo con `pip --no-deps` en un
venv nuevo; desde un directorio externo ejecutar `python -I` para confirmar que
`petro_methods._kernels.decline.conventions.__file__` pertenece al venv y llamar ambas
funciones; ejecutar la suite completa y propia contra esa instalación, más
el ejemplo Arps existente y `git diff --check`. Los comandos, resultados y
artefactos de validación se registran en el PR de entrega, sin una ruta de
workspace requerida. Se verificó Linux/Python 3.12; no se verificaron
macOS, Windows, Python 3.11/3.14 ni Actions hospedadas.

## Fuentes y decisiones

Fuente primaria independiente: SPEE, *Recommended Evaluation Practice #6 —
Definition of Decline Curve Parameters*, versión 1.0, Spring 2002, páginas 1–4.
El [índice de SPEE](https://spee.org/recommended-evaluation-practices/) enlaza el
[PDF de REP #6](https://www.dropbox.com/scl/fi/4opvoa8ms9dv09ikq2pn8/REP06-DeclineCurves.pdf?rlkey=2kcb0l0yw4oxgvdv175gbvfph&dl=0).
Se consultaron las definiciones y ecuaciones; no se copió código ni datos de
proveedores. La T explícita, los nombres de API, unidades, dominio acotado,
errores y política de rango numérico son decisiones nuevas de esta ficha.
