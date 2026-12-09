# Conjuntos explícitos y agregación mensual por patrón

## Alcance y procedencia

Contrato independiente `pattern-aggregation-v1`, Python >=3.11, biblioteca estándar.
Cubre las líneas 52–54 de `TODO.md` en la base
`8fbb5d2174df8f89710f2903d774a92b836ea4cb`: combinación y filtrado explícitos,
suma mensual y promedio mensual con tratamiento explícito del cero.
No modifica las casillas del archivo compartido.

Se consultaron **solo** los documentos de alcance
[GROUPING.md](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/pattern-recovery/GROUPING.md)
y [SELECTIONS.md](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/pattern-recovery/SELECTIONS.md),
fijados al commit `47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef` del archivo de
recuperación. Sus blobs son `81bd60c519ffd279b7dda9eaf56f0c0baf3cb13a` y
`1d50e9e63b46741535e2f7a3fc2623957a31d8a2`, respectivamente.
No se importó código, datos, DLL ni fixtures externos. Los casos son sintéticos.

Los documentos confirman selección/filtrado, patrones de conjuntos distintos,
series mensuales, suma y promedio **por aporte**, faltantes omitidos, promedio
que excluye ceros, negativos y cancelación. El cotejo llegó a cinco patrones:
esta API rechaza selecciones de más de cinco patrones no vacíos. No incorpora
Minimum/Maximum/Count: esos nombres no confirmaron reducciones distintas de suma.

## Decisiones explícitas frente a la referencia

La referencia describe un operador antiguo cuyo resultado depende del árbol,
contención, identidad del operando izquierdo y catálogo del primer conjunto:
puede pasar de aportes repartidos a volumen bruto por completación única.
**Esta API no reproduce esas consultas ni afirma paridad numérica con ellas.**
Usa álgebra explícita de pares `(PatternKey, completion_id)`, sin búsquedas por
nombre, precedencia implícita, resurrección de completaciones filtradas ni cambio
a volumen bruto. Una llamada anidada define el árbol; `union` es asociativa e
idempotente. Se puede unir e intersectar en cualquier árbol, sin parser de texto
ni operadores sobrecargados. El modo de promedio `include` es una opción nueva
explícita; `exclude` corresponde al tratamiento del cero documentado.

Quedan fuera geometría, barrido, inferencia de membresía, factores, pérdidas,
reparto, conversiones, calendarios continuos y otras frecuencias. Los aportes
llegan ya resueltos por el llamador, por ejemplo desde `allocate_monthly`.

## API pública

Importar de `petro_methods.patterns.aggregation`:

- `PatternKey(set_id, pattern_id)` identifica un patrón sin confundir nombres
  iguales de conjuntos distintos. Identidades y unidades son cadenas no vacías
  ni solo espacios; se conservan literalmente, incluidas mayúsculas y espacios.
- `select_pattern(key, completion_ids)` devuelve una `Selection` inmutable.
  Las completaciones son explícitas; repetidas se colapsan. Selección vacía válida.
- `union(left, right)` une pares patrón/completación.
- `intersect(left, right)` conserva pares presentes en ambas selecciones.
- `filter_completions(selection, completion_ids)` restringe cada patrón a las
  completaciones suministradas. No cambia la semántica de la agregación.
- `Selection(members)` permite construir una selección con pares
  `(PatternKey, iterable_de_completaciones)`; toma una copia inmutable canónica,
  ordenada, unifica patrones repetidos y elimina patrones sin completaciones.
- `MonthlyContribution(month, pattern, completion_id, record_id, value)` es un
  aporte de **una sola variable**, ya repartido si corresponde. `month` es
  `datetime.date` exactamente, primer día del mes. `record_id` distingue aportes
  de una misma completación dentro de un mes: el promedio es por aporte, no por
  completación ni por cantidad de días. La misma variable, unidad y revisión
  deben ser coherentes en toda llamada; el llamador garantiza esa procedencia.
  `value` admite `int` o `float` finitos de Python, positivos, cero y negativos,
  o `None` (desconocido). Excluye bool, cadenas numéricas, Decimal y no finitos.
- `monthly_sum(contributions, selection, *, unit)` suma valores conocidos.
- `monthly_average(contributions, selection, *, unit, zero_policy)` requiere
  `zero_policy="include"` o `"exclude"`, sin valor por defecto. Ambos omiten
  `None`; `exclude` también omite ceros del numerador y denominador. Los negativos
  cuentan; la cancelación de aportes no nulos puede producir cero válido.

Ejemplo con precedencia explícita:

```python
from datetime import date
from petro_methods.patterns.aggregation import (
    PatternKey, MonthlyContribution, select_pattern, union, intersect, monthly_average,
)
a = select_pattern(PatternKey("S", "A"), ["C1", "C2"])
b = select_pattern(PatternKey("S", "B"), ["C1"])
selection = intersect(union(a, b), a)
rows = [MonthlyContribution(date(2024, 1, 1), PatternKey("S", "A"), "C1", "r1", 10),
        MonthlyContribution(date(2024, 1, 1), PatternKey("S", "A"), "C2", "r1", 0)]
result = monthly_average(rows, selection, unit="m3", zero_policy="exclude")
assert result[0].value == 10
```

## Ausencia, cero y condición de no doble conteo

Una fila no seleccionada se omite. Un mes sin filas seleccionadas no aparece.
Un mes con filas seleccionadas todas desconocidas aparece con valor `None`.
Una suma de ceros conocidos da cero. Un promedio de solo ceros da cero con
`include` y `None` con `exclude`. No hay relleno de huecos temporales.

La identidad de aporte es `(month, PatternKey, completion_id, record_id)`.
Las funciones rechazan duplicados **globalmente**, incluso fuera de selección
y aunque coincidan los valores. La unión guarda cada par patrón/completación
una sola vez y cada fila seleccionada se recorre una sola vez. Condición
verificable: `reduce(rows, union(s, s)) == reduce(rows, s)`; duplicar una fila
produce `duplicate_contribution`. Distintos patrones pueden recibir aportes de
la misma completación, pero salen en agregados diferentes: no se ofrece un
«total de todos los patrones» ni se presume conservación de factores. Si un
origen reetiqueta el mismo aporte con otro `record_id`, esta API no puede detectar
el duplicado semántico: la unicidad estable del origen es responsabilidad del
llamador.

## Salida, errores y precisión

Ambas reducciones devuelven tupla de `MonthlyAggregate`, ordenada por
`(month, PatternKey)`, con `value`, `unit`, `valid_contributions` (denominador en
promedio; conocidos en suma), `missing_contributions` y `zero_contributions`
(ceros observados, incluso excluidos). No se modifica la entrada ni hay estado.
La suma usa `math.fsum`; el promedio divide por aportes válidos. Si la suma
intermedia desborda, el promedio intenta sumar valores divididos por el número
de aportes. Se rechazan resultados no finitos. No hay redondeo decimal adicional.
Tolerancia numérica de fixture: relativa y absoluta `1e-12`; identidades,
selecciones, fechas, contadores y `None` se comparan exactamente.

`AggregationError(ValueError)` expone `.code`. Rechazo total sin salida parcial:

| Código | Condición |
| --- | --- |
| `invalid_identity` | Identidad/unidad vacía o tipo de patrón incorrecto en aporte |
| `invalid_selection` | No es Selection/PatternKey donde se exige o IDs como cadena |
| `selection_scope` | Más de cinco patrones no vacíos |
| `invalid_month` | No es date sin hora o no es primer día |
| `invalid_number` | Número de tipo incorrecto o no finito |
| `invalid_record` | No es MonthlyContribution |
| `invalid_zero_policy` | Política distinta de include/exclude |
| `duplicate_contribution` | Identidad de aporte repetida |
| `nonfinite_result` | Desborde o resultado no finito |

Dataclasses validan al construirse. En reducción se valida selección, unidad,
política; después filas y duplicados en orden de entrada; finalmente cálculo
ordenado por mes/patrón. No se define diagnóstico estable para contenedores
malformados que no se puedan iterar o desempaquetar.

## Pruebas portables

[Fixture JSON](cases/pattern-aggregation.json) especifica campos y resultados
esperados. Fechas ISO se convierten a date al cargar; JSON no es una entrada
especial del motor. Incluye nombres iguales en conjuntos distintos, aportes
repetidos de una completación, negativos, cancelación, cero, faltantes y huecos.
Las pruebas ejercitan la API y la integración con asignación/reparto, selección
vacía, filtro, precedencia de llamadas, solapamiento idempotente, duplicados,
cinco patrones, límites numéricos y orden inverso.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m pip wheel . --no-deps --no-build-isolation -w /tmp/pattern-wheels
```

Para verificar instalación, crear un venv fuera del checkout, instalar la wheel,
copiar `tests/` y `specs/cases/` a un directorio externo y ejecutar desde allí:

```sh
/tmp/pattern-venv/bin/python -I -c 'import petro_methods.patterns.aggregation as a; print(a.__file__)'
/tmp/pattern-venv/bin/python -I -m unittest discover -s tests -v
```

SHA exacto, conteo de pruebas y hash de wheel quedan en el PR. La aceptación
cubre Python/Linux y casos sintéticos; no se ejecutaron bancos propietarios,
Windows/macOS ni datos reales.
