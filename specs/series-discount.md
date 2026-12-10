# Descuento de flujos con tasa efectiva y período explícitos

## Alcance y trazabilidad

Implementación independiente de TODO.md línea 81 en la base
`aaf6e71455a3768a92cb11e83cc201fc4d083246`:
`- [ ] Descuento de flujos con período y tasa explícitos.`
Realiza aritmética sobre flujos sintéticos, con biblioteca estándar. No calcula
una decisión financiera, recomendación, tasa de retorno, ranking, impuestos,
inflación, total de cartera o tratamiento de riesgo. No modifica TODO ni módulos
compartidos. No presupone moneda, fechas ni tasa anual.

## API y ejemplo

```python
from petro_methods.series import CashFlow, discount_flows

result = discount_flows(
    [CashFlow(0, -100), CashFlow(1, 110), CashFlow(2, 121),
     CashFlow(3, None), CashFlow(4, 0)],
    effective_rate=0.1, period_unit='synthetic-period', value_unit='synthetic-currency',
)
assert result.period_unit == 'synthetic-period'
assert abs(result.flows[1].present_value - 100) < 1e-12
assert abs(result.flows[2].present_value - 100) < 1e-12
assert result.flows[0].present_value == -100
assert result.flows[3].present_value is None
assert result.flows[4].present_value == 0
```

`discount_flows(flows, *, effective_rate, period_unit, value_unit)` recibe un iterable
finito de `CashFlow(time, amount)` y devuelve `DiscountedSeries` inmutable.
Todos los argumentos de tasa, período y unidad son explícitos, sin valores por
defecto. No se aceptan pares sin tipo CashFlow como sustitutos implícitos.

- `effective_rate`: int/float Python finito, estrictamente mayor que -1. Es una
  **fracción efectiva por un período**, no nominal, continua ni porcentaje.
  0.1 significa 10% por período; 10 significa 1000%, y es válido. No se divide
  silenciosamente por 100 ni se convierte una tasa anual a mensual. Se permiten
  tasas negativas en (-1,0), además de cero y positivas; r=-1 queda fuera.
- `period_unit`: etiqueta str Python no vacía ni solo espacios, conservada exactamente.
  Identifica el período de la tasa y de time. No hay calendario ni interpretación
  especial de month/year: cambiar solo la etiqueta no cambia los números.
- `value_unit`: etiqueta str Python no vacía ni solo espacios, conservada exacta.
  Identifica la unidad común de todos los flujos, por ejemplo una moneda
  sintética. No se hace conversión ni validación dimensional automática.
- `time`: int/float Python finito no negativo. Es el número explícito de períodos
  desde el origen de valoración t=0, incluido cero y tiempos fraccionarios.
  No es índice de fila, datetime.date, timestamp ni duración inferida de una fecha.
- `amount`: int/float Python finito o None. Se permiten flujos negativos y cero.
  None es flujo desconocido y produce valor presente None. Nunca se interpreta
  como cero. Todos los números excluyen bool, subtipos y enteros fuera de float.

El cliente declara una base temporal y una unidad comparables. Para una tasa
anual efectiva y flujos mensuales debe suministrar tiempos en fracciones del año
que haya definido, o convertir explícitamente a otra tasa efectiva equivalente
fuera de esta función. No se deduce una regla de conteo de días ni se convierte
una fecha usando 30/360, días naturales u otra convención implícita.

## Fórmula, orden y resultados

Con tasa constante r y tiempo t:

`PV = amount / (1+r)**t = amount * exp(-t * log1p(r))`.

El valor presente tiene la misma unidad que amount y se refiere al origen t=0.
Se conserva el signo del flujo. A tiempo cero, tasa cero o flujo cero, se devuelve
el amount validado sin cambios aritméticos; se conserva incluso el signo de -0.0.
Un null conserva amount=None y present_value=None, pero su time se valida igual.

No se ordena ni agrupa: `flows` de salida es una tupla en el orden de entrada de
`DiscountedFlow(time, amount, present_value)`. Tiempos repetidos son flujos
separados válidos, no duplicados ambiguos que deban eliminarse. Un hueco temporal
no crea una fila. Entrada vacía devuelve flows=(), con metadatos validados.
`DiscountedSeries` conserva effective_rate (float), period_unit y value_unit. Los
constructores dataclass son contenedores; discount_flows valida la entrada.

No se modifica la lista ni los flujos de entrada. Un fallo impide devolver salida
parcial. Iteradores rotos y argumentos no iterables conservan su error Python.

## Precisión y límites

Para amount no nulo y r,t distintos de cero se evalúa la magnitud final como
`exp(log(abs(amount)) - t*log1p(r))` y se restituye el signo. Esto evita exigir que
un factor de descuento aislado sea representable: por ejemplo, 1e300 con r=1e200
y t=2 da aproximadamente 1e-100, aunque el factor aislado sea del orden de 1e-400.
También permite un factor aislado muy grande multiplicado por un flujo pequeño.
`log1p` conserva tasas pequeñas que se perderían al calcular primero 1+r.

Se usan float binarios y funciones matemáticas de la plataforma; no es aritmética
decimal exacta. Se permiten redondeo y subnormales representables. Si el valor
presente de un flujo no nulo se desborda o se redondea a cero, se rechaza con
result_out_of_range, en lugar de inventar un cero. Ningún respaldo ajusta la tasa,
el tiempo o la cantidad para evitar el fallo. Cero y None no necesitan evaluar
un factor potencialmente desbordado, aunque la tasa y el tiempo deben ser válidos.

## Rechazos

| SeriesError (mensaje estable) | Condición |
| --- | --- |
| invalid_period | Etiqueta de período inválida |
| invalid_unit | Etiqueta de unidad inválida |
| invalid_rate | Tasa no finita, tipo inválido o r <= -1 |
| invalid_flow | Fila no es CashFlow |
| invalid_time | Tiempo no finito, negativo o tipo inválido (incluida fecha) |
| invalid_amount | Cantidad no finita o tipo inválido |
| result_out_of_range | Valor presente no finito o no nulo que se redondea a cero |

Validación en orden: period_unit, value_unit, effective_rate; luego cada fila por
orden de entrada: tipo, tiempo, cantidad, resultado. NaN e infinitos no equivalen
a null. No hay coerción de porcentajes/cadenas numéricas ni fechas.

## Casos manuales e invariancias

[cases/series-discount.json](cases/series-discount.json) contiene solo entradas y
expectativas nuevas sintéticas: 110/1.1=100; 121/1.1²=100; signo negativo;
20/√4=10 para r=3 y t=0.5; tasa -0.5 con 5/0.5=10; tasa cero; null y cero.
Las expectativas no se generan mediante el método probado.

`tests/test_series_discount.py` comprueba el fixture por API pública con tolerancia
absoluta 1e-12, linealidad de los importes, cambio explícito equivalente de período
(21% anual en t=1 y 10% semestral en t=2), conservación por permutación y ausencia
de mutación. También prueba r=10 sin reinterpretación porcentual, tiempos
repetidos/fraccionarios, signos, null, cero, r=-1, tipos, fechas rechazadas,
subnormales, tasas pequeñas y extremos cuyo producto final sí es representable.
Los casos extremos tienen tolerancia relativa 2e-12 y no afirman precisión
financiera decimal. El caso r=1e-16,t=1e16 contrasta con exp(-1) a 1e-15 absoluto.

El PR registra SHA exacto, SHA256 de wheel y suite completa con API instalada en
venv limpio, Python -I fuera del checkout. No se verifican otras versiones de
Python/plataformas ni equivalencia con software externo. Sin nuevas dependencias.
