# Raíz acotada y calidad de ajuste R² sin estado

## Alcance

Especificación autónoma con biblioteca estándar Python >=3.11, sin dependencias
nuevas ni código/datos de proveedor. Base exacta:
`67a5f6f062f89256eb364a7266ef10536a7f74f6`. Completa estas casillas de TODO.md,
sin editarlo:

- L78: `Búsqueda de raíz con función e intervalo explícitos.`
- L80: `Cálculo de calidad del ajuste (R²) sin estado de sesión.`

No quedan partes parciales de estas dos casillas dentro de este contrato.
No implementa ajuste de curvas, optimizador global, selección de modelos o
búsqueda automática de intervalos. Solo añade numerics.py y pruebas/ficha/fixture
propios; no modifica otras series, infraestructura, índices o configuración.

## Dominio numérico y unidades

Entradas numéricas son int/float Python exactos, excluidos bool y subtipos,
finitos y dentro del rango float. Rechaza NaN, infinitos, cadenas y enteros fuera
de ese rango. None solo representa valor faltante en los pares de R². Cero y
negativos son válidos. Las llamadas no leen estado de sesión ni mutan entradas.

En raíz, x, lower, upper y x_atol comparten unidad; x_rtol es adimensional;
f(x) y f_atol comparten otra unidad. En R², observado y predicho de todos los
pares deben tener la misma magnitud/unidad, resuelta por el cliente. R² es
adimensional. No hay análisis dimensional ni conversiones implícitas de unidades.

## Bisección con función e intervalo explícitos

```python
from petro_methods._kernels.series.numerics import bisect_root
r = bisect_root(lambda x: x*x - 2, lower=1, upper=2,
                x_atol=1e-12, x_rtol=1e-12, f_atol=0, max_iter=100)
assert r.converged
assert abs(r.root - 1.4142135623730951) < 4e-12
```

`bisect_root(function, *, lower, upper, x_atol, x_rtol, f_atol, max_iter)` requiere
una función callable escalar, determinista y **continua** en el intervalo cerrado.
La continuidad es una precondición del cliente: no puede verificarse con un
número finito de evaluaciones. Un salto de signo discontinuo puede satisfacer el
criterio de ancho sin tener una raíz matemática. Tampoco se garantiza unicidad,
raíz global, menor raíz o detección de raíces sin cambio de signo.

La búsqueda opera en floats: lower/upper se convierten a float finito y deben
satisfacer lower < upper **tras la conversión**. Por ejemplo, enteros consecutivos
que redondean al mismo float no forman un intervalo válido. Se evalúan ambos
extremos una vez, incluso si el primero devuelve cero. La función recibe floats
y debe devolver un int/float finito del dominio común; se normaliza su salida a
float. Sus errores/redondeo/subdesbordamiento son responsabilidad de la función.
No acepta None como respuesta ni recupera automáticamente un punto inválido.

Un extremo que devuelve **exactamente cero** es una raíz aceptada con status
`endpoint` (precedencia del izquierdo). En otro caso se exigen signos opuestos
estrictos; si no los hay, falla con `not_bracketed`, incluso si un residuo cabe en
f_atol. Así una tolerancia grande no sustituye un bracket válido. No multiplica
los valores para comprobar signo, evitando desbordamiento/subdesbordamiento.

Las tres tolerancias son explícitas, finitas y no negativas; x_atol y x_rtol no
pueden ser ambas cero. f_atol=0 exige cero exacto para el criterio de residuo.
`max_iter` es un entero positivo, sin bool. No se establecen defaults ocultos.
Después de validar el bracket, acepta un extremo cuyo |f| ≤ f_atol, primero el
izquierdo, con status `residual`. Esto garantiza solo el residuo declarado, no
una cota de error en x independiente de la pendiente.

En cada paso, calcula un punto medio float a partir del punto medio racional
exacto de los extremos, sin sumar/restar primero en float. Evalúa ese candidato
y acepta con las siguientes prioridades:

1. f(mid)=0: `exact`.
2. |f(mid)| ≤ f_atol: `residual`.
3. max(mid−lower, upper−mid) ≤ x_atol + x_rtol*|mid|: `interval`.

El tercer criterio usa el radio **real del candidato redondeado** al bracket,
no supone un punto medio exactamente representable. Bajo continuidad, acota su
distancia a alguna raíz contenida en el bracket; no promete residuo pequeño.
Las comparaciones de distancias/tolerancias usan aritmética racional para evitar
desbordamientos con extremos como ±1e308. Si no converge, sustituye el extremo
que tiene el mismo signo que f(mid), conservando el bracket.

## Resultado y fallos de raíz

Devuelve dataclass inmutable `RootResult(root, value, bracket, endpoint_values,
iterations, evaluations, status)`. bracket y endpoint_values son pares de floats
que conservan los extremos y valores del bracket vigente. `iterations` cuenta
solo evaluaciones nuevas del punto medio; `evaluations` incluye los dos extremos,
de modo que evaluations=iterations+2 en resultados normales. No cuenta como
iteración un estancamiento que reutiliza un extremo. La propiedad `converged`
es True si root no es None.

| status | root/value | Significado |
| --- | --- | --- |
| endpoint | float/float | Un extremo devolvió cero exacto |
| exact | float/float | Un punto medio devolvió cero exacto |
| residual | float/float | Residuo dentro de f_atol, tras validar bracket |
| interval | float/float | Candidato dentro del criterio explícito en x |
| max_iterations | None/None | Agotó las evaluaciones interiores permitidas |
| stagnated | None/None | Punto medio redondea a un extremo y no satisface criterio en x |

Si el punto medio redondea a un extremo pero su radio cumple el criterio en x,
devuelve `interval` usando el valor ya evaluado, sin repetir la función. En
max_iterations se devuelve el bracket después de la última reducción; no se
consume una evaluación adicional para proponer una raíz. En max_iterations y
stagnated **no se presenta una estimación como raíz**. El diagnóstico permite al
cliente decidir si cambia tolerancias o presupuesto, sin reintentos implícitos.

Una función inválida, no finita, no callable, una excepción durante su evaluación
o un intervalo sin bracket producen SeriesError, no un resultado numérico
inventado. `function_evaluation_failed` conserva la excepción original como
`__cause__`. No intercepta KeyboardInterrupt/SystemExit. Ningún error devuelve
un resultado parcial ni intenta explorar fuera del intervalo.

## R² sobre pares explícitos

```python
from petro_methods._kernels.series.numerics import r_squared
r = r_squared([(0, 0), (None, 8), (2, 1)], missing="omit", min_pairs=2)
assert (r.score, r.count, r.omitted, r.status) == (0.5, 2, 1, "ok")
assert r_squared([(1, 0), (2, 0), (3, 0)], missing="raise", min_pairs=2).score == -6
```

`r_squared(pairs, *, missing, min_pairs)` recibe un iterable finito de pares
**(observado, predicho)** ya emparejados por el cliente. No recibe dos secuencias
que puedan alinearse accidentalmente por posición, ni infiere claves o filas.
Cada ocurrencia completa pesa igual; duplicados explícitos conservan su peso.
No reordena, normaliza, ajusta un intercepto ni estima parámetros. Usa R² centrado,
no correlación al cuadrado ni R² ajustado o variante sin centrar.

Para n pares completos, μ=Σobservado/n,
SST=Σ(observado−μ)², SSE=Σ(observado−predicho)² y R²=1−SSE/SST.
La media y ambos sumatorios usan **exactamente el mismo conjunto de pares**.
Un predicho faltante no deja el observado dentro del denominador.
R² puede ser negativo sin límite inferior finito: el predictor puede ser peor
que la media. R²=1 es ajuste perfecto para observados no constantes, R²=0 iguala
el error de predecir su media. No se recorta a [0,1] ni se interpretan causalidad,
validez del modelo, incertidumbre o calidad fuera de muestra.

`min_pairs` debe ser entero >=2, excluido bool. Null es exclusivamente None;
valores inválidos se rechazan incluso en un par cuyo otro elemento es None.
Políticas explícitas:

- `missing="omit"`: elimina el par completo si falta cualquiera de sus valores.
- `missing="propagate"`: si hay pares incompletos devuelve score=None,
  status=`missing_pairs`, conservando conteos.
- `missing="raise"`: cualquier par incompleto falla con `incomplete_pair`.

Valida toda la entrada antes de decidir cobertura o política de faltantes.
Devuelve `R2Result(count, omitted, score, status)`, dataclass inmutable. count
cuenta pares completos; omitted cuenta pares incompletos (también bajo propagate,
aunque no se calcule el score). Si ambos son None, cuenta una omisión, no dos.

Tras aplicar política de faltantes, count < min_pairs produce
`insufficient_pairs` con score=None, incluida entrada vacía. Con muestra
suficiente y SST=0 devuelve `constant_observed` y score=None, **también si SSE=0**:
un ajuste perfecto constante no inventa R²=1 y uno imperfecto no inventa R²=0.
Esta condición se evalúa después del mínimo y no usa un epsilon de varianza.
En otro caso devuelve score float y status=`ok`.

## Estabilidad y errores

R² usa Fraction para preservar enteros y floats binarios suministrados: no
redondea enteros grandes antes de centrar, ni usa la resta inestable de cuadrados
de momentos. SST y SSE pueden exceder o estar por debajo del rango float;
solo se convierte el cociente final. Prueba observados ±1e308 y ±1e−300 y
centros 10**16 con incrementos de una unidad. Si el score final queda fuera de
float finito, falla con `result_out_of_range`; no devuelve −infinito. Admite
redondeo/subdesbordamiento normal de la salida. La bisección no puede recuperar
información perdida por el propio callback al evaluar f.

SeriesError con texto estable: `invalid_number`, `function_required`,
`invalid_bracket`, `invalid_tolerance`, `invalid_max_iter`,
`function_evaluation_failed`, `invalid_function_value`, `not_bracketed`,
`invalid_missing_policy`, `invalid_min_pairs`, `incomplete_pair`,
`result_out_of_range`. Valida opciones antes de invocar callback o consumir
pares. Iterables rotos y pares mal formados conservan su error Python original.
Los constructores dataclass son contenedores, sin validación manual adicional.
La aritmética racional/materialización de pares puede ser costosa; no se ofrece
API streaming o rendimiento de optimizadores especializados.

## Evidencia independiente

[cases/series-numerics.json](cases/series-numerics.json) tiene expectativas
sintéticas constantes: raíces de rectas, x²−2 y x³−8, extremos exactos y R²
perfecto, baseline, negativo, constante, null y vacío. Para observados [1,2,3] y
predichos [0,0,0], μ=2, SST=2, SSE=14 y R²=−6. Las expectativas no se generan
llamando a la implementación.

`tests/test_series_numerics.py` verifica la API pública, raíces analíticas,
criterios separados, llamadas y bracket, estancamiento entre floats adyacentes,
fallos del callback/no bracket, números grandes/pequeños y rechazo de overflow.
El oráculo independiente de R² usa Decimal y la identidad de diferencias por
pares SST=Σ_iΣ_j(y_i−y_j)²/(2n), distinta del cálculo centrado implementado.

El PR registra SHA exacto, versión Python, hash del wheel y resultados separados
de suite completa en fuente y contra wheel instalada en venv nuevo sin paquetes
del sistema. La suite instalada usa copias portables de tests y specs fuera del
checkout con `python -I`, verificando importación desde site-packages y ausencia
del checkout en sys.path. No se han verificado otras versiones de Python,
sistemas operativos o evaluadores proveedores; la continuidad de una función
arbitraria permanece una precondición que no puede comprobarse por muestreo.
