# Escalado y conversión multiplicativa declarada de series

## Alcance y trazabilidad

Implementación independiente de TODO.md línea 66 en la base
`aaf6e71455a3768a92cb11e83cc201fc4d083246`:
`- [ ] Escalado y conversión de unidades de series con factores explícitos.`
Solo biblioteca estándar, casos sintéticos y números resueltos por el cliente.
No modifica el inventario ni otros módulos. No construye un registro universal,
no infiere dimensiones ni obtiene factores desde nombres de unidades.

Conversión admitida: destino = fuente × factor positivo declarado. No admite
traslaciones ni fórmulas afines/no lineales. Una conversión como Celsius a
Fahrenheit, que requiere desplazamiento, está fuera del contrato; no se debe
representar con un multiplicador. Tampoco se asumen duración de meses, densidad,
condiciones de referencia, moneda, tasa/volumen o factores dependientes del dato.
Es responsabilidad del cliente declarar magnitudes comparables y un factor
multiplicativo correcto. Las etiquetas son opacas: su validación sintáctica no
certifica la validez física del factor. El paquete no contiene listas implícitas
de alias ni un catálogo de unidades de temperatura.

## API y ejemplo

```python
from petro_methods._kernels.series.scaling import UnitConversion, convert_series, scale_series

conversion = UnitConversion(source_unit='L', target_unit='m3', factor=0.001)
converted = convert_series([1000, None, 0, -2500], source_unit='L', conversion=conversion)
assert converted.unit == 'm3'
assert converted.values == (1, None, 0, -2.5)
scaled = scale_series(converted.values, factor=-2, unit=converted.unit)
assert scaled.unit == 'm3'
assert scaled.values == (-2, None, 0, 5)
```

`UnitConversion(source_unit, target_unit, factor)` es un contenedor inmutable
validado al construir. Las etiquetas deben ser str Python no vacías ni solo
espacios. Se conservan exactamente, con mayúsculas, espacios y símbolos; no se
recortan ni resuelven alias. `factor` debe ser int/float Python finito y positivo,
excluidos bool y subtipos numéricos. Se guarda como float. Su dimensión declarada
es unidad_destino / unidad_fuente. No hay factor implícito ni inversión automática.

`convert_series(values, *, source_unit, conversion)` exige que source_unit
coincida **exactamente** con conversion.source_unit y que conversion sea
UnitConversion. Multiplica cada valor disponible por conversion.factor y devuelve
`ScaledSeries(values, unit=conversion.target_unit)`. Una fuente mal etiquetada
falla antes de consumir la serie. Para invertir, el cliente declara otro objeto
con etiquetas intercambiadas y factor recíproco válido; no se infiere ese contrato.

`scale_series(values, *, factor, unit)` aplica un factor **adimensional** finito.
Admite positivo, negativo o cero y conserva unit. El escalado por cero es una
operación explícita: valores conocidos pasan a cero, pero null sigue null.

En ambas funciones `values` es un iterable finito, posiblemente vacío, de None
o int/float Python finitos (excluidos bool y subtipos). Se aceptan negativos y
cero. Se convierten a float y se conserva el orden sin ordenar, agrupar, rellenar
ni inventar una clave/fecha. Un valor None produce None, aunque el factor sea
cero. El consumidor conserva sus claves y asocia las salidas por posición; no se
cambian filas ni se comprimen huecos. Entrada vacía devuelve values=().

## Resultados y dominio numérico

`ScaledSeries(values, unit)` es inmutable y values es una tupla. No se modifica
el iterable de entrada. Sus constructores son contenedores de salida; las
funciones validan valores y metadatos. Los cálculos usan float binaria. Se permiten
redondeo y resultados subnormales representables. Un resultado infinito o el
subdesbordamiento de un producto no nulo hasta cero falla con
result_out_of_range: no se convierte silenciosamente en una observación cero.
Un factor explícitamente cero sí puede producir cero. Ningún resultado parcial
se devuelve al fallar una fila. Iteradores que fallen conservan su excepción.

| SeriesError (mensaje estable) | Condición |
| --- | --- |
| invalid_unit | Etiqueta inválida |
| invalid_number | Tipo numérico inválido, no finito o entero fuera de float |
| invalid_conversion_factor | Factor de conversión no positivo |
| invalid_conversion | Objeto de conversión incorrecto |
| source_unit_mismatch | Fuente distinta de la etiqueta declarada |
| result_out_of_range | Producto no finito o no nulo que se redondea a cero |

Orden de validación: UnitConversion valida etiquetas y después factor;
scale_series valida unit y factor antes de valores; convert_series valida fuente,
tipo de conversión y coincidencia antes de valores. No se normalizan errores
producidos por el propio iterable. No se aceptan cadenas numéricas, Decimal,
booleanos, NaN o infinitos.

## Casos portables y aceptación

[cases/series-scaling.json](cases/series-scaling.json) contiene casos nuevos y
resultados manuales: 1000 L×0.001=1 m3; -2500 L×0.001=-2.5 m3; identidad;
escalado negativo y escalado explícito por cero con null conservado. No usa un
registro externo ni datos del proveedor.

`tests/test_series_scaling.py` consume el fixture y verifica API pública,
inversión de un factor binario exacto, composición, linealidad, etiquetas exactas,
no mutación, inmutabilidad, entrada vacía, cero, null, negativos, tipos, límites,
subnormales y rechazos de desbordamiento/subdesbordamiento total. La igualdad
exacta se usa en casos binarios exactos; el producto 1e308×1e-308 se compara con
1 a tolerancia absoluta 1e-15. No se afirma que toda conversión física o
composición de factores decimales produzca igualdad exacta.

El PR registra el SHA probado, SHA256 de wheel, suite completa y ejemplos
instalados en un entorno limpio usando Python -I fuera del checkout. Sin nuevas
dependencias. No se verifican otras versiones/plataformas ni paridad externa.
