# grid-thin-plate

## Alcance

Núcleo local pequeño de interpolación exacta con función radial `phi(r) = r² log(r)`, término afín y condiciones laterales, identificado por su matemática. Contrato `grid-thin-plate/v1`, sin dependencias nuevas. Acepta hasta 256 muestras fuente y resuelve sistemas de 3 a 12 vecinos por centro destino. No ofrece suavizado, ajuste global de tamaño arbitrario, resolución de proyecciones ni una garantía universal de precisión: rechaza geometrías y evaluaciones que no superen los controles numéricos explícitos de este contrato.

Base `06d9e8947ddde59f2926d9584ce3f65fa37f2c54`. Cubre solamente `TODO.md:35`, conservado sin editar:

```text
- [ ] Interpolación por spline de placa delgada, con política de selección de vecinos explícita.
```

Módulos anteriores, archivos comunes y las demás capacidades se conservan sin cambios. No se afirma paridad con herramientas externas.

## Derivación matemática independiente

Sean puntos distintos `p_i=(x_i,y_i)`, valores `v_i`, y `phi(0)=0`, la extensión continua de `r² log(r)`. Se busca:

```text
f(q) = sum(w_i * phi(||q-p_i||)) + a0 + ax*qx + ay*qy
sum(w_i) = sum(w_i*x_i) = sum(w_i*y_i) = 0
```

Imponer `f(p_j)=v_j` y las tres condiciones laterales produce directamente el sistema de bloques:

```text
[ K  P ] [ w ] = [ v ]
[ Pᵀ 0 ] [ a ]   [ 0 ]
K_ij = phi(||p_i-p_j||), P_i = [1, x_i, y_i]
```

Esta derivación define el algoritmo, sin copiar implementaciones ni datos externos. Si los valores son afines, `w=0` y el término afín satisface todo el sistema; para un sistema aceptado con solución única se reproduce ese plano. Al menos tres puntos no colineales son necesarios para que P tenga rango 3. La inversión y sus controles rechazan sistemas singulares o prácticamente degenerados; no se amplía automáticamente el cupo de vecinos para reparar una geometría mala.

Trasladar las coordenadas preserva distancias y el espacio afín. Una escala uniforme positiva `s` cumple `phi(s*r)=s²*phi(r)+s²*log(s)*r²`. Por las condiciones laterales, `sum(w_i*||q-p_i||²)=sum(w_i*||p_i||²)` es constante respecto de q; el término adicional puede absorberse en el término constante. Por eso se puede normalizar con una única escala espacial uniforme, sin cambiar el interpolante exacto. No se usan escalas X/Y independientes.

### Referencia no afín cerrada

Para puntos `(0,0),(1,0),(0,1),(1,1)` y valores `(0,0,0,1)`, las condiciones laterales fuerzan `w=c*(1,-1,-1,1)`. Las entradas K entre vértices opuestos son `log(2)` y las distancias unitarias tienen kernel cero. Las cuatro ecuaciones dan `c=1/(4 log(2))` y `a=(-1/4,1/2,1/2)`. En `(1/4,1/4)` el término afín vale cero y:

```text
f = ((1/8)*log(1/8) - (5/4)*log(5/8) + (9/8)*log(9/8)) / (8*log(2))
  = 0.0829694385016748  (redondeado a binary64)
```

En el centro el valor es 1/4. La referencia se calcula con `Decimal` a 80 dígitos usando esta fórmula, sin ensamblar ni resolver la matriz bajo prueba.

## API y entradas

```python
from petro_methods.spatial import ThinPlate, GridGeometry, Sample, SampleSet, interpolate

source = SampleSet(
    samples=(Sample(x=0, y=0, value=0), Sample(x=2, y=0, value=2), Sample(x=0, y=2, value=2)),
    crs="LOCAL", coordinate_unit="m", value_unit="u",
)
destination = GridGeometry(x=(0.5,), y=(0.5,), crs="LOCAL", coordinate_unit="m")
result = interpolate(source, destination, ThinPlate(radius=None, max_neighbors=12))
```

La API pública devuelve un `Grid` con el `value_unit` de `SampleSet`.
El núcleo valida el formato de los fixtures que se describe a continuación.

`source` tiene exactamente `samples`, `crs`, `coordinate_unit`, `value_unit`. Las etiquetas son cadenas no vacías sin espacios exteriores. `samples` es una lista de hasta 256 diccionarios con exactamente `x`, `y`, `value`. Cada cantidad debe ser un número Python `int` o `float` finito interpretado como binary64; no acepta booleanos, cadenas numéricas ni `None`. Una muestra ausente debe omitirse explícitamente antes de llamar; el cero y `-99999` son valores válidos. Una lista vacía es válida. Los tipos y la finitud de todas las muestras se revisan antes de detectar duplicados.

Dos muestras cuyas coordenadas binary64 coincidan se rechazan con `DUPLICATE_SAMPLE`, incluso con el mismo valor, fuera del radio o junto a un centro exacto. `0` y `-0.0` coinciden. No se promedian ni descartan duplicados implícitamente.

`destination` es una grilla completa conforme a [grid-subtract-aligned/v1](grid-subtract-aligned.md), validada por el módulo existente sin modificarlo. Sus valores se validan y después se reemplazan; se permite una lista de `null`. Sus centros deben seguir las reglas heredadas de crecimiento y regularidad interna. CRS y ambas etiquetas de unidades deben coincidir literalmente con la fuente; no se infieren equivalencias. La salida conserva exactamente geometría y metadatos destino después de la conversión binary64 prevista en el contrato heredado. Las listas de salida son nuevas y las entradas no se modifican.

Las coordenadas deben estar **ya proyectadas en el mismo marco cartesiano**, con X e Y en unidades homogéneas; es una precondición del llamador. La API no interpreta identificadores CRS ni convierte longitud/latitud en distancia métrica. El radio está en la unidad de coordenadas.

## Vecinos, ausencia y muestra exacta

- `radius`: `None` para ilimitado o número finito >= 0. El límite es **inclusivo**, `distance <= radius`; cero admite solo coincidencias exactas.
- `max_neighbors`: entero estricto entre 3 y 12, por defecto 12. No acepta booleanos.
- Calcular todas las distancias con `hypot(sample.x-x, sample.y-y)` para cada centro, antes de filtrar o devolver una muestra exacta. Si una distancia desborda se rechaza toda la operación, aunque quede fuera del radio.
- Filtrar por radio y ordenar por `(distancia, x, y)` creciente. En empates se elige menor X y luego menor Y, independientemente del orden de entrada. No se aplica tolerancia al radio ni a coordenadas exactas.
- Si hay una muestra exacta (distancia cero), devolver su valor sin resolver un sistema, aunque no haya tres muestras o las demás sean colineales. La validación completa anterior sigue siendo obligatoria.
- Si no hay coincidencia, truncar a `max_neighbors`. Menos de tres vecinos produce `null`; tres o más exigen un sistema fiable y no colineal. La colinealidad o el mal condicionamiento son errores, nunca `null`.

El soporte se define por radio y conteo; no se calcula una envolvente convexa. Un radio ilimitado permite evaluar fuera de ella, sujeto a los controles numéricos; no se promete soporte físico ni se limita el resultado al rango de valores fuente. La selección local puede cambiar entre centros y no garantiza continuidad entre vecindades diferentes. No se inventa un valor cuando faltan vecinos y no se sustituye un fallo numérico por ausencia.

## Normalización, resolución y controles

Para los vecinos seleccionados, tomar `ox=min(x_i)`, `oy=min(y_i)` y `s=max(max(x_i)-ox,max(y_i)-oy)`. Extensiones y s deben ser finitos y s debe ser positivo. Normalizar puntos y consulta como `((x-ox)/s,(y-oy)/s)`. Normalizar valores con `t=max(abs(v_i))`, o 1 si todos son cero. El sistema tiene orden máximo 15; el segundo miembro contiene `v_i/t` y tres ceros.

Resolver con eliminación Gauss-Jordan y pivote parcial por máximo valor absoluto de la columna activa; ante igualdad, primera fila restante. Se resuelven simultáneamente segundo miembro y matriz identidad para obtener la solución y una inversa explícita. Es una elección acotada para matrices pequeñas, no una recomendación de inversa explícita para sistemas grandes.

Controles contractuales, todos sobre el sistema normalizado A:

1. Un pivote exactamente cero produce `SINGULAR_SYSTEM`.
2. Pivote no nulo de magnitud <= `1e-14 * ||A||∞` produce `UNRELIABLE_SYSTEM`.
3. Rechazar si `||A||∞ * ||A⁻¹||∞ > 1e8`.
4. Rechazar si `||A*A⁻¹-I||∞ > 1e-9`.
5. Rechazar si `||A*c-b||∞ > 1e-12*(||A||∞*||c||∞ + ||b||∞)`.
6. Evaluar con `math.fsum` los términos radiales y afines. Si la suma de magnitudes de términos supera `1e8 * max(1,abs(valor_normalizado))`, rechazar por cancelación dominante.
7. Reescalar el valor por t. Cualquier aritmética no finita en geometría, kernel, resolución o resultado produce `NON_FINITE_RESULT`.

Para matrices, la norma infinito es el máximo de la suma absoluta por fila; para vectores, el máximo absoluto. Los umbrales son una política numérica conservadora explícita, no una demostración de precisión hacia delante de todos los datos posibles. La precisión depende también de la geometría, los valores y la consulta. Redondeos o subdesbordamientos binary64 pueden perder términos pequeños; no se garantiza error relativo cerca de cancelaciones o cero. Se rechaza una parte de los sistemas matemáticamente invertibles por estar fuera del alcance numérico. Incluso datos constantes cero deben pasar los controles geométricos y de resolución cuando la consulta no sea exacta.

## Orden y códigos de rechazo

Validar fuente completa (estructura/etiquetas, muestras en orden X/Y/valor, duplicados), destino completo con el validador previo, tipo y finitud del radio, rangos del radio y cupo, y luego compatibilidad CRS/unidad de coordenadas/unidad de valores. Evaluar centros por filas. Cualquier rechazo invalida la operación completa, sin salida parcial.

| Código | Condición |
| --- | --- |
| `INVALID_SAMPLES` | Estructura, etiquetas, tipos o límite de 256 muestras inválidos. |
| `DUPLICATE_SAMPLE` | Coordenadas fuente coincidentes después de conversión binary64. |
| `INVALID_GRID` | Destino inválido según el contrato heredado. |
| `INVALID_OPTIONS` | Radio o cupo fuera del tipo/rango admitido. |
| `NON_FINITE_INPUT` | Entrada numérica no finita o fuera de rango binary64. |
| `CRS_MISMATCH`, `COORDINATE_UNIT_MISMATCH`, `VALUE_UNIT_MISMATCH` | Primera etiqueta incompatible en ese orden. |
| `SINGULAR_SYSTEM` | Pivote cero o extensión espacial nula. |
| `UNRELIABLE_SYSTEM` | Fallo de pivote, condición, residuos o cancelación. |
| `NON_FINITE_RESULT` | Desbordamiento o aritmética interna no finita. |

Los errores usan la clase previa `GridError(ValueError)` con atributo estable `code`. La entrada pública es `petro_methods.spatial.interpolate` con `ThinPlate`.

## Casos y aceptación

[Fixture sintético](cases/grid-thin-plate.json): `contract`, `operation`, lista `cases` con `id`, `input: {source,destination,options}` y `expected: {grid: ...}` o `{error: ...}`. Sus 16 casos cubren plano, tres puntos, referencia no afín, cero, muestra exacta aislada, ausencia, radio inclusivo, desempates con cupo, colinealidad, casi colinealidad, duplicados, no finitos y desbordamiento. El lector estricto rechaza tokens JSON no estándar; un número legal `1e309` comprueba el rechazo de entrada no finita.

Las pruebas ejecutan la entrada pública del paquete instalado. Comparan todos los metadatos, propiedad de listas y ausencia de mutación; fixture `null` y ceros se comparan exactamente y valores no cero con error relativo <= `1e-10`, sin piso absoluto. Pruebas adicionales verifican referencia Decimal, traslados y escalas uniformes 1e-100/1e100, plano sobredeterminado y con 12 vecinos, valores 1e-300/1e300, todas las permutaciones de empates, radio por un ULP, duplicados con signo de cero, tipos, límite fuente, precedencia, rechazo de condición casi colineal y evaluación con cancelación dominante. No se prueban geometrías reales ni proyecciones suministradas.

Construir wheel, instalar sin dependencias en un entorno virtual nuevo y ejecutar la suite completa con `python -I -m unittest discover -s tests -v` desde un directorio fuera del checkout que contenga copias de pruebas y fixtures. Confirmar importación desde `site-packages`; SHA exacto, hash wheel y resultado se registran en el PR. No se afirma una API global sin límites ni robustez fuera de los controles documentados.
