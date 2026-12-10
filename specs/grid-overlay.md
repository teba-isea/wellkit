# Superposición poligonal regularizada con fronteras racionales

## Estado y trazabilidad

Núcleo nuevo con biblioteca estándar, geometrías sintéticas y dominio acotado.
Base `ebb4a195961fe982dd4c99cdf2c2125e4f2d8738`. Las cuatro capacidades son
**verificadas y cerrables en el alcance documentado de aceptación**, sin modificar
TODO.md. La tabla no afirma overlay GIS universal:

| Línea TODO | Texto exacto | Estado de este contrato |
| --- | --- | --- |
| 40 | `- [ ] Intersección de polígonos.` | Cerrable: casos documentados de dos exteriores simples y huecos interiores disjuntos |
| 41 | `- [ ] Unión de polígonos.` | Cerrable: componentes, contactos y huecos en el alcance documentado |
| 42 | `- [ ] Diferencia de polígonos.` | Cerrable: resultado vacío, creación de hueco y división en dos regiones comprobados |
| 43 | `- [ ] Diferencia simétrica de polígonos.` | Cerrable: varias partes y huecos dentro del mismo dominio acotado |

La matriz de aceptación propia cruza las cuatro operaciones con solapamiento,
separación, borde compartido, huecos en ambos operandos, igualdad/vacío,
contención, división en dos regiones, bordes oblicuos y composición con celdas
ausentes. Las 36 combinaciones pasan con áreas, número de partes y huecos
analíticos. Por ello no queda un caso fallido de ese alcance documentado. Las
restricciones generales de salida y precisión siguen siendo explícitas; no se
presentan como validación de reparación GIS, topología arbitraria o colecciones.
Se mantiene TODO sin editar para que su aceptación se haga por separado. No hay
paridad afirmada con proveedor ni formatos/UI/proyecciones externas. No modifica
la implementación de máscara/área #36 ni otros módulos, infraestructura o catálogo.

## API, unidades y entrada

```python
from petro_methods._kernels.grid.overlay import overlay_polygons
from petro_methods._kernels.grid.polygon_mask import polygon_area

left = {'rings': [[[0,0],[2,0],[2,2],[0,2],[0,0]]],
        'crs': 'synthetic-cartesian', 'coordinate_unit': 'm'}
right = {'rings': [[[1,1],[3,1],[3,3],[1,3],[1,1]]],
         'crs': 'synthetic-cartesian', 'coordinate_unit': 'm'}
parts = overlay_polygons(left, right, operation='intersection')
assert len(parts) == 1
assert parts[0]['rings'] == [[[1,1],[2,1],[2,2],[1,2],[1,1]]]
assert polygon_area(parts[0]) == 1
```

`overlay_polygons(left, right, *, operation)` admite exactamente dos polígonos
individuales en el formato público de
[polygon_mask.polygon_area](grid-polygon-mask-area.md): dict con exactamente
rings, crs, coordinate_unit. El primer anillo es exterior y los siguientes huecos
estrictamente interiores, disjuntos entre sí, sin tocarse ni anidarse. Cierre
explícito, vértices int/float finitos, sin booleanos, con validez simple. Se llama
al validador **público** polygon_area para cada entrada, sin importar funciones
privadas ni duplicar su responsabilidad. Se heredan sus límites de 64 vértices
sin cierre por anillo, 8 huecos y 256 vértices totales por polígono, así como
área positiva representable en float. Orientaciones de entrada pueden invertirse.

Ambas etiquetas crs y coordinate_unit deben coincidir exactamente. No se reproyecta
ni se comprueba que la etiqueta realmente describa coordenadas planas. El cliente
resuelve un plano cartesiano y una unidad homogénea compartida antes de llamar.
Salida conserva etiquetas y unidades de coordenadas; área comprobada por
polygon_area se expresa en unidades cuadradas. No se calcula sobre geodesias,
longitud/latitud angular, arcos o superficies esféricas.

Operaciones: intersection (A ∩ B), union (A ∪ B), difference (A menos B, con
orden significativo) y symmetric_difference ((A menos B) ∪ (B menos A)). No hay
complemento no acotado, registro de CRS, entrada MultiPolygon ni colecciones
arbitrarias. La tupla de salida permite consumir n partes individualmente,
sin prometer un álgebra general de colecciones como entrada.

## Regularización, degeneraciones y componentes

La salida representa la clausura del interior de la operación sobre regiones
rellenas. Una intersección que solo contiene un punto o una arista devuelve
**tupla vacía**. No devuelve geometrías lineales/puntuales mezcladas ni inventa
un polígono de área epsilon. Una unión de cuadrados que comparten una arista
elimina esa frontera interna; si solo se tocan en un vértice, pueden devolverse
dos partes simples con ese vértice común. Diferencia y xor se regularizan del
mismo modo: no distinguen la pertenencia aislada de una frontera de área cero.

Concavidades y huecos se admiten: una diferencia contenida puede crear un hueco;
una intersección que corta un hueco puede abrirlo como muesca del exterior; una
unión puede devolver una isla adicional dentro de un hueco de otra parte.
Cada parte individual debe poder validarse en #36. Se rechaza explícitamente
un resultado con exterior no simple, anillo que se repite en un punto, hueco que
toca su exterior u otros huecos en una misma parte. No se repara ni se triangula
esa topología ni se separa por una tolerancia arbitraria. El contacto entre
partes distintas en un vértice sí está permitido; sus interiores son disjuntos.
No se usa el resultado como una máscara raster ni se rellenan sus huecos.

## Construcción exacta y recorrido

Los números de entrada se convierten primero a float conforme a #36; después
a Fraction exacta de esos float. No se promete preservar enteros/decimales que
ya hayan perdido precisión al convertir a binary64. Todo lo siguiente se hace
con racionales, sin epsilon:

1. Normalizar exterior a sentido antihorario y huecos a horario. La región
   rellena queda a la izquierda de cada arista orientada.
2. Comparar cada par de aristas de operandos distintos. Intersecciones propias
   se obtienen por productos cruzados y parámetros racionales; en solapamiento
   collinear se incorporan los extremos compartidos. Se parten las aristas en
   tramos atómicos en todos esos puntos. Tramos coincidentes se consideran una
   sola arista geométrica, independientemente de la orientación original.
3. Clasificar ambos lados de cada tramo para A y B. Si su punto medio está en
   frontera, la orientación normalizada determina el lado relleno; en otro
   caso, la prueba exacta de rayos contra exterior/huecos determina interior.
   No se desplaza un punto por una distancia pequeña susceptible a escala.
4. Aplicar la tabla booleana de la operación a ambos lados. Conservar un tramo
   solo si el resultado difiere, orientado con el interior a la izquierda.
   Así se cancelan fronteras internas y contactos sin interior.
5. Recorrer esas aristas orientadas. En un vértice de contacto se toma la salida
   inmediatamente anterior a la dirección de regreso en orden angular
   antihorario, comparado por semiplanos y productos cruzados exactos. Se exige
   una correspondencia biyectiva de siguientes aristas antes de recorrer ciclos.
   No se usa atan2, una unión por cercanía o un enlace para cerrar huecos.
6. Eliminar vértices collineales, validar simplicidad de ciclos, distinguir
   exteriores por área con signo positiva y asignar cada hueco al exterior
   contenedor más pequeño. Rechazar la topología fuera del dominio.

Este algoritmo de partición de fronteras es deliberadamente acotado y no es un
motor GIS universal. Las comparaciones por pares pueden ser cuadráticas, con
aritmética racional de coste variable. No usa una biblioteca externa ni incorpora
código o datos de otro producto. La noción general de operación regularizada y
la distinción de resultados de dimensión inferior se contrastan con el
[manual público de operaciones booleanas regularizadas de CGAL](https://doc.cgal.org/latest/Boolean_set_operations_2/index.html).
No se importa CGAL ni se copia su implementación; tampoco se afirma su alcance general.

## Salida, precisión y límites de recursos

Se devuelve `tuple[dict, ...]` de polígonos reales en formato #36. Vacío es ().
Cada exterior es antihorario y cada hueco horario, con el primer vértice repetido
al final. Los anillos empiezan en su punto racional lexicográficamente mínimo;
se ordenan exteriores y huecos por esa secuencia antes de redondear a float.
Orientación/cierre son parte del contrato. Se eliminan puntos collineales
redundantes, sin simplificar curvas por tolerancia. Cada salida se vuelve a
validar mediante polygon_area. La salida es nueva y editable por el cliente;
no comparte listas de entrada. No se mutan entradas.

Límites adicionales: 2048 tramos atómicos antes de clasificar, 512 vértices de
fronteras de salida en total y los límites individuales de #36 por cada parte
(64 por anillo, 8 huecos, 256 por parte, sin contar cierres). Si el resultado los
supera falla con OUTPUT_LIMIT, aunque ambas entradas sean válidas. Una geometría
más compleja no se devuelve truncada. Área individual de salida debe ser positiva
y representable en float; no hay un total de área que limite la tupla completa.

Los vértices de intersección racionales se redondean a float solo al final.
Se exige que no colapsen vértices distintos, que los signos de área se conserven,
que no cambie el tipo de contacto de cada par de segmentos (ninguno/punto/tramo)
y que la clasificación exterior/frontera/interior de todos los vértices respecto
a todos los otros anillos se conserve. Se aplica además el validador público a
cada parte. Si estas pruebas detectan cambio topológico se devuelve
TOPOLOGY_ROUNDING, sin ajustar epsilon ni encajar vértices a una rejilla.

Las coordenadas racionales no representables exactamente, como 2/3, sí pueden
redondearse cuando conservan las relaciones topológicas comprobadas. No se
promete igualdad de área racional antes/después ni un límite de error métrico
universal. Se conserva la geometría aproximada en float, no los racionales como
API de salida. Para topología general con anillos tangentes/no simples o
colecciones arbitrarias, queda pendiente diseñar una representación y evaluar
un backend geométrico especializado; esta implementación se detiene en el
rechazo explícito y no añade una dependencia para ese alcance.

## Errores

Errores de entrada de polygon_area se propagan como GridError público de #36.
`OverlayError(ValueError)` expone .code estable para el nuevo adaptador:

| Código | Condición |
| --- | --- |
| INVALID_OPERATION | Operación no es una de las cuatro cadenas exactas |
| CRS_MISMATCH | CRS no coincide exactamente |
| COORDINATE_UNIT_MISMATCH | Unidad de coordenadas distinta |
| OUTPUT_LIMIT | Excede límites de tramos/vértices/anillos/partes |
| UNSUPPORTED_TOPOLOGY | Ciclos o huecos no representables como partes simples válidas |
| TOPOLOGY_ROUNDING | Redondeo cambia relaciones topológicas o invalida la parte |
| OUTPUT_AREA_RANGE | Área positiva de salida se desborda o redondea a cero |

Se valida primero operación, luego A, B y etiquetas; después se construye,
comprueba límites/topología, redondea y valida salida. No devuelve resultados
parciales. No se reparan entradas inválidas ni se cambian etiquetas.

## Oráculos y aceptación

[cases/grid-overlay.json](cases/grid-overlay.json) fija nuevas entradas y anillos
esperados calculados manualmente. Cuadrados de área 4 con solape de área 1 dan
intersección 1, unión 7, diferencia 3 y xor 6 en dos partes. El recorte de L
combina dos brazos de 2×0.5 menos el solape 0.5², área 1.75. El donut de área 12
intersectado por una franja produce área 6 y una muesca explícita; la unión tiene
área 18 y un hueco más pequeño. El convexo triangular produce triángulo de lados
2 y área 2. Los resultados no se generan con el algoritmo probado.

`tests/test_grid_overlay.py` compara anillos, orientación, cierre y área mediante
la API pública. Comprueba identidades e inequaciones de área de conjuntos,
conmutatividad de intersección/unión/xor, contención, disjuntos, iguales,
creación de huecos, isla dentro de hueco, contacto de arista/vértice, rechazo de
hueco tangente, cambio de orientación/inicio de anillo, no mutación y propiedad
de listas de salida. Prueba intersecciones con 2/3 y área 8/3 (1e-15 absoluto),
colapso de precisión a coordenada 2**52, hueco de un ULP sin snapping, escalas
2**±500, límite de salida y desbordamiento de área. Los oráculos binarios exactos
comparan igualdad, sin usar librerías geométricas externas.

## Composición por partes con cobertura e integral públicas

El ensayo instalado reutiliza exclusivamente
`petro_methods._kernels.grid.coverage.coverage_integral` de
[grid-coverage-integral](grid-coverage-integral.md), sin modificar #44. Dado que
las partes de overlay tienen interiores disjuntos, sus áreas cubiertas e
integrales se suman sin duplicar área. Se conserva has_coverage por OR lógico;
si ninguna parte tiene cobertura, la integral agregada es None, no cero. Para
un resultado vacío se usa la misma identidad (0,None,False), sin inventar un
polígono vacío incompatible con #36.

El fixture contiene una grilla sintética nueva de 3×2 celdas unitarias, centros
(0.5,1.5,2.5)×(0.5,1.5), bordes explícitos enteros y valores por filas
`[0,None,2,4,6,None]`. A ocupa columnas izquierda/central y B central/derecha.
La superficie es constante por celda, unidad synthetic-u, coordenadas m.

| Operación | Área geométrica m² | Cobertura válida m² | Integral synthetic-u × m² |
| --- | --- | --- | --- |
| intersection | 2 | 1 | 6 |
| union | 6 | 4 | 12 |
| difference | 2 | 2 | 4 |
| symmetric_difference | 4 | 3 | 6 |

Estos números salen de selección manual de columnas y suma valor×área unitaria,
no del algoritmo. Además se cotejan las áreas válidas por cada celda con llamadas
públicas de una celda y por todas las partes. El cero de la celda inferior
izquierda aporta área, mientras ambas celdas null no aportan. Cambiar todos los
valores conocidos por cero conserva cobertura y da integral medida 0; cambiar
toda la grilla a null da cobertura 0, integral None y has_coverage=False.
Se comprueban etiquetas y unidades estructuradas, así como no mutación de grilla.

Las pruebas adicionales cotejan anillos manuales de la división en dos regiones
y de los huecos de ambos operandos, y ensayan las cuatro operaciones en cada
combinación de la matriz. Los datos son propios; el paquete y el PR solo refieren
los contratos nuevos. No se afirma validación de formatos, UI o reparación de
topología fuera de esos contratos.

El PR registra SHA probado, SHA256 de wheel y suite completa por API instalada
en venv limpio con Python -I fuera del checkout. No se verifican otras versiones
de Python/plataformas, paridad externa ni topología fuera del dominio descrito.
