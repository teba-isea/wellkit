# Asignación mensual y reparto por patrón

## Estado y alcance

Contrato independiente `pattern-allocation-v1`, implementado en Python >=3.11
con biblioteca estándar. Cubre asignación mensual por vigencia y reparto de
volúmenes de producción e inyección. Son decisiones explícitas nuevas del
proyecto, basadas en el alcance solicitado; no se afirma compatibilidad ni
paridad con otro programa. No se usaron código, datos ni ejecutables de un
proveedor. Todos los ejemplos son sintéticos.

No incluye agregación por patrón, filtrado de conjuntos, geometría, barrido,
conversión de unidades, inferencia de membresía, balances ni cálculo de factores.
Un factor suministrado no demuestra conectividad física.

## API y entradas

Importar desde `petro_methods._kernels.patterns.allocation`:

- `Membership(completion_id, pattern_id, start, stop, factor, injection_loss)`.
  Identidades explícitas de completación y patrón como cadenas no vacías
  ni solo espacios. Se conservan literalmente; distinguen mayúsculas y espacios.
  `start` es `datetime.date` sin hora, inclusiva; `stop` es fecha exclusiva o
  `None` (sin fin). Se permite cualquier día calendario. `stop > start`.
  `factor` e `injection_loss` son fracciones adimensionales en `[0, 1]` o `None`.
  No hay valores implícitos: incluso cero y pérdida desconocida se suministran.
- `CompletionVolume(month, completion_id, production, injection)`: mes como
  `datetime.date` del primer día; completación explícita; dos volúmenes de mes
  completo, finitos y no negativos o `None`. No son tasas. No hay prorrateo ni
  validación de completitud física de la medición; el llamador debe suministrar
  volúmenes mensuales completos. Un mes sin observación no se inventa.
- `assign_monthly(months, memberships)` recibe iterables de meses únicos y
  `Membership`. Devuelve todas las membresías vigentes en esos meses.
- `allocate_monthly(observations, memberships, *, volume_unit)` recibe iterables
  de `CompletionVolume` y `Membership`; `volume_unit` es una cadena explícita no
  vacía ni solo espacios, común a ambas columnas y todas las observaciones.
  La unidad se conserva sin convertirla ni interpretarla. El llamador garantiza
  la coherencia dimensional.

Los números admitidos son `int` y `float` de Python (no booleanos), representables
como finitos; no se aceptan cadenas numéricas, Decimal o valores no finitos.
`None` corresponde a `null` en JSON y significa desconocido, nunca cero.
Las clases de entrada son dataclasses inmutables que validan al construirse.
No se recibe JSON directamente; el fixture usa fechas ISO `YYYY-MM-DD`, que el
llamador convierte con `date.fromisoformat` antes de construir las filas.

## Reglas y conflictos

Se consulta exclusivamente la vigencia al primer día del mes:
`start <= month < stop`, omitiendo la comparación superior cuando `stop=None`.
Un cambio el día 15 afecta al próximo mes; la membresía anterior, vigente el
primer día, recibe el volumen completo del mes. Un fin exactamente en el primer
día queda excluido y un inicio ese día queda incluido. No se recorre ni se
sintetiza un calendario continuo; se respetan los meses pedidos, incluso huecos.

Para un mismo par `(completion_id, pattern_id)` se rechaza **cualquier**
superposición de intervalos, aun fuera de los meses consultados y aun si los
factores coinciden. Duplicar una membresía también es conflicto. Intervalos
adyacentes son válidos. Completaciones distintas pueden pertenecer al mismo
patrón; una completación puede pertenecer a varios patrones simultáneamente.
No hay prioridad implícita ni elección de la última fila.

Cada fila de observación genera una fila por patrón vigente de esa completación:

```text
production_allocated = production * factor
injection_allocated  = injection * factor * (1 - injection_loss)
```

La pérdida afecta solo a inyección. Si falta cualquier operando de una fórmula,
su resultado es `None`, incluso con factor cero, volumen cero o pérdida uno.
Un volumen numérico cero permanece cero cuando los demás operandos son conocidos.
Producción sigue siendo calculable con pérdida desconocida. No se normalizan
factores entre patrones ni se exige que sumen uno; un reparto puede ser parcial
o sumar más del volumen original. No se infieren remanentes ni pérdidas físicas
fuera de la fórmula indicada. Quien necesite conservación debe validar sus
factores explícitamente antes de llamar esta API.

`assign_monthly` omite pares sin vigencia: no emite filas con patrón ficticio.
`allocate_monthly` rechaza una observación sin al menos una membresía vigente,
para que no se descarte su volumen silenciosamente. Rechaza observaciones
duplicadas por `(month, completion_id)`, incluso si coinciden los valores.
No exige observaciones para todas las completaciones de las membresías.

## Salidas y errores

Ambas funciones devuelven tuplas ordenadas por
`(month, completion_id, pattern_id)`, independientemente del orden de entrada.
`Assignment` contiene esos tres campos, `factor` e `injection_loss`.
`AllocatedVolume` añade `production`, `injection` (volúmenes repartidos) y
`volume_unit`; conserva también los factores usados. No agrega completaciones.
Iterables vacíos son válidos, pero las membresías siempre se validan globalmente.
Las funciones no modifican entradas ni mantienen estado de sesión.

Los cálculos usan aritmética numérica de Python, sin redondeo decimal adicional.
Un resultado no finito se rechaza. No se aplica tolerancia a fechas, intervalos,
identidades, duplicados ni al dominio de factores. Para comparar resultados
numéricos del fixture se usa `rel_tol=1e-12`, `abs_tol=1e-12`.

`AllocationError` hereda de `ValueError`; `.code` es estable. El rechazo es total:
no se devuelve una tupla parcial. Si hay varios errores, se informa el primero
según este orden: validación de cada dataclass al construirse; después, en
`assign_monthly`, fechas/duplicados de meses y membresías; en `allocate_monthly`,
unidad, membresías, tipos/duplicados de observaciones y finalmente vigencia y
cálculo en orden de salida. Entre errores de membresía se sigue el orden del
primer par encontrado en la entrada, y dentro del par se ordena por inicio.

| Código | Condición |
| --- | --- |
| `invalid_identity` | Identidad o unidad no es cadena no vacía |
| `invalid_date` | Fecha con hora, de tipo incorrecto o mes que no comienza el día 1 |
| `invalid_interval` | Fin igual o anterior al inicio |
| `invalid_number` | Tipo numérico no admitido, no finito, negativo o fracción fuera de `[0,1]` |
| `invalid_record` | Elemento de iterable de tipo distinto del dataclass esperado |
| `overlapping_membership` | Vigencias superpuestas del mismo par completación/patrón |
| `duplicate_month` | Mes solicitado repetido en `assign_monthly` |
| `duplicate_observation` | Más de una observación para la misma completación y mes |
| `missing_membership` | Observación sin membresía vigente al primer día |
| `nonfinite_result` | Resultado numérico no finito |

## Casos sintéticos y aceptación

[Fixture JSON interoperable](cases/pattern-allocation.json): volúmenes en m3,
completaciones C1–C4 y patrones A/B. Febrero bisiesto de C1 usa factor 0.6 y
pérdida 0.25 en A, aunque cambia el día 15: `100*0.6=60` de producción y
`200*0.6*(1-0.25)=90` de inyección. B recibe 40 y 40. Marzo usa el factor 0.2
y pérdida cero: A recibe 20 y 40. Los resultados esperados están escritos
explícitamente, junto con casos de cero, factores/pérdidas desconocidos y rechazos.

Las pruebas ejercitan ambos puntos de entrada, orden inverso, límites inclusivo y
exclusivo, intervalos abiertos y adyacentes, ausencia, conflicto global,
identidad por completación/patrón, factores no normalizados, duplicados,
booleanos, NaN, infinito y propagación de `None` incluso ante ceros.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
```

Para probar un wheel instalado, instalar en un venv nuevo, copiar `tests` y
`specs/cases` fuera del checkout y desde allí ejecutar:

```sh
/path/to/venv/bin/python -I -c 'import petro_methods._kernels.patterns.allocation as a; print(a.__file__)'
/path/to/venv/bin/python -I -m unittest discover -s tests -v
```

La evidencia de esta entrega se registra en el PR. La aceptación se limita a
estos casos sintéticos en Linux; no se verificaron Windows, macOS, datos reales
ni paridad con productos externos.
