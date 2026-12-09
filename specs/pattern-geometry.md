# Geometría plana de patrones

## Estado y alcance independiente

Casilla exacta: «Geometría de patrones: contornos, áreas y distancias»:
**parcial**. Este núcleo resuelve el caso de coordenadas planas ya proyectadas.
No completa ninguna otra casilla del TODO. No incluye barrido, elección de
centro por símbolos, inferencia de roles, membresía ni conversiones de unidades.

El alcance consultado es únicamente
[pattern-recovery/GEOMETRY.md](https://github.com/teba-isea/ofm-recovery/blob/main/pattern-recovery/GEOMETRY.md),
blob `61e9b0eb78e6dfd38d937bb6e0fb11244675d736`. La casilla completa describe
área y distancias geográficas WGS84. Aquí no hay cálculo geodésico, proyección,
reparación espacial ni paridad SQL. El triángulo plano sí tiene área; no se
reproduce un umbral de cuatro vértices. Esta especificación y su fixture son
autónomos, sintéticos y no necesitan código, datos ni software del proveedor.

## Entrada y API pública

```python
from petro_methods.patterns.geometry import ProjectedMember, pattern_geometry

members = [ProjectedMember("I", "injector", 0, 0),
           ProjectedMember("E", "producer", 4, 0),
           ProjectedMember("N", "producer", 0, 3)]
result = pattern_geometry(members, coordinate_space="projected", unit="m",
                          center_role="injector")
assert result.area == 6
assert result.contour == ((0, 0), (4, 0), (0, 3), (0, 0))
assert [(r.member_id, r.distance) for r in result.distances] == [
    ("E", 4), ("I", 0), ("N", 3)]
```

`ProjectedMember(member_id, role, x, y)` es un registro inmutable. Identidad y
rol son cadenas no vacías ni solo espacios, conservadas literalmente. x e y
son int o float finitos de Python (sin bool), convertidos a float. No admite
campos latitud/longitud. Coordenadas negativas y miembros distintos coincidentes
son válidos. La identidad debe ser única dentro de la llamada.

`pattern_geometry(members, *, coordinate_space, unit, center_role)` toma una
copia del iterable de miembros, sin modificarlo. Los tres argumentos nombrados
son obligatorios. `coordinate_space="projected"` declara que el llamador ya
proyectó las coordenadas a un mismo sistema cartesiano apropiado para el área.
No se acepta `WGS84`, `geographic` o EPSG:4326. **La API no puede distinguir
numéricamente una longitud de una coordenada proyectada mal etiquetada**: no
hay detección por rangos ni transformación implícita. El llamador garantiza
proyección, procedencia y unidad coherentes de todos los miembros.

`unit` acepta exactamente `m`, `km` o `ft` (pie internacional); no admite grados.
Los valores se usan literalmente: cambiar solo la etiqueta no convierte nada.
`center_role` es un rol explícito cualquiera y debe seleccionar exactamente un
miembro. No hay prioridad productor/inyector ni elección por identidad, posición,
símbolos o frecuencia de otros roles. Cero o varios candidatos son error,
incluso para dos miembros. Se calcula la distancia a **todos** los miembros,
incluido el centro con distancia cero; no se calcula un centroide.

## Contorno, área y distancias

Se eliminan coordenadas duplicadas para construir la envolvente convexa con
cadena monótona. Se ordenan pares (x,y) lexicográficamente. Un giro no positivo
elimina vértices intermedios, incluidos colineales de aristas. No hay tolerancia
espacial ni redondeo previo. Los puntos interiores no aparecen en el contorno.

La salida `PatternGeometry` es inmutable y contiene:

- `contour`: tupla de pares (x,y). Para tres o más vértices no colineales es un
  anillo cerrado, antihorario, empezando en el menor par lexicográfico; se repite
  el primer vértice al final una sola vez. El orden de entrada no importa.
- `area`: suma de áreas triangulares desde el primer vértice de la envolvente,
  usando productos cruzados de coordenadas relativas y `math.fsum`. No se
  calcula área de anillos arbitrarios, huecos o polígonos cóncavos suministrados.
- `center_id`: identidad del único miembro del rol elegido.
- `distances`: tupla de `MemberDistance(member_id, distance)`, ordenada por
  identidad; distancia euclídea `hypot(x-x_c, y-y_c)`.
- `length_unit` y `area_unit`: unidad declarada y su cuadrado (`m2`, `km2`, `ft2`).

Un único punto distinto produce contorno de longitud uno y área cero. Dos puntos
o cualquier conjunto colineal producen los dos extremos ordenados sin cerrar,
con área cero. Tres puntos no colineales producen área triangular positiva.
Entrada vacía falla al no poder elegir centro.

Los cálculos usan float de doble precisión; coordenadas relativas reducen la
cancelación por traslación pero no recuperan detalle perdido al convertir o
restar números enormes. Puntos casi colineales se clasifican por el producto
cruzado flotante, sin predicados geométricos exactos. Desbordamientos o resultados
intermedios no finitos se rechazan, aun cuando pudiera existir una solución con
aritmética de mayor precisión. No hay garantía de invariancia para traslaciones
que destruyan resolución de entrada.

## Errores y validación portable

`GeometryError(ValueError)` expone `.code`, sin resultados parciales:

| Código | Condición |
| --- | --- |
| `invalid_identity` | Identidad, rol o rol de centro no válido |
| `invalid_coordinate` | Coordenada no numérica, bool, no finita o fuera de rango float |
| `invalid_coordinate_space` | Declaración diferente de projected |
| `invalid_unit` | Unidad diferente de m, km o ft |
| `invalid_member` | Entrada no iterable o elemento que no es ProjectedMember |
| `duplicate_member` | Identidad repetida, aunque coincida el registro |
| `ambiguous_center` | Cero o más de un miembro del rol de centro |
| `nonfinite_result` | Producto cruzado, área o distancia no representable |

Omitir argumentos obligatorios produce TypeError de Python.

Fixture: `specs/cases/pattern-geometry.json`, rectángulo de 4 por 3 y puntos
interiores, colineales y coincidentes. Área analítica 12, diagonal 5; un
subconjunto triangular tiene área 6. Las pruebas invocan la API pública y cotejan
anillo y orden exactos, distancias analíticas, degeneración, permutación,
traslación por (1e12,-1e12), unidades escaladas y errores. No hay valores
recuperados ni coordenadas reales. Para magnitudes flotantes se usa tolerancia
absoluta 1e-7 en estas escalas analíticas; topología, identidades y unidades se
comparan exactamente. Ejecutar `python -m unittest discover -s tests` después de
instalar el paquete. El fixture se distribuye con el repositorio, no es un
recurso requerido por el paquete instalado.

Queda pendiente la casilla completa: especificar y validar el comportamiento
geodésico y la política global de geometría en un trabajo separado. Este núcleo
no decide una biblioteca para ello.
