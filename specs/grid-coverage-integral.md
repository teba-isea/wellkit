# grid-coverage-integral

## Alcance y casillas

Contrato `grid-coverage-integral/v1`: cobertura válida e integral plana de una superficie constante por celda, restringida a un polígono con huecos, usando **área parcial exacta de intersección**. No usa máscara por centros. Núcleo acotado a 1024 celdas y al dominio de polígonos simples con huecos disjuntos de [grid-polygon-mask-area](grid-polygon-mask-area.md), reutilizado sin modificarlo. Coordenadas cartesianas ya proyectadas; sin dependencias nuevas, bibliotecas nativas, GIS geodésico ni overlay general.

Base `9376dd8aa78f1bb20f1ec489ad07944e0fd31fd0`, descendiente de `76467e902ee5c4495c23ee160d7c6a15d96a6bf3`. Cubre exclusivamente estas líneas exactas de TODO, conservadas sin editar:

```text
TODO.md:45: - [ ] Área de cobertura válida de una superficie dentro de un polígono.
TODO.md:46: - [ ] Integral de una superficie en un polígono con celdas parciales y huecos.
```

El alcance es superficie escalonada con bordes explícitos y topología poligonal válida acotada. No incluye interpolación de la superficie dentro de una celda, integración bilineal, reparación/unión de polígonos, multipolígonos de entrada ni una API de overlay. Módulos previos, archivos comunes, exportaciones, TODO e infraestructura se conservan sin cambios.

## API y entradas

```python
from petro_methods.spatial import Grid, Polygon, coverage_integral

grid = Grid(x=(0.5, 1.5), y=(0.5,), values=(0, None),
            crs="LOCAL", coordinate_unit="m", value_unit="u")
polygon = Polygon(exterior=((0, 0), (2, 0), (2, 1), (0, 1), (0, 0)),
                  crs="LOCAL", coordinate_unit="m")
result = coverage_integral(grid, polygon, x_edges=(0, 1, 2), y_edges=(0, 1))
assert result.covered_area == 1 and result.integral == 0
```

La entrada pública usa `Grid` y `Polygon`. En el formato de los fixtures,
`grid` usa exactamente las validaciones heredadas de [grid-subtract-aligned](grid-subtract-aligned.md): forma `[ny,nx]`, centros X/Y crecientes regulares, etiquetas CRS/unidades y valores por filas `row*nx+column`. Se valida toda la grilla, incluidos valores fuera del polígono. Solo `None` representa ausencia; cero, valores negativos y `-99999` son datos válidos. Límite adicional de 1024 celdas.

`polygon` usa exactamente el dominio de #36: primer anillo exterior, siguientes huecos, cierre explícito, orientación libre; 3..64 vértices por anillo, hasta 8 huecos y 256 vértices totales. Todos los anillos deben ser simples; los huecos deben ser estrictamente interiores, disjuntos, sin contactos ni anidamientos. Polígonos cóncavos son válidos. No se acepta solapamiento silencioso de huecos. Se reutiliza el validador y los predicados exactos de ese módulo, sin cambiarlos.

CRS y unidad de coordenadas de grilla y polígono deben coincidir literalmente. El llamador debe suministrar coordenadas **ya proyectadas en un mismo marco cartesiano**, X e Y en unidades homogéneas. No se resuelven proyecciones, no se interpretan grados como longitud métrica ni se infieren equivalencias entre etiquetas. Las cantidades se interpretan como binary64 antes de operar exactamente sobre esos racionales; no se recupera precisión ya perdida en la entrada.

La salida pública es un `CoverageIntegral` inmutable con `covered_area`,
`integral`, `has_coverage`, `crs`, `coordinate_unit` y `value_unit`.

## Bordes y regularidad de celdas

`x_edges` e `y_edges` son argumentos obligatorios, también para ejes singleton; no se deduce tamaño de celda a partir de un centro aislado. Son secuencias de `nx+1` y `ny+1` números finitos estrictamente crecientes, sin booleanos, cadenas o null. Una celda ocupa el rectángulo exacto `[x_edges[i],x_edges[i+1]] × [y_edges[j],y_edges[j+1]]`.

Cada centro debe estar estrictamente dentro de sus dos bordes y ser **exactamente el binary64 redondeado del punto medio racional de esos bordes**. No se aplica tolerancia para mover centros ni bordes; un dato incompatible se rechaza. Los bordes explícitos son la geometría autoritativa para recorte e integración, nunca un paso reconstruido desde centros.

Para admitir el redondeo normal de ejes regulares, se comprueba la regularidad de cada lista de bordes con una envolvente acotada. Sean `n` celdas, `s=(last-first)/n`, `e_i=first+i*s`, usando racionales exactos de los binary64 de entrada:

```text
t_i = min(s/4, max(s/10^12,
                  2*max(ulp(first), ulp(last), ulp(round_binary64(e_i)))))
abs(edge_i - e_i) <= t_i
```

La envolvente solo admite desviaciones de redondeo en una grilla regular; no ajusta los bordes. Se usa aritmética racional para evitar desbordamiento de una extensión espacial cuya área final pudiera ser finita. El validador previo de centros conserva su propia política y límites intactos. Las pequeñas diferencias de ancho admitidas por redondeo se integran según los bordes efectivamente suministrados.

Las fronteras de celdas y polígonos tienen área plana cero. Para recortar se incluyen límites en las comparaciones, pero no se duplica área por bordes compartidos. No se toma una decisión por la posición del centro: un centro fuera del polígono puede tener cobertura positiva, y uno dentro puede tener cobertura parcial.

## Definición de cobertura e integral

Sea `P` el interior del exterior menos los huecos; `C_i` la celda rectangular y `a_i=area(C_i intersect P)`. La superficie vale `v_i` en toda la celda. Entonces:

```text
covered_area = sum(a_i para celdas con v_i distinto de None)
integral     = sum(a_i*v_i para esas mismas celdas)
has_coverage = covered_area_exact > 0
```

Una celda con cero observado aporta toda su intersección a cobertura y cero a integral. Una celda ausente no aporta cobertura ni integral, sin invalidar las demás observaciones. Un contacto solo por línea o vértice no aporta área. La cobertura se limita a la extensión de las celdas suministradas, no al polígono completo. No se extrapolan valores fuera de la grilla.

Sin cobertura válida positiva, devolver `covered_area=0.0`, `integral=None`, `has_coverage=False`. Con cobertura, devolver `integral=0.0` cuando todos los valores sean cero o la suma se cancele exactamente; `has_coverage=True`. No se representa ausencia mediante una integral cero indistinguible.

## Salida y unidades

El núcleo guarda el resultado en este formato de fixture:

```python
{
    "covered_area": 1.0,
    "integral": 0.0,             # None solamente si no hay cobertura
    "has_coverage": True,
    "crs": "SYNTHETIC:CARTESIAN",
    "area_unit": {"coordinate_unit": "m", "power": 2},
    "integral_unit": {"value_unit": "u", "coordinate_unit": "m",
                      "coordinate_power": 2},
}
```

Las unidades se expresan estructuralmente para conservar literalmente etiquetas arbitrarias sin introducir una sintaxis de conversión. Cobertura: unidad de coordenadas al cuadrado. Integral: unidad del valor multiplicada por unidad de coordenadas al cuadrado. No se infiere volumen físico sin conocer el significado de la unidad del valor. CRS y etiquetas proceden de la grilla validada; no se normalizan.

## Derivación matemática y algoritmo exacto acotado

Cada anillo simple puede descomponerse en triángulos con interiores disjuntos. Se orienta internamente en sentido positivo, se eliminan solo vértices colineales de área nula y se cortan orejas: un vértice convexo forma un triángulo con sus vecinos siempre que ningún otro vértice esté dentro ni en su borde. Quitar ese triángulo preserva el área del resto. Predicados racionales exactos evitan cambiar signos por cancelación. Se verifica que la suma exacta de áreas trianguladas coincide con la del anillo.

Se triangulan **por separado** exterior y huecos. Para cada celda se recorta cada triángulo mediante las cuatro semiplanos de su rectángulo. Un triángulo es convexo; cada recorte conserva convexidad. Para una arista que cruza un límite, se calcula la intersección mediante el parámetro racional exacto `t=(boundary-start_axis)/(end_axis-start_axis)`. No se construye una geometría de overlay general.

Por aditividad del área:

```text
area(C intersect P) = sum(area(C intersect exterior_triangle))
                     - sum(area(C intersect hole_triangle))
```

Esto sigue siendo válido si el polígono cóncavo intersecta una celda en **varias componentes desconectadas**. No se recorta el anillo cóncavo como si fuera un único polígono convexo ni se conectan artificialmente las componentes. Los triángulos pueden compartir diagonales, pero esas líneas tienen área cero. Se comprueba exactamente `0 <= a_i <= area(C_i)`.

Áreas, productos por valores y sumas se calculan con `Fraction`, a partir de coordenadas/valores binary64 finitos. Solo los dos resultados agregados se convierten a float. Esto evita desbordamientos intermedios (incluidos productos individualmente enormes que se cancelan), pérdidas al restar huecos y falsas áreas por grandes traslados. No se redondea cada celda antes de sumar.

Un agregado que excede el rango finito se rechaza con `NON_FINITE_RESULT`; un agregado exacto no cero que redondearía a cero se rechaza con `UNREPRESENTABLE_RESULT`. Un subnormal positivo representable es válido. Una integral exacta cero es válida, incluida cancelación de términos de distinto signo. La fiabilidad se refiere a la matemática sobre los binary64 suministrados, no a precisión física ni a decimales anteriores a su conversión.

## Orden de validación y rechazos

1. Grilla completa con validador previo; después límite de 1024 celdas.
2. Polígono completo, incluida topología heredada.
3. Comparar CRS y luego unidad de coordenadas.
4. Validar bordes X completos, después Y: estructura/longitud, tipos/finitud, crecimiento, regularidad, centros como puntos medios.
5. Triangular anillos, recortar celdas y acumular por filas. La geometría se procesa aunque una celda sea ausente; una ausencia no oculta una entrada inválida.
6. Convertir cobertura y después integral, si existe. Cualquier rechazo invalida la operación completa, sin salida parcial.

| Código | Condición |
| --- | --- |
| `INVALID_GRID` | Reglas previas de grilla incumplidas. |
| `UNSUPPORTED_SIZE` | Más de 1024 celdas. |
| `INVALID_POLYGON` | Dominio y topología de #36 incumplidos. |
| `INVALID_EDGES` | Bordes, regularidad o centros incompatibles. |
| `NON_FINITE_INPUT` | Número de entrada no finito/fuera de rango binary64. |
| `CRS_MISMATCH`, `COORDINATE_UNIT_MISMATCH` | Primera etiqueta incompatible en ese orden. |
| `TRIANGULATION_FAILED` | Fallo de descomposición o de una identidad exacta de área; nunca se devuelve un resultado aproximado en su lugar. |
| `NON_FINITE_RESULT` | Agregado no representable como float finito o aritmética geométrica heredada no finita. |
| `UNREPRESENTABLE_RESULT` | Agregado exacto no cero que redondearía a cero. |

Errores con la clase existente `GridError(ValueError)` y atributo estable `code`. Omitir bordes obligatorios es un error de llamada Python. No se añade dependencia global ni se cambia #36.

## Casos y aceptación

[Fixture sintético](cases/grid-coverage-integral.json): 16 casos con `contract`, `operation`, `cases`, cada uno con `id`, `input: {grid,polygon,x_edges,y_edges}` y `expected: {result: ...}` o `{error: ...}`. Referencias analíticas: medio rectángulo (área 2, integral 6), diagonal (2, 8), hueco parcial (3/4, 3/2), cero/null, sin cobertura, suma negativa, frontera en línea de grilla, contacto sin área, U cóncava con dos componentes dentro de una celda (2, 10), U completa (7, 14), cancelación exacta de productos que excederían float y rechazos de extremos/bordes.

Pruebas adicionales por la entrada pública instalada: recorte diagonal con nuevos vértices de intersección, peine de tres componentes desconectadas, colineales permitidos, inversión de orientación/inicio/orden de huecos, aditividad ante cambio de partición para una superficie constante, traslados hasta 2^500, aspecto extremo con diferencia espacial que excedería float pero área finita, agregado subnormal, regularidad decimal y borde por un ULP, CRS/unidades/no mutación, validación de datos escondidos por ausencia/fuera del polígono y límites de tamaño. Expectativas del fixture y metadatos exactos; tolerancia explícita solo en las referencias extremas cuyo resultado analítico es cercano a 2 por la representación binary64 de sus coordenadas.

Construir wheel sin dependencias nuevas, instalar en venv limpio y ejecutar suite completa con `Python -I` desde fuera del checkout, con pruebas/fixtures copiados e importación comprobada desde `site-packages`. SHA exacto, hash wheel y resultados se registran en el PR. No se verifican datos reales, proyecciones suministradas, levantamientos ni superficies con variación dentro de celda. El contrato queda acotado explícitamente; overlay general y GIS geodésico permanecen fuera de alcance.
