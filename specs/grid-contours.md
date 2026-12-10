# Curvas de nivel por Marching Squares en centros cartesianos

## Alcance y trazabilidad

Implementación independiente de TODO.md línea 39 en la base
`c17699446405ebbd02430b5aa3658dd9c06176c5`:
`- [ ] Trazado de curvas de nivel con cierre de líneas y huecos sin datos.`
Solo biblioteca estándar y casos nuevos sintéticos. No modifica TODO, módulos
existentes, máscaras poligonales, CI ni configuración de empaquetado.

Marching Squares conecta intersecciones de nivel entre **centros de muestras**
adyacentes en ejes cartesianos explícitos. No supone bordes externos a esos
centros, proyección, CRS, unidades geográficas, remuestreo, relleno o continuidad
por datos desconocidos. No reconstruye una superficie única a partir de muestras
ni certifica que las líneas sean polígonos simples aptos para operaciones GIS.

## API y ejemplo ejecutable

```python
from petro_methods._kernels.grid.contours import contours

lines = contours(
    [[0, 0, 0], [0, 2, 0], [0, 0, 0]],
    x=[0, 1, 2], y=[0, 1, 2], levels=[1], saddle='high',
)
assert len(lines) == 1
assert lines[0].closed
assert lines[0].points == ((0.5, 1), (1, 0.5), (1.5, 1), (1, 1.5), (0.5, 1))
```

`contours(values, *, x, y, levels, saddle="high")` recibe:

- `x`, `y`: iterables finitos de al menos dos int/float Python finitos, excluidos
  bool y subtipos. Se convierten a float y deben ser estrictamente crecientes.
  Coordenadas duplicadas o colapsadas por conversión a float se rechazan. No se
  exige separación uniforme: es una malla rectangular con ejes independientes.
- `values`: iterable de filas de longitud len(x), con exactamente len(y) filas.
  `values[j][i]` corresponde al centro (x[i],y[j]); j aumenta hacia y creciente.
  Cada valor es int/float finito, None o NaN float Python. Negativos y cero son
  valores válidos. None y NaN significan **ausencia**, no cero. Infinitos, bool,
  cadenas y números fuera del dominio float se rechazan.
- `levels`: iterable finito de niveles int/float finitos, sin duplicados después
  de convertir a float. Se procesan en orden ascendente, independientemente del
  orden suministrado. Vacío devuelve tupla vacía tras validar la malla.
- `saddle`: high o low, elige explícitamente qué clase se conecta por diagonal
  en la celda ambigua. No se evalúa un valor central inferido ni un decider bilineal.

Los ejes pueden generarse antes de llamar, por ejemplo `x=(10+2*i for i in
range(3))`; el cliente resuelve origen y espaciado. No se incorpora otro contrato
de grilla ni se importan módulos GIS existentes. El cliente suministra x e y en
una misma unidad cartesiana coherente; puntos de salida conservan esas unidades.
levels tiene la unidad de values. No se comprueba dimensionalidad ni se convierte.

## Reglas de celda, silla, igualdad y planicie

Cada cuadrilátero entre centros usa sus cuatro muestras. Si cualquiera falta,
se descarta el cuadrilátero **completo**, sin estimar las esquinas ni cruzarlo.
Puede perderse más superficie que un único punto desconocido: es una política
conservadora y explícita. No se añade borde artificial ni se puentea el hueco.

Se clasifica alta una muestra v >= level y baja una muestra v < level. No hay
epsilon ni tolerancia de igualdad. Una arista tiene cruce solo si sus clases
son distintas. Para a != b, la intersección usa t=(level-a)/(b-a) y la coordenada
(1-t)P_a+tP_b. Si a o b coincide exactamente con level, se usa su centro exacto.

- Cero o cuatro esquinas de clase alta: ningún segmento.
- Dos cruces: un segmento entre ambos.
- Cuatro cruces (esquinas alternas altas/bajas): con saddle=high se emparejan
  las dos aristas alrededor de **cada esquina baja**, conectando las regiones
  altas por la diagonal. Con saddle=low se emparejan alrededor de cada alta.
  Las dos políticas producen geometrías distintas válidas por contrato.
- Una arista con ambos extremos iguales al nivel no genera un cruce propio.
  Una celda constante igual al nivel no produce líneas. Un área plana igual se
  clasifica como alta; su frontera con muestras bajas puede producir trazos.
  No se intenta enumerar los infinitos puntos de una región plana de nivel.
- Una tangencia que solo genera una línea colapsada a un punto se omite.

Son decisiones deterministas de discretización, no garantía de la topología
exacta de una superficie continua entre centros. Igualdad exacta y planicies
pueden generar contactos o trazos coincidentes; no se promete una representación
única de esas degeneraciones ni invariancia al cambiar valores dentro del
redondeo. Para evaluar una isla binaria se recomienda un nivel intermedio si
se desea evitar la degeneración en los valores extremos, sin cambiarlo por el
cliente automáticamente.

## Conectividad, cierre y orden de salida

Se conectan los segmentos por la **identidad de su arista de malla compartida**.
Una posición redondeada igual o próxima no fusiona aristas diferentes. Esto
conserva las decisiones de celda incluso en vértices exactos y evita uniones por
proximidad que podrían unir componentes separados. Cada nodo de arista tiene
como máximo dos segmentos incidentes: uno por cada celda conocida adyacente.
Se recorren primero componentes con extremos abiertos y después ciclos.

Solo se marca `closed=True` al retornar al **mismo nodo topológico de inicio**.
No se añade un segmento para cerrar una línea que termina en el borde del dominio
entre centros o de una celda descartada. Un anillo devuelto repite su primer
punto al final porque el recorrido ya ha regresado allí. La coincidencia
geométrica entre extremos no sustituye esa prueba topológica.

Se eliminan puntos consecutivos duplicados producidos por intersecciones
exactas en vértices. Una línea abierta necesita al menos dos puntos distintos;
un ciclo necesita al menos tres puntos distintos para emitirse. No se simplifican
los demás puntos, no se suaviza y no se agrupan segmentos por cercanía.
Trazos de aristas distintas pueden coincidir geométricamente en casos planos:
no se realiza una unión booleana de esas geometrías.

Devuelve una tupla de `ContourLine(level, points, closed)` inmutables:
points es tupla de pares (x,y). Primero niveles crecientes, después orden
lexicográfico por secuencia de puntos y closed. Se elige entre los dos sentidos
la secuencia lexicográficamente menor; para ciclos se inicia en la coordenada
mínima y también se comparan rotaciones empatadas. Es orden canónico reproducible,
**no** una garantía de lado alto/izquierdo, orientación física ni clasificación de
huecos interiores/exteriores. closed no identifica por sí mismo una máscara.
Los constructores dataclass son contenedores; contours aplica las validaciones.
No se modifica ninguna entrada. Iterables válidos se consumen una vez.

## Dominio numérico y rechazos

Todos los datos finitos se convierten a float al entrar. Las posiciones de cruces
se calculan mediante Fraction de biblioteca estándar sobre esos float exactos:
se evita desbordar b-a y diferencias entre coordenadas extremas. El resultado
final se convierte a float. Si una intersección estrictamente interior se redondea
a uno de los centros extremos, se rechaza con coordinate_resolution; no se
inventa igualdad ni una conexión distinta. Una igualdad real de muestra/nivel
sí admite ese extremo. No se admiten ejes cuyo crecimiento no es representable.
No se certifica geometría exacta a escalas menores que la resolución float.

| ValueError (mensaje estable) | Condición |
| --- | --- |
| invalid_saddle | Política distinta de high/low |
| invalid_axis | Eje insuficiente, tipo inválido, no finito o no creciente en float |
| invalid_value | Muestra inválida distinta de None/NaN |
| invalid_shape | Número de filas/columnas incompatible con los ejes |
| invalid_level | Nivel no numérico finito |
| duplicate_level | Niveles repetidos en float |
| coordinate_resolution | Cruce interior colapsa a centro por redondeo de coordenadas |
| topology_error | Recorrido inconsistente con componentes de grado máximo dos |

Se valida política, ejes x/y, filas con valores, altura, niveles y duplicados;
luego se trazan niveles ascendentes y celdas por y/x. No se devuelven resultados
parciales. Argumentos no iterables o iteradores rotos conservan errores Python.

## Oráculos y aceptación

[cases/grid-contours.json](cases/grid-contours.json) contiene entradas y geometría
esperada nuevas: plano z=x → x=level; isla con centro 2 rodeado de 0 → diamante
a nivel 1; silla alterna con ambas políticas; hueco que corta un plano en dos
líneas abiertas; vértices exactos; planicie constante y máximo tangente aislado.
Las posiciones son intersecciones manuales a mitad de arista, sin consultar al
algoritmo probado para generar expectativas.

`tests/test_grid_contours.py` consume el fixture por API pública y comprueba
reflexión, trasposición, cambio de signo con inversión de política, ejes generados
y no uniformes, niveles permutados, inmutabilidad, no mutación, ausencia/NaN,
anillo cortado, huecos sin puentes, igualdad y planicies, extremos ±1e308,
subnormales y rechazo cuando una arista no admite un cruce interior representable.
Para los casos racionales binarios exactos se compara geometría exacta. Ningún
test necesita librerías externas ni datos/proyección del proveedor.

La descripción general de la ambigüedad diagonal y de líneas abiertas al tocar
regiones excluidas se contrasta con la [documentación pública de find_contours](https://scikit-image.org/docs/stable/api/skimage.measure.html#skimage.measure.find_contours).
No se importa esa biblioteca, no se copia su código y no se afirma igualdad de
contratos, orientación o degeneraciones. Las políticas anteriores son propias.
El PR registra SHA probado, wheel y suite con Python -I instalado fuera del
checkout. No se verificaron otras versiones/plataformas ni paridad externa.
