# grid-polygon-mask-area

## Alcance y casillas

Contrato `grid-polygon-mask-area/v1`: área geométrica de un polígono plano simple con huecos y máscara por **centros** de una grilla. Coordenadas cartesianas ya proyectadas, sin dependencias nuevas ni biblioteca nativa. Predicados geométricos y área exactos sobre las coordenadas de entrada una vez interpretadas como binary64. Datos y casos enteramente sintéticos; derivación matemática propia, sin reutilizar implementaciones o datos ajenos.

Base `48d9e2b162d4d185ead5517c4b06cb0538543cbd`. Cubre exclusivamente estas líneas exactas, conservadas sin editar:

```text
TODO.md:38: - [ ] Máscara poligonal con huecos aplicada a una grilla.
TODO.md:44: - [ ] Área geométrica de un polígono.
```

No calcula fracciones de cobertura de celdas, área de cobertura válida de una superficie ni integral raster. No resuelve overlays, uniones, reparaciones, multipolígonos o islas dentro de huecos. Módulos previos y archivos comunes permanecen sin cambios.

## API, unidades y grilla

```python
from petro_methods._kernels.grid.polygon_mask import GridError, mask_polygon, polygon_area

area = polygon_area(polygon)      # float, unidad de coordenadas al cuadrado
masked = mask_polygon(grid, polygon)
```

`polygon` es un diccionario con exactamente:

| Campo | Regla |
| --- | --- |
| `crs` | Cadena explícita no vacía, sin espacios exteriores. |
| `coordinate_unit` | Cadena explícita no vacía, sin espacios exteriores. |
| `rings` | Lista de 1 a 9 anillos: primero exterior, luego hasta 8 huecos. |

Cada anillo es una lista de 4 a 65 pares `[x,y]`, **cerrada explícitamente** por repetición de su primer punto al final. Son 3..64 vértices únicos sin contar el cierre; límite conjunto de 256 vértices. Pares y anillos deben ser listas, no tuplas. Coordenadas Python `int` o `float` finitas interpretadas como binary64; booleanos, cadenas numéricas y `None` se rechazan. Los puntos coincidentes se comparan después de la conversión binary64, con `0` y `-0.0` equivalentes.

El primer anillo siempre define el exterior, independientemente de su orientación. Los siguientes son huecos, también con orientación libre; pueden ordenarse entre sí de cualquier manera. Cambiar el punto inicial de un anillo no cambia el resultado. No se deduce el papel de un anillo a partir de su área firmada.

El llamador debe suministrar coordenadas **ya proyectadas en un marco cartesiano plano**, con X e Y en unidades homogéneas. No se interpretan identificadores CRS ni se transforman coordenadas; no se usan grados como longitud métrica. El área se devuelve en **la unidad declarada al cuadrado**: con coordenadas en metros, el resultado representa metros cuadrados. La API devuelve un escalar, no convierte unidades y no afirma área geodésica.

`grid` sigue exactamente el formato y las validaciones de [grid-subtract-aligned/v1](grid-subtract-aligned.md), reutilizadas sin cambiar el módulo previo. Sus etiquetas `crs` y `coordinate_unit` deben coincidir literalmente con las del polígono. No se infieren equivalencias semánticas ni precisiones físicas. `value_unit` pertenece a la grilla y se conserva. Geometría, forma y metadatos se conservan exactamente después de la conversión binary64 heredada, con listas nuevas. No hay mutación de entradas.

## Dominio válido y topología

Los anillos deben ser simples y tener área positiva en valor absoluto. Se rechazan vértices repetidos salvo el cierre, aristas de longitud cero, retrocesos de aristas adyacentes, cruces o contactos entre aristas no adyacentes, autointersecciones y degeneración colineal. Se permiten vértices colineales consecutivos que avanzan sobre la misma arista sin retroceder.

Cada hueco debe estar **estrictamente dentro** del exterior; ninguna arista ni vértice puede tocarlo o cruzarlo. Los huecos deben tener interiores y bordes disjuntos: no se permiten solapamientos, contactos, bordes compartidos, duplicación ni anidamiento. No se suman huecos solapados silenciosamente ni se intenta convertirlos a una unión. Se valida toda la topología antes de calcular área o aplicar máscara.

Validación exacta: comprobar todas las parejas de aristas no adyacentes de cada anillo; luego todas las parejas de aristas entre anillos. Detectados los cruces/contactos, comprobar un representante de cada hueco dentro del exterior y fuera de todos los otros huecos, en ambas direcciones para impedir anidamiento. En anillos simples sin cruces entre sí esto determina la relación de sus interiores. Los límites de vértices acotan el coste cuadrático; no se promete rendimiento de una biblioteca de geometría general ni de un raster grande.

## Política de centros y bordes

La máscara usa la coordenada exacta del centro de cada celda, sin ampliar a bordes de celda ni aplicar tolerancias:

- Interior del exterior y **borde exterior**, incluidos sus vértices: conservar valor.
- Interior o **borde de cualquier hueco**, incluidos sus vértices: excluir.
- Fuera del exterior: excluir.

Un centro excluido recibe `None`; un centro conservado mantiene su valor original interpretado como binary64. Cero, `-99999` y `None` ya existentes no se reinterpretan. Todos los valores de entrada se validan, incluso los que posteriormente se excluirán. La salida sigue el orden por filas `row*nx+column` del contrato previo. El rechazo no devuelve una salida parcial.

La inclusión/exclusión de un borde es una decisión reproducible de este contrato; no afecta al área continua de un polígono, pues sus segmentos tienen área plana cero. La máscara no permite deducir un área contando celdas: no es cobertura fraccional.

## Aritmética y derivación independiente

Cada coordenada se convierte primero a float finito y después a `fractions.Fraction.from_float`, usando solo la biblioteca estándar. Se conserva exactamente el racional de ese binary64; no se recuperan decimales ni información ya perdida al redondear la entrada. No se usa tolerancia para trasladar vértices o centros.

Para tres puntos, el determinante:

```text
orient(a,b,c) = (bx-ax)*(cy-ay) - (by-ay)*(cx-ax)
```

determina lado, colinealidad y contactos con segmentos mediante comparaciones exactas. Los cruces de segmentos se determinan por signos opuestos en ambas parejas de orientaciones, además de contactos colineales sobre sus cajas de extremos. La localización de un centro comprueba primero el borde y después cuenta cruces de una semirrecta horizontal con intervalos Y semiabiertos, evitando contar dos veces un vértice. No necesita dividir por pendientes.

El área firmada se deriva sumando las áreas orientadas de triángulos con un mismo origen o, equivalentemente, aplicando la fórmula de cordones. Para un anillo:

```text
ring_area = abs(sum(orient(origin, a_i, a_(i+1)))) / 2
polygon_area_exact = outer_area - sum(hole_areas)
```

Las orientaciones de los triángulos se suman **antes** del valor absoluto, por lo que los polígonos cóncavos quedan cubiertos sin sumar áreas exteriores artificiales. Las restas y productos son racionales exactos; tampoco se redondean por separado las áreas de exterior y huecos. Esto evita cancelación por traslados grandes, diferencias de coordenadas que excederían el rango float y productos extremos cuyo área final sí es representable.

Solo al devolver el área se redondea el racional final a binary64. Si desborda, `NON_FINITE_RESULT`; si un área positiva redondea a cero, `UNREPRESENTABLE_AREA`. Un área subnormal positiva representable es válida. La máscara puede operar sobre un polígono cuyo área no cabe en un float, ya que solo necesita predicados exactos y no solicita la conversión del área. Las coordenadas no finitas siguen siendo inválidas en ambas operaciones.

## Orden de validación y errores

`polygon_area`: validar campos/etiquetas; número de anillos; por anillo, longitud, forma de pares y todos sus números X/Y; límite total; cierre y simplicidad de cada anillo; intersecciones entre anillos; interioridad y separación de huecos; área y conversión final. Todos los números de todos los anillos se convierten antes de evaluar su topología.

`mask_polygon`: validar por completo la grilla con el validador previo, después el polígono completo; comparar `crs`, después `coordinate_unit`; evaluar centros. Un dato inválido no se oculta detrás de `null` o de una exclusión espacial.

| Código | Condición |
| --- | --- |
| `INVALID_POLYGON` | Estructura, etiquetas, límites o topología fuera del dominio admitido. |
| `INVALID_GRID` | Reglas heredadas de grilla incumplidas. |
| `NON_FINITE_INPUT` | Coordenada o valor de entrada no finitos/fuera del rango binary64. |
| `CRS_MISMATCH` | Etiquetas CRS distintas entre grilla y polígono. |
| `COORDINATE_UNIT_MISMATCH` | Etiquetas de unidad de coordenadas distintas. |
| `NON_FINITE_RESULT` | Área no representable como float finito, o aritmética geométrica heredada de grilla no finita. |
| `UNREPRESENTABLE_AREA` | Área exacta positiva que redondearía a cero. |

Se usa la clase existente `GridError(ValueError)` con atributo estable `code`. No hay reparación silenciosa ni normalización de etiquetas. Las entradas públicas son `petro_methods.spatial.mask_centers` y `petro_methods.spatial.polygon_area`. El ejemplo de arriba usa los diccionarios que recibe el núcleo.

## Casos y aceptación

[Fixture sintético](cases/grid-polygon-mask-area.json): `contract`, `cases`, cada uno con `id`, `operation: "area"|"mask"`, `input` y `expected: {area: ...}`, `{grid: ...}` o `{error: ...}`. Sus 17 casos incluyen rectángulo (16), triángulo (6), cóncavo (5), hueco (12), dos huecos (95), orientación invertida, centros en exterior/hueco/bordes/vértices, conservación de cero/null, autointersecciones con y sin área firmada nula, huecos superpuestos/anidados/en contacto/fuera y extremos del área.

Pruebas adicionales por las APIs públicas: orientación independiente de exterior/huecos, rotación del inicio y permutación de huecos, borde por un ULP, vértice cóncavo, traslados hasta 2^500, coordenadas con diferencias que excederían float pero área finita, área subnormal 5e-324, resta de hueco casi igual al exterior, máscara sobre área no representable, no mutación, metadatos, retrocesos y autotoques, campos/tipos/límites/no finitos y precedencia. Todas las expectativas del fixture se comparan exactamente; las referencias son constantes analíticas independientes, no resultados recalculados por la implementación.

Verificar wheel instalada en venv limpio, importación con `Python -I` desde fuera del checkout y suite completa con tests/fixtures copiados. Registrar SHA exacto, hash wheel y resultados en el PR. Fuera de lo verificado: geometrías reales, precisión del levantamiento o CRS suministrado, área geodésica, overlay y cobertura raster fraccional. No se declara paridad con otras herramientas.
