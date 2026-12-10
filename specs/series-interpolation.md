# Interpolación, escalones e integración sobre soporte XY explícito

## Alcance y trazabilidad

Contrato autónomo de biblioteca estándar Python >=3.11; casos sintéticos, sin
código/datos de proveedor ni supuestos de evaluadores anteriores. Completa estas
casillas de TODO.md en la base `3db70f63e0529fc2007f1968c4d06d0952367fa4`:

- L75: `Interpolación de series con pares XY explícitos.`
- L76: `Evaluación de series escalonadas.`
- L77: `Integración de área bajo una serie.`

Las tres están completas dentro del alcance descrito, sin partes pendientes.
Solo añade interpolation.py, pruebas, ficha y fixture propios. No cambia otras
series, calendario, TODO, índices, dependencias ni infraestructura. No ofrece
paridad con software de terceros ni interpreta formatos heredados.

## Dominio común, unidades y orden

`points` es un iterable finito no vacío de pares `(x, y)` de **una única serie**.
x es int/float Python exacto (no bool ni subtipos), finito y dentro del rango
float. y tiene el mismo dominio numérico o None. Rechaza NaN, infinitos, cadenas,
fechas, objetos arbitrarios y enteros fuera del rango finito float. Null solo se
expresa como None (`null` en JSON); cero, negativos y −0.0 son valores medidos.
No hay coerción, selección de series o mezcla de identidades.

Los x deben ser **estrictamente crecientes** en el orden suministrado. Se rechaza
cualquier duplicado, incluso 0 y 0.0 o un y null, y cualquier inversión. No ordena
ni deduplica. Una sola observación define un dominio de un punto; no permite
interpolar segmentos o área de ancho positivo. La entrada vacía es inválida.
Todos los puntos se validan, incluso fuera del intervalo/consulta seleccionada.
No muta entradas, consume cada iterable una vez y devuelve salidas materializadas.

El cliente declara ejes numéricos y unidades compatibles antes de invocar la API.
No hace análisis dimensional ni convierte fechas a tiempo. x y queries/start/stop
comparten unidad; y y valores evaluados comparten otra. La integral tiene unidad
**unidad de x × unidad de y**. Por ejemplo, días y m³/día producen m³. No elimina
huecos ni sustituye la duración por índices ordinales. Si un hueco debe impedir
soporte, el cliente debe declararlo con un nodo null; dos nodos consecutivos
finitos declaran el segmento entre ellos, sea cual sea su distancia.

## Modelos y soporte

`method` es obligatorio en ambas funciones:

| method | Interior del segmento (x[i], x[i+1]) | Soporte necesario |
| --- | --- | --- |
| linear | (1−w)y[i] + w y[i+1], w=(q−x[i])/(x[i+1]−x[i]) | Ambos y no-null |
| previous | y[i], valor del nodo izquierdo | Solo y[i] no-null |
| next | y[i+1], valor del nodo derecho | Solo y[i+1] no-null |

En cualquier **nodo exacto**, los tres modelos devuelven su propio y, incluso
None, sin tomar un valor vecino. No usa tolerancia, redondeo de eje o búsqueda
aproximada: 1.0 coincide con 1, pero un float vecino distinto no coincide. Enteros
se conservan exactamente, incluidos x consecutivos por encima de 2**53.
Los queries float se interpretan con su valor binario suministrado, no con su
representación decimal ideal.

`previous` conserva el valor hacia la derecha: es continuo por la derecha en
nodos interiores con valores finitos. `next` conserva hacia la izquierda y es
continuo por la izquierda. En ambos casos se aplica la regla de nodo exacto en
los extremos del dominio. La diferencia en un nodo aislado no altera el área.
Un nodo null no se elimina para unir los nodos finitos a sus lados. Con linear
invalida los dos segmentos adyacentes; con previous solo el que sale a la derecha,
y con next solo el que llega desde la izquierda. Son soportes distintos por
contrato, no un relleno automático.

## Evaluación pública

```python
from petro_methods._kernels.series.interpolation import evaluate
points = [(0, -2), (2, 2), (5, 2)]
assert evaluate(points, queries=[0, 1, 2, 6], method="linear",
                outside="null", missing="raise") == (-2, 0, 2, None)
assert evaluate(points, queries=[1, 2], method="previous",
                outside="raise", missing="raise") == (-2, 2)
assert evaluate(points, queries=[1, 2], method="next",
                outside="raise", missing="raise") == (2, 2)
```

`evaluate(points, *, queries, method, outside, missing)` devuelve tupla de
float/None con una salida por query, en el orden solicitado y reteniendo
repeticiones. Queries pueden llegar desordenados y ser negativos si pertenecen
al dominio; deben cumplir el dominio numérico de x y no ser None.

- `outside="raise"`: consulta fuera de [x[0], x[-1]] falla.
- `outside="null"`: consulta fuera devuelve None, sin extrapolar ni saturar al
  extremo. Esta política se aplica independientemente de missing.
- `missing="raise"`: nodo exacto null o interior sin soporte falla.
- `missing="null"`: falta de soporte devuelve None, sin puente ni relleno.

Queries vacíos devuelven (), después de validar opciones y toda la serie.
Una consulta exacta válida no requiere que los vecinos tengan soporte. Con una
sola observación, solo su x pertenece al dominio.

## Integración pública y cobertura explícita

```python
from petro_methods._kernels.series.interpolation import integrate
r = integrate([(0, 0), (1, 2), (2, None), (3, 4), (4, 0)],
              start=0, stop=4, method="linear", missing="omit")
assert (r.area, r.complete) == (3, False)
assert r.supported_segments == (0, 3)
assert r.missing_segments == (1, 2)
```

`integrate(points, *, start, stop, method, missing)` integra el intervalo explícito
[start, stop]. Ambos límites deben ser numéricos válidos y **estar dentro del
dominio**; rechaza cualquier parte exterior, incluso con missing=omit. No recorta
al dominio ni extrapola. Exige start ≤ stop; rechaza dirección inversa en lugar
de invertir signo implícitamente. El área es algebraica/con signo de y, no el
área geométrica de |y|. Las contribuciones negativas pueden cancelar positivas.

Para cada segmento i, toma su intersección de ancho positivo [a,b] con el intervalo
solicitado. Linear evalúa sus extremos con el mismo interpolante y aplica el
**trapecio** (b−a)*(f(a)+f(b))/2. Es la integral exacta del modelo lineal por
tramos, no una cuadratura adaptativa de una función desconocida. Previous/next
aplican **rectángulos** de ancho b−a y altura izquierda/derecha del segmento
original, respectivamente. Los límites parciales no cambian la dirección del
escalón. No integra usando solo la lista de queries de evaluate.

Retorna `AreaResult(area, complete, supported_segments, missing_segments)`, dataclass
inmutable. `area` es float o None; `complete` indica que no faltan intersecciones
de ancho positivo. Las tuplas contienen índices i del nodo izquierdo original,
en orden creciente. La porción de ese segmento incluida en el cálculo es
[max(start,x[i]), min(stop,x[i+1])]. No fusiona ni renumera segmentos al omitirlos.

Políticas obligatorias de segmentos faltantes:

| missing | Falta al menos una porción de ancho positivo |
| --- | --- |
| raise | SeriesError missing_support, sin devolver área parcial |
| propagate | area=None y complete=False; conserva diagnóstico de todos los segmentos |
| omit | Suma solo porciones soportadas; complete=False y diagnóstico explícito |

Con omit, si **ninguna** porción positiva tiene soporte, area=None: nunca devuelve
un cero que simule medición. Si el soporte conocido tiene y=0, su área cero sí es
válida y su índice queda registrado. Si no faltan porciones, las tres políticas
dan la misma área completa. No redistribuye el ancho faltante ni normaliza una
suma parcial al ancho total. `area` con complete=False no representa la integral
total del intervalo: el cliente debe conservar su diagnóstico de cobertura.

Un intervalo start=stop dentro del dominio tiene medida cero: area=0,
complete=True y ambas tuplas vacías, incluso si ese punto es null. No afirma
soporte de ancho positivo. Un null aislado en la frontera de un rectángulo que
usa el otro nodo tiene medida cero y no invalida ese rectángulo; evaluate en esa
frontera exacta sigue devolviendo null. Segmentos que solo tocan un límite y
null fuera del intervalo solicitado no afectan el área.

## Precisión y errores

Se usa Fraction de biblioteca estándar para conservar enteros exactos y el valor
binario recibido de cada float. Diferencias de x, interpolantes y áreas parciales
se calculan racionalmente antes de redondear **la salida final** a float. Así se
admite x=±1e308 sin exigir que la distancia 2e308 sea un float, y áreas parciales
muy grandes pueden cancelarse antes de convertir. No introduce dependencias.
Se permite redondeo y subdesbordamiento normales de float; no se garantiza un
resultado no-cero cuando su magnitud es menor que la representable.

Una salida final fuera del rango float finito falla con `result_out_of_range`,
sin infinito ni saturación. Por ejemplo, integrar y=1e308 en [0,2] falla en los
tres modelos. La evaluación es convexa entre valores finitos, pero conserva la
comprobación de rango final. Bajo propagate sin área identificable no convierte
un subtotal a float ni exige que ese subtotal sea representable.

SeriesError con texto estable: `invalid_number`, `empty_points`,
`axis_not_strictly_increasing`, `invalid_method`, `invalid_outside_policy`,
`invalid_missing_policy`, `query_outside_domain`, `missing_support`,
`reversed_interval`, `interval_outside_domain`, `result_out_of_range`.
Valida opciones, puntos, queries/límites, dominio y soporte. Filas mal formadas,
no iterables o iterables rotos conservan su error Python original. No hay salida
parcial ante error. Los constructores de resultado son contenedores, sin validar
instancias manuales. Materializa puntos/queries de salida y usa aritmética
racional potencialmente costosa; no es una API streaming para volúmenes masivos.

## Casos y evidencia

[cases/series-interpolation.json](cases/series-interpolation.json) contiene casos
analíticos sintéticos constantes: y=2x−2 en [0,2], seguido de y=2 en [2,5], tiene
área lineal 0+6=6; previous da −4+6=2 y next da 4+6=10. En [0.5,3], lineal da
0.75+2=2.75. Los casos null registran explícitamente los índices de soporte.
Las expectativas no se generan llamando a la implementación.

`tests/test_series_interpolation.py` verifica la API pública y usa el oráculo
independiente F(x)=m*x²/2+b*x con Decimal para integrar rectas y la fórmula
m*x+b para consultas. Los escalones se cotejan con sumas de rectángulos conocidas.
Comprueba null frente a cero, recorte por límites internos, discontinuidades,
soporte totalmente ausente, intervalo nulo, singleton, orden/duplicados, queries
exactos, cancelación, enteros consecutivos grandes, x extremos y rechazo de área
no representable.

El PR registra SHA exacto y resultados separados de suite completa en fuente y
suite completa contra wheel instalada en venv nuevo sin paquetes del sistema,
con `python -I` y copias portables de tests/fixtures **fuera del checkout**. Verifica
importación desde site-packages sin código fuente en sys.path. No verifica software
proveedor, otros sistemas operativos o versiones de Python.
