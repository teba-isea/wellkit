# grid-ordinary-kriging

## Alcance y fuentes matemáticas

Contrato `grid-ordinary-kriging/v1`: núcleo local cartesiano de kriging ordinario isotrópico, con modelos de semivariograma lineal sin meseta y esférico. Solo devuelve estimaciones en centros destino. No ajusta parámetros, no devuelve varianza de kriging, no resuelve proyecciones ni ofrece anisotropía, deriva, kriging por bloques o tratamiento de errores de medición. Hasta 256 muestras fuente y 2..12 vecinos por sistema (orden máximo 13), sin dependencias nuevas.

Como fuentes matemáticas públicas se consultaron [Samson y Deutsch, The Sill of the Variogram (2021)](https://geostatisticslessons.com/lessons/sillofvariogram), para la distinción entre semivariograma, meseta y restricción de kriging ordinario, y [Kozubal et al., Non-Deterministic Assessment… (2020), tabla 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC7321468/), para las fórmulas matemáticas de nugget y modelo esférico. No se reutilizan implementaciones ni datos externos. La derivación del sistema, las convenciones y los casos siguientes se establecen explícitamente para este núcleo con nuevos datos sintéticos.

Base `11c8b6c18a7006b1d7311f4d8a2c042f1778d2bb`. Cubre solamente estas líneas exactas, conservadas sin editar:

```text
TODO.md:36: - [ ] Kriging ordinario con semivariograma lineal.
TODO.md:37: - [ ] Kriging ordinario con semivariograma esférico en los casos cotejados.
```

Módulos previos, exportaciones comunes, TODO y CI se conservan sin cambios. Las demás capacidades permanecen abiertas.

## Modelos, unidades y límites físicos

`model` es un diccionario con exactamente los campos indicados; todos los parámetros numéricos deben ser finitos, sin booleanos, e interpretables como binary64.

| Modelo | Campos |
| --- | --- |
| Lineal | `kind: "linear"`, `nugget >= 0`, `slope >= 0`; al menos uno estrictamente positivo. |
| Esférico | `kind: "spherical"`, `nugget >= 0`, `partial_sill >= 0`, `range > 0`; `nugget + partial_sill > 0` y finito. |

Distancia `h` en unidades de coordenadas; nugget y meseta parcial en unidades de valor al cuadrado; pendiente en unidades de valor al cuadrado por unidad de coordenada. No hay conversión implícita.

En ambos modelos **`gamma(0)=0`**, incluido el nugget: la diagonal de la matriz es cero. Para `h > 0`:

```text
lineal: gamma(h) = nugget + slope*h

esférico: t=h/range
  gamma(h) = nugget + partial_sill * (3*t/2 - t³/2),  0<h<range
  gamma(h) = nugget + partial_sill,                  h>=range
```

El nugget es un salto a la derecha del origen, no un término añadido a la diagonal. El núcleo interpola valores observados del campo que incluye ese salto; no es un estimador de un campo latente suavizado por errores de medición. Con nugget positivo, aproximarse a una muestra puede producir un límite distinto del valor exacto en ella. Muestras coincidentes se rechazan, incluso con igual valor.

El lineal crece sin límite si `slope > 0`, sin alcance ni meseta inventados. Es una elección de semivariograma intrínseco; no se afirma una varianza estacionaria finita. Se admite nugget puro con pendiente cero. El esférico separa explícitamente **alcance** `range`, **meseta parcial** `partial_sill` y **meseta total** `nugget+partial_sill`. En t=1 el polinomio vale 1 y su derivada es cero: empalma continuamente, también en derivada, con la meseta. En `SphericalVariogram`, el alcance se pasa como `correlation_range`. El alcance del modelo no es el radio de búsqueda. Se permite nugget puro con meseta parcial cero y alcance positivo.

Los parámetros no se infieren de datos ni acreditan validez física de un dominio. Se asume homogeneidad intrínseca local y media desconocida constante dentro de cada vecindad; se conserva la misma elección de modelo para todos los centros. Las etiquetas no verifican esas hipótesis.

## Derivación del sistema y referencias independientes

Para pesos `w`, estimación `sum(w_i*v_i)` y media desconocida constante, imponer `sum(w_i)=1` elimina el sesgo respecto de esa media. Con `Gamma_ij=gamma(||p_i-p_j||)` y `g_i=gamma(||p_i-q||)`, la varianza del error bajo esa restricción es proporcional a `2*wᵀg-wᵀGamma*w`. Sus ecuaciones estacionarias con un multiplicador dan:

```text
[ Gamma  1 ] [ w  ] = [ g ]
[  1ᵀ    0 ] [ mu ]   [ 1 ]
```

No se exige no colinealidad: dos puntos distintos o puntos colineales son admisibles si el sistema pasa los controles numéricos. Los pesos pueden ser negativos; no se recortan, no se convierten a IDW y no se limita la estimación al rango de las muestras.

Con dos puntos, `G=gamma(d12)>0`, `a=gamma(d1q)`, `b=gamma(d2q)`, la solución analítica es `w2=(G+a-b)/(2*G)`, `w1=1-w2`. Para puntos 0 y 2 con valores 0 y 10, consulta 1/2:

- Lineal nugget 0, pendiente 1: G=2, a=1/2, b=3/2; resultado 5/2.
- Lineal nugget 1, pendiente 1: G=3, a=3/2, b=5/2; resultado 10/3.
- Esférico nugget 0, meseta parcial 1, alcance 2: G=1, a=47/128, b=117/128; resultado 145/64 = 2.265625.
- Esférico nugget 1, meseta parcial 2, alcance 2: resultado 305/96.

Para triángulo `(-1,0),(1,0),(0,1)`, valores `(0,0,10)` y consulta `(0,0)`, el lineal de pendiente 1 sin nugget da por simetría `w1=w2` y `w3=(sqrt(2)-1)/(2*sqrt(2)-1)`. El resultado `10*w3` se calcula independientemente con Decimal a 80 dígitos. Las pruebas también recuperan los pesos con valores de base y verifican suma uno y un multiplicador común mediante las ecuaciones originales, sin reutilizar la matriz ni el solver de la implementación.

## API, datos y selección de vecinos

```python
from petro_methods.spatial import Kriging, SphericalVariogram, GridGeometry, Sample, SampleSet, interpolate

source = SampleSet(
    samples=(Sample(x=0, y=0, value=0), Sample(x=2, y=0, value=2), Sample(x=0, y=2, value=2)),
    crs="LOCAL", coordinate_unit="m", value_unit="u",
)
destination = GridGeometry(x=(0.5,), y=(0.5,), crs="LOCAL", coordinate_unit="m")
result = interpolate(source, destination, Kriging(
    variogram=SphericalVariogram(nugget=0, partial_sill=1, correlation_range=2),
    radius=None, min_neighbors=2, max_neighbors=12,
))
```

La API pública devuelve un `Grid` con el `value_unit` de `SampleSet`.
El núcleo valida el formato de los fixtures que se describe a continuación.

`source` tiene exactamente `samples`, `crs`, `coordinate_unit`, `value_unit`. Etiquetas no vacías sin espacios exteriores. `samples` es una lista de hasta 256 diccionarios con exactamente `x`, `y`, `value`, todos números Python `int`/`float` finitos, sin booleanos ni cadenas numéricas. No acepta valores fuente `null`: una muestra ausente debe omitirse explícitamente. El cero y `-99999` son datos válidos; la lista vacía es válida. Tras convertir todos los números a binary64 se rechazan coordenadas duplicadas, incluido `0` frente a `-0.0`, incluso fuera del radio o con valores iguales.

`destination` es una grilla completa conforme a [grid-subtract-aligned/v1](grid-subtract-aligned.md), validada por el módulo previo sin cambiar sus reglas. Sus valores se validan y reemplazan; puede contener solo `null`. Su geometría y metadatos se conservan exactamente después de la conversión binary64 ya definida por ese contrato. CRS y ambas etiquetas de unidades deben coincidir literalmente con la fuente; no se infieren equivalencias. Entradas sin mutación y listas de salida nuevas.

El llamador debe suministrar coordenadas **ya proyectadas en un mismo marco cartesiano**, X/Y en unidades homogéneas. La API no interpreta identificadores CRS, ni usa longitud/latitud como distancia métrica. El radio usa la unidad de coordenadas.

- `radius=None`: sin límite; en otro caso número finito >=0, con límite **inclusivo**.
- `min_neighbors`, `max_neighbors`: enteros estrictos con `2 <= min_neighbors <= max_neighbors <= 12`.
- En cada centro, calcular todas las distancias fuente con `hypot(px-x,py-y)` antes de filtros o muestra exacta; distancia no finita rechaza toda la operación.
- Filtrar por `distance <= radius`, ordenar por `(distancia,x,y)` creciente y sin tolerancia. Los empates prefieren menor X y luego menor Y, sin depender del orden fuente.
- Si hay una muestra exacta, devolver su valor observado, incluido cero, incluso sin alcanzar el mínimo. Ya se han validado toda la entrada, el modelo y las distancias. Esta rama no necesita evaluar semivariogramas ni resolver un sistema.
- Truncar al cupo máximo; menos del mínimo produce `null`. En otro caso resolver usando exclusivamente esos vecinos. La vecindad no se amplía para reparar un sistema degenerado.

Ausencia solo significa falta de soporte por radio/conteo; errores no se transforman en `null`. No se calcula envolvente convexa. Un radio ilimitado permite usar puntos lejanos y estimar fuera de ella, sin afirmar soporte físico. La selección local puede cambiar entre centros; no se promete continuidad entre vecindades diferentes.

## Normalización y fiabilidad numérica acotada

Calcular gamma en binary64, comprobando distancias de cada pareja seleccionada. El esférico compara con el alcance antes de dividir para evitar cocientes enormes en la meseta; el polinomio se evalúa como `t*(1.5-0.5*t*t)`. El lineal comprueba que producto y suma sean finitos. Se rechaza semivarianza no finita con `NON_FINITE_RESULT`; no se rescata una entrada cuyo cálculo gamma desborde. Subdesbordar gamma a cero puede degenerar el sistema y causar rechazo.

Sea `s=max(Gamma_ij,g_i)`. Si s=0, `SINGULAR_SYSTEM`. Dividir Gamma y g por s mantiene los pesos y reescala el multiplicador; así se evita que una amplitud común extrema domine el bloque de restricción. La diagonal sigue siendo cero. Resolver por eliminación Gauss-Jordan con pivote parcial y RHS/inversa simultáneos; sistemas de orden máximo 13.

Controles sobre la matriz normalizada A:

1. Pivote exactamente cero: `SINGULAR_SYSTEM`; pivote no nulo <= `1e-14*||A||inf`: `UNRELIABLE_SYSTEM`.
2. `||A||inf*||A^-1||inf <= 1e8`.
3. `||A*A^-1-I||inf <= 1e-9`.
4. `||A*c-b||inf <= 1e-12*(||A||inf*||c||inf+||b||inf)`.
5. `abs(fsum(w)-1) <= 1e-12` y `fsum(abs(w)) <= 1e6`, limitando amplificación.
6. Escalar valores por `max(abs(v_i))` o 1 si todos son cero; estimar con `fsum(w_i*(v_i/value_scale))` y reescalar. El resultado debe ser finito.

Norma infinito matricial: máximo de suma absoluta por fila; vectorial: máximo absoluto. Todo fallo no singular de los controles es `UNRELIABLE_SYSTEM`; toda aritmética interna no finita es `NON_FINITE_RESULT`. La operación completa se rechaza sin salida parcial. Los umbrales son una política conservadora, no una garantía universal de precisión hacia delante. Cancelaciones de valores o términos muy pequeños pueden perder precisión relativa o subdesbordarse. No se congela una API global ilimitada ni se afirma estabilidad fuera del alcance probado.

## Validación y errores

Orden: fuente completa (estructura/etiquetas, todas las muestras X/Y/valor, duplicados); destino completo según el validador previo; estructura y números del modelo en el orden nugget, pendiente o meseta parcial/alcance, luego restricciones físicas; radio y opciones; etiquetas CRS/unidad de coordenadas/unidad de valores; evaluación por filas. Nunca se oculta una entrada inválida con ausencia o coincidencia exacta.

| Código | Condición |
| --- | --- |
| `INVALID_SAMPLES` | Fuente inválida o más de 256 muestras. |
| `DUPLICATE_SAMPLE` | Coordenadas fuente coincidentes en binary64. |
| `INVALID_GRID` | Destino inválido según reglas heredadas. |
| `INVALID_MODEL` | Modelo, parámetros físicos, campos o tipos inválidos. |
| `INVALID_OPTIONS` | Radio o conteos inválidos. |
| `NON_FINITE_INPUT` | Número no finito o fuera de rango binary64. |
| `CRS_MISMATCH`, `COORDINATE_UNIT_MISMATCH`, `VALUE_UNIT_MISMATCH` | Primera etiqueta incompatible en ese orden. |
| `SINGULAR_SYSTEM` | Normalizador gamma cero o pivote cero. |
| `UNRELIABLE_SYSTEM` | Condición, pivote pequeño, residuo o pesos no fiables. |
| `NON_FINITE_RESULT` | Semivarianza, distancia, meseta total, cálculo interno o salida no finitos. |

Todos los rechazos usan la clase previa `GridError(ValueError)` y su atributo `code`. La entrada pública es `petro_methods.spatial.interpolate` con `Kriging`.

## Aceptación

[Fixture sintético](cases/grid-ordinary-kriging.json): 20 casos con `contract`, `operation`, `cases`, cada uno con `id`, `input: {source,destination,model,options}` y `expected: {grid: ...}` o `{error: ...}`. Cubre referencias analíticas de ambos modelos, triángulo, constantes, nugget puro, cutoff, exacta, vacío, radio, empate/cupo, duplicados, mal condicionamiento, semivarianza subdesbordada/desbordada y entrada no finita. El lector JSON estricto rechaza tokens no estándar; `1e309` es un número legal que llega como infinito al validador.

Pruebas públicas adicionales: pesos reconstruidos y residuos independientes; salto del nugget; continuidad esférica en/bajo/sobre el cutoff (un ULP); lineal sin meseta; escala espacial 1e-100/1e100, amplitud 1e-300/1e300, constantes cero y grandes con 12 vecinos, permutaciones de empates, pesos negativos sin recorte, desbordamiento de salida, metadatos, no mutación, exacta y validación/precedencia. Fixture: metadatos, ceros y `null` exactos; otros valores finitos con error relativo <=1e-10 sin piso absoluto. Referencias adicionales usan tolerancias explícitas para redondeo binary64.

Construir wheel sin dependencias nuevas, instalar en venv limpio y ejecutar la suite completa desde fuera del checkout con `python -I -m unittest discover -s tests`. Confirmar importación desde `site-packages`; SHA exacto, hash wheel y resultados se registran en el PR. No se verifican datos reales, proyecciones, hipótesis físicas del modelo ni ejecución hospedada.
