# Geometría local WGS84 con backend explícito y opcional

## Alcance cerrado y fuentes

«Geometría de patrones: contornos, áreas y distancias» queda **completa dentro
del dominio local declarado**, como alternativa geodésica al núcleo plano.
Se exige WGS84, orden latitud/longitud explícito, grados y un centro por rol
único. No se cambian el núcleo plano ni otras APIs. No se atribuye paridad SQL,
reproyección general, precisión de datos de campo o comportamiento global.

Fuentes primarias consultadas:

- [Karney, Algorithms for geodesics, arXiv:1109.4448v2](https://arxiv.org/abs/1109.4448v2):
  fundamento del motor elipsoidal directo/inverso y de sus magnitudes integrales.
- [Geodesics on an ellipsoid, GeographicLib](https://geographiclib.sourceforge.io/html/python/geodesics.html):
  problemas geodésicos, ambigüedad de azimuts casi antipodales y área geodésica.
- [API oficial Python](https://geographiclib.sourceforge.io/html/python/code.html):
  WGS84, Inverse y Polygon/AddPoint/Compute; parámetros a=6378137 m y
  f=1/298.257223563; salida de distancia en m y área en m².

No se reimplementan los algoritmos de Karney. El backend es inyectable y
explícito. El adaptador opcional usa GeographicLib pure Python, probado con
versión **2.1**; no se añade una dependencia a pyproject ni se copia código de
la biblioteca. Su ausencia no impide importar ni usar el paquete base.

## Dominio local y antimeridiano

Las coordenadas de **todos los miembros** deben cumplir:

- |latitud| <=80 grados. Polos y proximidades por encima del límite se rechazan.
- Rango de latitudes <=2 grados y rango de longitudes desenvueltas <=2 grados.
- Un único corte de longitud por el mayor hueco circular entre valores distintos.

Son límites conservadores de contrato, no parámetros a ampliar silenciosamente.
Constantes públicas MAX_ABS_LATITUDE=80 y MAX_LOCAL_SPAN=2. Un patrón local
junto al antimeridiano es válido; uno casi antipodal, global, polar o candidato
a encerrar un hemisferio no se acepta. Los límites se comprueban antes del
contorno y del área. No se decide un interior global ni una orientación para
el resto de la Tierra. Las aristas geodésicas pueden curvarse fuera del rectángulo
de vértices, pero el dominio pequeño, lejos de los polos, evita la ambigüedad global.

Longitudes de entrada en [-180,180]; +180 se canoniza a -180. Se ordenan valores
únicos y se calculan todos los huecos circulares, incluido el de cierre. Se corta
después del mayor hueco; si hay empate, se rechaza con ambiguous_unwrap. Los
valores menores al inicio del intervalo reciben +360. Así 179.5/-179.5 se
representan como 179.5/180.5, sin convertir un segmento corto en uno de 359 grados.
El inicio del intervalo queda en [-180,180) y es independiente del orden de entrada.

## Entrada y API

```python
from petro_methods._kernels.patterns.geodesic import (
    GeographicMember, GeographicLibBackend, geodesic_pattern,
)

backend = GeographicLibBackend()  # requiere instalar GeographicLib por separado
members = [GeographicMember("I", "injector", 0, 179.5),
           GeographicMember("E", "producer", 0, -179.5),
           GeographicMember("N", "producer", 1, 179.5)]
result = geodesic_pattern(members, backend=backend, center_role="injector",
                           datum="WGS84", angular_unit="degree")
assert result.area_m2 > 0
assert result.length_unit == "m"
```

GeographicMember(member_id,role,latitude,longitude) es inmutable. Identidad/rol
son cadenas no vacías ni solo espacios, conservadas literalmente. Coordenadas
int/float finitas de Python sin bool; no se aceptan cadenas numéricas, NaN,
infinitos o coordenadas fuera de [-90,90]/[-180,180]. Se convierten a float.
No hay x/y ni conversión de metros, radianes o una proyección. El orden de todos
los pares públicos, incluidos vértices, es **(latitude,longitude)**.

geodesic_pattern exige backend, center_role, datum y angular_unit nombrados,
sin valores por defecto. datum debe ser WGS84 y angular_unit degree. Copia el
iterable de miembros, exige identidades únicas y exactamente un miembro del rol
de centro. Entrada vacía o rol ausente/múltiple falla. No infiere centro por
símbolos, frecuencia, nombre o centroide. Calcula distancias del centro a todos
los miembros, incluido él mismo; coincidencias de identidades distintas son válidas.

## Contorno y degeneración geodésica

Se ordenan coordenadas distintas por (longitud desenvuelta,latitud) para construir
cadenas inferior/superior. En lugar de producto cruzado de grados se usa la
orientación elipsoidal: para origen o, puntos a/b, el backend resuelve los
azimuts iniciales aa/ab de las geodésicas cortas o->a y o->b. El signo de
sin(aa-ab) define giro izquierdo/derecho. Diferencias exactas 0 y 180 grados
se tratan como colineales. Se eliminan giros no positivos de cada cadena.

En este dominio local las geodésicas cortas y el orden longitudinal dan una
envolvente local determinista. No es una envolvente de un dibujo lat/lon plano:
tres puntos de igual latitud fuera del ecuador generalmente **no** son colineales
en geodesia, por la curvatura de la arista; la prueba conserva su triángulo.
No es una solución de envolvente global, geometría esférica de polos, uniones,
huecos o anillos autointersectantes suministrados por el usuario.

Un punto distinto da contorno de longitud uno y área cero. Dos extremos o
conjunto colineal geodésico da segmento sin cerrar y área cero; ejemplos exactos
comprobados: ecuador y meridiano. Tres o más vértices dan anillo cerrado con el
primero repetido una sola vez, orientación antihoraria y arranque en el menor par
(longitud desenvuelta,latitud). Las aristas son geodésicas WGS84 más cortas,
no arcos de paralelo ni segmentos rectos de un mapa.

El backend calcula el área firmada CCW de los vértices sin repetir el cierre.
Se exige resultado finito no negativo y estrictamente menor que el área de un
hemisferio WGS84. No se aplica abs a una orientación equivocada ni se usa la
superficie complementaria. El límite hemisférico se calcula por la fórmula
analítica del área del elipsoide y se coteja con area0 del motor; no sustituye
los límites locales previos. Distancias son geodésicas inversas directas centro–
miembro, no cuatro tramos de lat/lon ni distancias euclídeas.

GeodesicPattern entrega contour, area_m2, center_id, distances ordenadas por
member_id (GeodesicDistance con distance_m), unwrap_start, backend_name y unidades
explícitas. Contour conserva longitudes **desenvueltas**, que pueden superar 180.
No deben normalizarse por separado al dibujar sin respetar el corte. No hay estado
persistente ni modificación de entradas.

## Protocolo del backend y adaptador opcional

Un backend inyectado declara a=WGS84_A, f=WGS84_F y name no vacío, e implementa:

- inverse(lat1,lon1,lat2,lon2) -> InverseGeodesic(distance_m,initial_azimuth_deg).
  Distancia finita no negativa; azimut inicial finito en [-180,180] grados, con convención
  geodésica desde norte y sentido horario. Debe admitir longitudes desenvueltas.
- polygon_area(vertices_lat_lon) -> área firmada CCW en m² de aristas geodésicas.
  El iterable no repite el primer vértice. El backend cierra el polígono.

Se validan metadatos, métodos y resultados, pero no se puede auditar a partir de
ellos que un backend externo realmente implemente WGS84 o declare unidades con
honestidad. Es una frontera de confianza explícita del llamador. El stub de
pruebas base solo valida el protocolo; no se usa como evidencia geodésica.

GeographicLibBackend importa geographiclib y geographiclib.geodesic únicamente
al construirse. Usa Geodesic.WGS84.Inverse y Polygon con AddPoint y
Compute(reverse=False,sign=True). Version/name quedan visibles en backend_name.
Si no está instalada, lanza GeodesicError con optional_backend_missing y una
instrucción clara de instalarla separadamente o inyectar otro backend. No hay
instalación automática, fallback esférico o cambio de dependencia del paquete.
Una instalación rota por falta de otro módulo no se oculta como ausencia opcional.

La API inversa del adaptador puede resolver una pareja global del motor, y se
contrasta con el ejemplo casi antipodal oficial (-41.32,174.81)/(40.96,-5.50),
distancia 19959679.26735382 m. Eso verifica el adaptador; **no** amplía el dominio
de geodesic_pattern, que rechaza esa misma pareja como patrón no local.

## Evidencia reproducible y precisión

Fixture sintético specs/cases/pattern-geodesic.json: cuadrado de un grado desde
(0,0) a (1,1). Distancia ecuatorial analítica a*pi/180=111319.49079327357 m.
Área de referencia 12308778361.469452 m², calculada con GeographicLib 2.1; se
etiqueta como referencia del backend, **no** como oráculo independiente.

Hay un contraste adicional de área: sobre cada arista geodésica muestreada por
el motor se integra una densidad superficial analítica independiente del acumulador
Polygon. Con e²=f(2-f), u=sin(phi), la primitiva en latitud es:

```
S(phi)=a²*(1-e²)/2 * (u/(1-e²*u²) + atanh(e*u)/e)
Area_CCW = -integral_boundary S(phi) dlongitude
```

La forma proviene del elemento de superficie elipsoidal
`a²*(1-e²)*cos(phi)/(1-e²*sin²(phi))² dphi dlongitude`.
Trapezoides con 256/512/1024 subdivisiones de cada arista convergen y dan error
final menor que 1 m². Las aristas dependen del inverso del mismo backend, pero
el cálculo de área es independiente del algoritmo Polygon; no se oculta esa
parte compartida del contraste.

Pruebas base: backend inyectado, orden de ejes/anillo, rol, degeneración,
dominio local, polos/opuestos, resultados mayores
que hemisferio, no finitos y errores. Un subproceso Python -I bloquea explícitamente
geographiclib y comprueba importación sin ella y error diferido al construir el
adaptador. Pruebas opcionales reales: fixture, ecuador, antimeridiano, puntos
casi coincidentes a ambos lados del corte, alias +180/-180, invariancia de orden,
colinealidad geodésica, ejemplo casi antipodal oficial e integral de área.

Tolerancias: 1e-8 m en ecuador/ejemplo inverso oficial, 1e-7 m para diferencia de
longitudes casi coincidentes cerca de 180, .01 m² para referencia/invariancia de
área y 1 m² para cuadratura superficial auxiliar. No se promete precisión de datos
reales ni una tolerancia global del contorno cerca de degeneración. Azimuts y
giros usan float, sin predicados exactos: conjuntos casi colineales pueden perder
resolución, cambiar topología o ser rechazados por orientación/área del backend.

GeodesicError(ValueError) expone códigos invalid_identity, invalid_coordinate,
invalid_reference, invalid_member, duplicate_member, ambiguous_center,
invalid_backend, invalid_backend_result, backend_failure, ambiguous_unwrap,
nonlocal_pattern y optional_backend_missing. Errores del backend se encadenan
como causa, sin salida parcial. Argumentos obligatorios omitidos producen TypeError.

La distribución se valida en dos venv: wheel base sin GeographicLib, con su
suite y cinco integraciones opcionales omitidas explícitamente; y la misma wheel
con GeographicLib 2.1 instalado separadamente, ejecutando también esas cinco
pruebas. Suite/fixtures se copian fuera del checkout y se usa Python -I. No se
modifica CI, pyproject ni el entorno base para incorporar una dependencia.
