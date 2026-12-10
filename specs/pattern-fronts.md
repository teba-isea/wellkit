# Frentes en tiempos solicitados sobre trayectorias ya temporizadas

## Alcance y estado

Casilla exacta «Frentes de avance del barrido a tiempos solicitados»: **parcial**.
Este núcleo autónomo interpola posiciones sobre trayectorias con tiempos
suministrados; no calcula tiempos de viaje. No asume un modelo de campo ni una
relación entre caudal y velocidad. Espesor, porosidad y flujo físico quedan fuera.
No incluye reparto, anisotropía, frentes poligonales, unión de puntos en un
contorno, geodesia ni inferencia de llegada por proximidad. No completa ninguna
otra casilla. Geometría WGS84 y las partes físicas del barrido siguen pendientes.

La salida es un conjunto de posiciones por tiempo, identificado por trayectoria.
Ordenar por identidad solo hace determinista la salida; **no** es un orden
espacial para conectar puntos en un frente. Contrato, fixture y resultados son
sintéticos; no se necesita código, datos ni comportamiento de un motor externo.

## API pública

```python
from petro_methods._kernels.patterns.fronts import TimedPoint, TimedPath, fronts_at_times

path = TimedPath("I/0", [TimedPoint(2, 0, 0), TimedPoint(5, 6, 0),
                         TimedPoint(9, 6, 8)], "arrived", "P")
result = fronts_at_times([path], [0, 3, 7, 9, 10],
                         coordinate_space="projected", length_unit="m", time_unit="day")
assert [f.positions[0].point for f in result.fronts] == [
    None, (2, 0), (6, 4), (6, 8), None]
assert [f.positions[0].status for f in result.fronts] == [
    "not_started", "interpolated", "interpolated", "arrived", "after_arrival"]
```

`TimedPoint(time, x, y)` es inmutable. time es tiempo transcurrido finito no
negativo. x/y son ambos finitos conocidos o ambos `None` (posición desconocida
a ese tiempo). No se admite un tiempo desconocido: no se podría ordenar ni
interpretar su segmento. Números: int/float de Python, sin bool, convertidos a
float; no se aceptan cadenas numéricas, NaN o infinito. `.point` devuelve el par
(x,y) o None.

`TimedPath(path_id, samples, end_kind, target_id=None)` toma una copia inmutable
del iterable de TimedPoint. Identidad no vacía ni solo espacios, conservada
literalmente. Los tiempos de muestras deben ser **estrictamente crecientes
después de convertir a float**; no se ordenan, deduplican ni reparan. No se exige
monotonía espacial: segmentos estacionarios, curvas y retrocesos son válidos.

end_kind es una declaración obligatoria del llamador:

- `arrived`: la última muestra es una llegada confirmada. Requiere una última
  posición conocida y target_id no vacío. El tiempo final es el tiempo de llegada.
- `terminated`: la última muestra es un final confirmado por otro motivo
  (por ejemplo, borde o cancelación). Requiere posición final conocida y
  target_id=None. No se presenta como llegada.
- `incomplete`: fin de los datos disponibles, sin afirmar llegada ni final.
  Admite muestras vacías o última posición desconocida y exige target_id=None.

No hay inferencia automática a partir de la forma o longitud de la trayectoria.
Una trayectoria de una muestra conocida es válida: solo permite conocer ese
instante; en él la condición final tiene prioridad sobre el inicio.

`fronts_at_times(paths, times, *, coordinate_space, length_unit, time_unit)`:

- Copia los iterables de trayectorias y tiempos. Exige identidades únicas.
- Los tiempos solicitados también son no negativos, finitos y estrictamente
  crecientes tras conversión a float. Lista vacía válida. No se aceptan repetidos
  ni se ordenan silenciosamente.
- `coordinate_space="projected"` declara coordenadas planas ya proyectadas en un
  mismo sistema. No transforma ni detecta lat/lon numéricas mal etiquetadas.
- `length_unit`: exactamente `m`, `km` o `ft` (pie internacional).
- `time_unit`: exactamente `s`, `h` o `day`. Todos los tiempos usan la misma
  unidad y origen temporal común, incluidas muestras y solicitudes. No son
  fechas calendario. Un día en este contrato representa 24 horas.
- Las declaraciones son obligatorias, sin conversiones implícitas. Cambiar
  solo la etiqueta no modifica ningún número. El llamador garantiza coherencia
  de proyección, unidades y origen temporal en todas las trayectorias.

No se modifica la API de streamlines ni se le agrega un reloj. Para componer
ambas APIs, el llamador construye TimedPoint con cada punto y su tiempo ya
calculado y declara end_kind según información externa. La prueba de composición
usa una tabla temporal sintética explícita: no constituye un modelo físico.

## Regla de interpolación y límites

Para `t_a < t < t_b` en el segmento de muestras adyacentes a/b, ambas conocidas:

```
f = (t - t_a) / (t_b - t_a)
p(t) = (1-f)*p_a + f*p_b
```

Se interpola **por tiempo en ese segmento**, sin repartir por distancia global ni
asumir velocidad constante para toda la trayectoria. La regla supone movimiento
lineal uniforme solo dentro del intervalo observado; no reconstruye trayectorias
no muestreadas. Un tiempo exacto de muestra devuelve esa posición exacta, sin
recalcularla. La combinación convexa evita desbordar la resta entre coordenadas
opuestas grandes; usa math.fsum para sumar sus términos.

Una muestra desconocida bloquea la interpolación en sus dos intervalos
adyacentes. No se salta el hueco hacia otras muestras conocidas. En su instante
exacto devuelve posición ausente. Las muestras conocidas que rodean un hueco
siguen siendo válidas en sus propios instantes.

Para t menor que el primer tiempo, no se inventa posición inicial. Para t mayor
que el último tiempo, no se extrapola, no se prolonga un segmento y no se mantiene
el extremo como si fuera una observación del frente. Esto también rige después
de una llegada confirmada: se conserva el hecho histórico, no una posición.

## Salida y estados

`FrontResult(fronts, time_unit, length_unit)` es inmutable. fronts es tupla de
`Front(time, positions)` en el orden de tiempos solicitados. positions es tupla
de `FrontPosition(path_id, point, status, target_id)` ordenada por path_id.
Cada trayectoria aparece en todos los tiempos pedidos, incluso si está ausente.

| status | point y significado |
| --- | --- |
| missing_path | None: trayectoria sin muestras |
| not_started | None: t anterior a la primera muestra |
| start | Primera posición conocida, si no es además la última |
| sample | Posición exacta conocida de una muestra interior |
| interpolated | Posición interpolada entre muestras adyacentes conocidas |
| missing_position | None: muestra desconocida o segmento adyacente a ella |
| arrived | Última posición conocida, en tiempo exacto de llegada declarada |
| terminated | Última posición conocida, en tiempo exacto del final declarado |
| last_sample | Última posición conocida, sin final ni llegada confirmados |
| after_arrival | None: t posterior a llegada confirmada |
| after_termination | None: t posterior al final confirmado |
| beyond_data | None: t posterior al último dato de trayectoria incompleta |

En el último instante, una posición desconocida da missing_position; una
conocida usa arrived/terminated/last_sample según la declaración. En trayectoria
de una muestra, esta regla prevalece sobre start. target_id se expone únicamente
en arrived y after_arrival: en este último es información histórica, no una
posición extrapolada. En los demás estados es None. No hay confusión entre
posición válida (0,0), ausencia None y trayectoria vacía.

Sin trayectorias, cada frente tiene positions vacías. Sin tiempos pedidos,
fronts es vacío, pero igual se validan las trayectorias recibidas. No hay estado
persistente ni resultados parciales ante error.

## Errores y precisión

`FrontError(ValueError)` expone `.code`:

| code | Condición |
| --- | --- |
| invalid_identity | Identidad de trayectoria o destino de llegada no válida |
| invalid_time | Tiempo no numérico, bool, no finito, negativo o fuera de rango |
| invalid_coordinate | Coordenada no válida o par parcialmente desconocido |
| invalid_sample | Muestras no iterables o elementos diferentes de TimedPoint |
| nonincreasing_time | Tiempos de muestras o solicitudes repetidos/decrecientes |
| invalid_termination | Declaración final incoherente, vacía o sin posición final |
| invalid_coordinate_space | Declaración diferente de projected |
| invalid_unit | Unidad no admitida |
| invalid_input | Trayectorias o solicitudes no iterables |
| invalid_path | Elemento diferente de TimedPath |
| duplicate_path | Identidad de trayectoria repetida |
| nonfinite_result | Interpolación fuera del rango float |

Omitir argumentos obligatorios produce TypeError. Las comparaciones de tiempos
son exactas sobre float, sin tolerancia ni agrupación. Enteros muy próximos
pueden colapsar tras conversión y se rechazan si rompen el orden. Las posiciones
interpoladas usan doble precisión, sin redondeo decimal. No se garantiza precisión
relativa cerca de cancelación espacial ni se recuperan detalles perdidos en las
entradas. No hay estimación del error físico o de muestreo temporal.

## Evidencia reproducible

Fixture: `specs/cases/pattern-fronts.json`, sin datos reales. Trayectoria angular
(0,0) en día 2, (6,0) en día 5 y (6,8) en día 9: velocidades de segmento
sintéticas (2,0) y (0,2) m/día. Día 3 da (2,0), día 7 da (6,4). Incluye trayectoria
con posición faltante, final por terminación y trayectoria ausente. Antes y
después del intervalo válido se comprueban posición None y estado específico.

Las pruebas de API cotejan exactamente fixture y extremos; prueban tiempos no
uniformes, huecos, segmento estacionario, trayectoria de una muestra, transformación
coherente de unidades/origen, composición con streamlines, inmutabilidad,
coordenadas extremas y rechazos. La conversión manual a km/ft usa tolerancia
absoluta 1e-12 en estos casos. No se valida ni atribuye un modelo físico de viaje.

Tras instalar el paquete, ejecutar `python -m unittest discover -s tests`.
La validación de distribución instala el wheel sin dependencias en venv nuevo,
copia suite y fixtures fuera del checkout y ejecuta Python con `-I`. El paquete
no requiere los fixtures como recursos de ejecución.
