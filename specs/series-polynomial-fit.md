# Ajuste polinómico lineal y cuadrático sobre pares explícitos

## Alcance y casilla

Contrato autónomo con biblioteca estándar Python >=3.11, sin dependencias nuevas
ni datos/código de proveedor. Base: `d94140d398b92ae5cbebc381d19d15a912546e4e`.
Cubre la casilla L79 de TODO.md, `Ajuste de curvas sobre datos explícitos en las
familias cotejadas.`, **solo en las familias polinómicas cotejadas de grados 1 y
2**, incluida selección condicional mediante máscara booleana ya resuelta.

El alcance lineal/cuadrático queda completo. Un alcance general de grados 1–12
o de otras familias queda parcial/no implementado; enumerar esos grados en otra
API no constituye evidencia comparada. No es necesario ampliar grados para
cubrir los dos contratos aquí definidos. Grados 0 y 3–12 se rechazan, no se
presentan como migrados. No se reproduce una API legacy, parser de fórmulas,
flags especiales, selección automática de familia o estado de sesión.
No modifica TODO, Common, otras series o infraestructura. Añade únicamente
series/fit.py, esta ficha, su fixture y sus pruebas.

## API mínima y entrada

```python
from petro_methods._kernels.series.fit import fit_polynomial
model = fit_polynomial([(0, 1), (1, 2), (2, 2), (3, 1000)],
                       degree=1, missing="raise", selected=[True, True, True, False])
assert model.count == 3 and model.excluded == 1
assert model.predict([0, 1, 2]) == (7/6, 5/3, 13/6)
```

`fit_polynomial(points, *, degree, missing, selected=None)` ajusta mínimos
cuadrados ordinarios sin pesos, con intercepto, sobre pares explícitos `(x,y)`
de **una sola serie**. Cada fila completa seleccionada minimiza el mismo
Σ(y−p(x))²; no ajusta errores en x ni impone restricciones a los coeficientes.
No recibe listas separadas que puedan alinearse accidentalmente. El orden de
filas puede ser arbitrario; no necesita un eje ordenado como la interpolación.
No transforma unidades, fechas o identidades ni infiere pares o filtros.

`degree` es int Python exacto 1 o 2, sin bool ni subtipos. Selecciona explícitamente
la familia completa de grado **hasta** degree: una solución cuadrática puede
tener coeficiente cuadrático cero y conserva degree=2. No elige automáticamente
lineal por mejor puntuación ni añade regularización.

x e y son int/float Python exactos, sin bool/subtipos, finitos y dentro del rango
float; None indica faltante. Rechaza NaN, infinitos, cadenas y enteros fuera del
rango float. Cero, negativos y −0.0 son medidos. Conserva el valor exacto de cada
int y de cada float binario para el cálculo; no redondea enteros a float primero.
Todos los x deben compartir unidad y todos los y otra unidad, declaradas por el
cliente. La predicción conserva la unidad de y; el error cuadrático tiene unidad
y². No realiza comprobación dimensional.

`selected=None` incluye todas las filas. Otra selección debe ser iterable finito
con **un bool exacto por fila**, sin enteros 0/1, valores nulos ni coerción por
truthiness. Se aplica en el orden original, antes de construir normalización y
sistema. No acepta una función, texto de condición o campo de sesión. La máscara
la resuelve el cliente y el resultado no depende de observaciones excluidas.
Valores no-null de filas excluidas también deben ser numéricos válidos; no se
ocultan errores de tipos mediante el filtro. Null en fila excluida es permitido
y no activa la política de faltantes.

`missing` es obligatorio: `"raise"` rechaza una fila seleccionada si falta x o y;
`"omit"` omite **el par entero**. No rellena null ni mantiene solo un miembro
del par. Nunca inventa x, y, peso o cero. Cuenta cada fila incompleta seleccionada
una vez incluso si faltan ambos valores. Materializa los iterables sin mutarlos.
Valida opciones y máscara, luego cada fila numérica antes de aplicar su selección
y política de faltantes; un error puede interrumpir antes de leer filas posteriores.

## Normalización, representación y rango

Para las n filas seleccionadas completas, exige n ≥ degree+1. Si no se cumple,
falla con `insufficient_points`. Exige al menos degree+1 valores x **distintos
exactamente**; si no, falla con `rank_deficient`. X repetidos se permiten y
conservan el peso de cada ocurrencia, incluso cuando sus y difieren. No deduplica,
no promedia repeticiones y no sustituye un sistema sin rango por menor grado.

Con x mínimo a y máximo b de esos pares, define center=(a+b)/2 y scale=(b−a)/2.
El criterio de rango garantiza scale>0. El eje normalizado z=(x−center)/scale
está en [-1,1] para las filas usadas. Un valor excluido o incompleto no cambia
center/scale. Las diferencias, medias y escala se calculan racionalmente para
admitir ejes ±1e308 y enteros consecutivos por encima de 2**53.

La matriz de diseño tiene filas [1,z] o [1,z,z²]. Resuelve sus ecuaciones
normales por eliminación de Gauss en **fracciones racionales exactas**, sin
formar ni invertir una matriz en float. En aritmética racional, el criterio de
rango de Vandermonde se reduce al número de x distintos; no hay umbral epsilon
oculto ni singularidad decidida por redondeo de momentos. La aritmética exacta
evita amplificar errores de redondeo numérico de las ecuaciones normales.

Valores float próximos pero distintos, incluidos adyacentes, tienen rango
algebraico y se aceptan. Esto **no** garantiza estabilidad estadística ante
perturbación de datos o identificabilidad práctica con ruido. El cliente debe
resolver si la precisión de medición justifica ese rango; no se inventa jitter,
no se calcula número de condición y no se promete robustez a datos perturbados.

Devuelve dataclass inmutable `PolynomialFit(center, scale, coefficients, count,
excluded, omitted, residual_sum_squares)`:

- center y scale: Fraction exactos; no dependen del orden de filas.
- coefficients: tupla de Fraction en potencias ascendentes de **z**, no de x.
  p(x)=c[0]+c[1]z para degree=1; añade c[2]z² para degree=2.
- count: filas seleccionadas completas usadas; excluded: filas con máscara False;
  omitted: filas seleccionadas incompletas bajo missing=omit. Su suma es el total.
- residual_sum_squares: Fraction no negativa Σ(y−p(x))², sin redondear predicciones.
- degree: propiedad len(coefficients)−1; no se reduce si el término final es cero.

La representación estable es el modelo en **z**. No expande coeficientes a x,
lo que puede introducir cancelación o coeficientes fuera de float innecesariamente.
Fraction es parte pública de la representación; puede persistirse exactamente
como pares numerator/denominator. No es un contenedor JSON directo ni se ofrece
serializador, fórmula de texto o adaptador legacy. Coeficientes/SSE racionales
pueden exceder el rango float y siguen siendo resultados exactos válidos.
Los constructores dataclass son contenedores sin validación adicional manual.

## Predicción y composición con R²

`model.predict(queries)` recibe iterable finito de x numéricos válidos y devuelve
tupla de float, en orden de consulta y reteniendo repeticiones. Queries vacíos
producen (). Rechaza None y tipos fuera del dominio. Normaliza cada x exacto y
evalúa el polinomio por Horner racional, convirtiendo solo el resultado final a
float. Se permite redondeo/subdesbordamiento normal al exportar predicciones.
Si una predicción excede float finito falla con `prediction_out_of_range`, sin
infinito ni saturación y sin resultados parciales.

Un polinomio se evalúa en **cualquier x válido**, también fuera del rango de
ajuste: esto es extrapolación del modelo elegido, sin garantía sobre los datos.
No se recorta al dominio ni se usa un relleno automático. No aporta intervalos
de confianza, errores estándar, predicción probabilística o evaluación causal.

R² se compone mediante la API pública existente, sin implementarlo de nuevo:

```python
from petro_methods._kernels.series.numerics import r_squared
xs, ys = [0, 1, 2], [1, 2, 2]
model = fit_polynomial(zip(xs, ys), degree=1, missing="raise")
r = r_squared(zip(ys, model.predict(xs)), missing="raise", min_pairs=2)
assert abs(r.score - 0.75) < 1e-15
```

El cliente debe pasar los mismos pares completos seleccionados si quiere calidad
en la muestra de ajuste. R² describe las **predicciones float exportadas**, que
pueden perder incrementos pequeños sobre centros grandes de y; no usa estado oculto
ni se promete igualdad exacta con 1−SSE/SST del modelo racional. SSE del resultado
sí corresponde al polinomio racional. Con observado constante, la API R² sigue
devolviendo indefinido; el ajuste constante es válido y no inventa R²=1.

## Reproducibilidad, errores y límites

La solución racional es única bajo rango completo y reproducible independientemente
del orden de filas: sumas, normalización, solución y SSE no acumulan redondeos de
float. Esto no implica resultados idénticos para datos que el cliente haya
redondeado de forma distinta antes de llamar. No convierte fechas ni infiere una
unidad o condición. El resultado no depende de llamadas anteriores.

SeriesError con texto estable: `unsupported_degree`, `invalid_missing_policy`,
`invalid_selection`, `invalid_number`, `incomplete_pair`, `insufficient_points`,
`rank_deficient`, `prediction_out_of_range`. Iterables no válidos/rotos y pares
mal formados conservan su error Python original. El solver verifica pivotes
exactos como defensa adicional aunque el criterio de x distintos ya establece
rango completo. No hay fallback silencioso.

Las fracciones, sistemas y pares se materializan; el coste y tamaño de enteros
pueden ser altos. Está pensado para los dos grados pequeños documentados, no
para grados 3–12, muestras masivas, optimización global o familias no polinómicas.
No necesita ampliar grados para cubrir los casos cotejados; cualquier ampliación
requeriría contrato, referencia independiente y pruebas adicionales.

## Casos y evidencia independiente

[cases/series-polynomial-fit.json](cases/series-polynomial-fit.json) es sintético,
portable y tiene expectativas constantes en fracciones o float. Incluye casos
exactos y con residuo no cero. Para [(0,1),(1,2),(2,2)], la recta es
7/6+x/2, SSE=1/6; en z=x−1 tiene coeficientes [5/3,1/2].
Para x=[−2,−1,0,1,2], y=[4,1,1,1,4], la cuadrática es
17/35+(6/7)x² y SSE=18/35; en z=x/2 da [17/35,0,24/7].
No se generan expectativas llamando a la implementación.

Las pruebas usan oráculos independientes: covarianza centrada para la recta y
proyección sobre x²−media(x²) para la cuadrática simétrica, sin solver matricial.
Cotejan máscara contra subconjunto explícito y contra resultado sin filtrar,
permutaciones, traslación/escala, x repetidos y adyacentes, rango insuficiente,
x=±1e308, escala 1e−300, y extremos, overflow de predicción, null/cero y composición
con R² mediante su API pública. Solo cubren grados 1 y 2; no afirman paridad con
un evaluador o proveedor anterior.

El PR registra SHA exacto y suite completa separada en fuente y contra wheel
instalada en venv nuevo sin paquetes del sistema. Las pruebas instaladas usan
copias portables de tests/specs, `python -I` y directorio fuera del checkout;
verifican importación desde site-packages sin fuente en sys.path. No verificado
en otras versiones de Python, sistemas operativos o software proveedor.
