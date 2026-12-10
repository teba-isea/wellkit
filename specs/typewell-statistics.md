# Percentiles mensuales y distribuciones acumuladas

## Alcance y trazabilidad

Contrato independiente con biblioteca estándar, Python >=3.11 y datos sintéticos.
Cubre exactamente estas líneas de TODO.md en la base
`a6affe531f71fd3a757565239584450951bf7ed6` (sin modificar ese archivo):

- 24: `- [ ] Percentiles mensuales de excedencia P10/P50/P90 con cobertura mínima.`
- 25: `- [ ] Distribución acumulada empírica de una muestra.`
- 26: `- [ ] Ajuste normal de la distribución acumulada.`

No implementa relleno, pronóstico P50, inferencia de identidades, selección del
ancla, conversión de unidades ni paridad con software de proveedores. Las demás
capacidades permanecen abiertas. No usa código/datos del proveedor ni herramientas
legacy. No añade dependencias. La cobertura mínima aquí es un conteo absoluto,
no porcentaje de una población inferida.

## API pública y unidades

```python
from petro_methods.typewell import (
    OffsetValue, monthly_percentiles, empirical_cdf, fit_normal_cdf,
)

rows = [OffsetValue(c, 0, v) for c, v in zip('ABC', [10, 20, 30])]
result, = monthly_percentiles(rows, min_count=3)
assert (result.p10, result.p50, result.p90) == (28, 20, 12)
assert empirical_cdf([10, 20, 20, 30]).cdf(20) == 0.75
assert fit_normal_cdf([-1, 1]).cdf(0) == 0.5
```

`OffsetValue(completion_id, offset_months, value)` representa una única observación
por completación y mes. ID: cadena no vacía ni de solo espacios, preservada
exactamente y sensible a mayúsculas. `offset_months`: entero Python (no bool), índice
mensual relativo a un ancla explícita resuelta por el cliente; se admiten índices
negativos y huecos. No representa días ni una fecha calendario sin resolver.
`value`: int/float Python (no bool ni subtipos) o None. Valores finitos mensuales
deben ser no negativos. Cero es medido. None, NaN y ambos infinitos se excluyen.
Enteros fuera del dominio float, cadenas y otros objetos se rechazan.

Todas las filas deben representar una misma magnitud y unidad comparable, por
ejemplo m³/mes; no hay comprobación dimensional. Percentiles conservan esa unidad.
Si el cliente elige valores normalizados, conservan unidad del valor / unidad
del factor. Ejemplo de integración con #6 únicamente mediante su API pública:

```python
from datetime import date
from petro_methods.typewell import FirstValid, MonthlyValue, OffsetValue, align, monthly_percentiles

aligned = align([MonthlyValue('A', date(2024, 1, 1), 20)], FirstValid(), factors={'A': 2})
rows = [OffsetValue(r.completion_id, r.offset_months, r.normalized_value)
        for r in aligned]
assert monthly_percentiles(rows, min_count=1)[0].p50 == 10
```

Los modelos de muestra aceptan también valores finitos negativos. El cliente
suministra una muestra de una única magnitud/unidad. CDF devuelve probabilidad
adimensional; consulta x, media y sigma usan la unidad de la muestra. Para ambos
modelos se excluyen None/NaN/infinitos, manteniendo cero. Una muestra sin finitos
falla. Cada ocurrencia finita pesa lo mismo, incluidos empates. Las consultas
aceptan int/float, incluidos ±infinito (CDF 0/1); rechazan NaN, bool y otros tipos.

## Reglas matemáticas y salidas

`monthly_percentiles(observations, *, min_count)` consume un iterable finito
no vacío de OffsetValue. `min_count` es entero positivo, no bool.
Rechaza todos los pares ID/mes duplicados, incluso null, para evitar sobrepeso.
Devuelve tupla ordenada por mes de `MonthlyPercentiles(offset_months, count, p10, p50,
p90)`, inmutables. `count` cuenta solo valores finitos de completaciones distintas.
Un mes presente solo con filas excluidas tiene count=0. Si count < min_count,
los tres percentiles son None. No se omite ese mes ni se sustituye por cero.
Un mes sin ninguna fila permanece ausente. No se inventan completaciones.
El conteo no tiene denominador de cohorte ni fracción implícita.

Con n valores ordenados x[0]…x[n−1], para probabilidad de **no excedencia** p:
h=(n−1)p, i=floor(h), w=h−i y Q(p)=(1−w)x[i]+w*x[i+1]. Si w=0 se devuelve
x[i] sin acceder a i+1. Las salidas de **excedencia** son P10=Q(0.9), P50=Q(0.5),
P90=Q(0.1); por tanto P10 ≥ P50 ≥ P90. Para [10,20,30], h=1.8,1,0.2 y
resultados 28,20,12. Para n=1 las tres salidas coinciden. Son cuantiles
interpolados, no garantías de frecuencia exacta en una muestra discreta.

`empirical_cdf(values)` devuelve `EmpiricalCDF(sample)` con muestra finita
ordenada e inmutable. Su método `.cdf(x)` evalúa F_n(x)=#{X_i≤x}/n; conserva
multiplicidad y es continuo por la derecha. No interpola entre observaciones.
Para [10,20,20,30], F(19)=1/4 y F(20)=3/4; debajo del mínimo vale cero y desde
el máximo vale uno. Una muestra constante define un salto unitario válido.

`fit_normal_cdf(values)` devuelve `NormalCDF(count, mean, sigma)`. Es una
**CDF normal estimada**, distinta de la CDF empírica. Usa media aritmética y
sigma=sqrt(Σ(X_i−media)²/n), dispersión poblacional MLE (ddof=0), no corrección
muestral con n−1. `.cdf(x)` evalúa Φ((x−media)/sigma), con
Φ(z)=(1+erf(z/√2))/2. Dominio: muestra finita no vacía con sigma representable,
finita y estrictamente positiva. Una muestra constante, incluido n=1, falla
con `zero_variance`; no se inventa epsilon ni se presenta una masa puntual como
una normal de dispersión positiva. Si el redondeo hace sigma cero también falla.
No estima calidad del ajuste, incertidumbre, normalidad ni validez del modelo.

Los objetos resultado se construyen mediante las funciones; sus constructores
dataclass son contenedores y no validan parámetros manuales. No se mutan entradas.
La aritmética es float binaria; se admiten redondeo y subdesbordamiento normales.
La interpolación usa suma convexa y la CDF estandarización que evita desbordar
la resta de extremos opuestos o el producto sigma*√2. Muestras permutadas dan
resultados idénticos porque se ordenan antes de calcular.

## Errores

`StatisticsError(ValueError)` expone `.code` estable. Texto informativo.
Se valida min_count, después cada fila (tipo, ID, mes, duplicado, valor), después
vacío y resultados por mes. Para muestras: cada valor, vacío y ajuste. No se
devuelven resultados parciales. Un iterable roto o no iterable conserva su error
Python original; no hay coerción de cadenas ni recuperación silenciosa de tipos.

| Código | Condición |
| --- | --- |
| invalid_min_count | Umbral distinto de entero positivo |
| invalid_observation | Fila no es OffsetValue |
| invalid_completion | ID inválido |
| invalid_month | Índice mensual no entero o bool |
| duplicate_month | ID/mes repetido, incluso si falta valor |
| invalid_value | Tipo inválido, entero no representable o mensual finito negativo |
| empty_input | Ninguna fila mensual |
| empty_sample | Ningún valor finito en la muestra |
| invalid_query | Consulta inválida, NaN o entero no representable |
| zero_variance | Dispersión estimada igual a cero en float |
| fit_domain | Parámetros estimados fuera del dominio float finito |

## Evidencia y límites

[cases/typewell-statistics.json](cases/typewell-statistics.json) contiene unidades,
entradas y salidas constantes nuevas. Los percentiles se calculan por los pesos
anteriores; la CDF empírica por conteo. Para [-1,1], media=0, sigma=1 exactamente;
Φ(0)=1/2 y los valores redondeados Φ(±1) se fijan en el fixture, con tolerancia
absoluta 2e−15. No se generan expectativas llamando a la implementación probada.
Las definiciones matemáticas anteriores son decisiones explícitas de este
contrato, no atribuciones a ningún proveedor.

`tests/test_typewell_statistics.py` consume el fixture y comprueba la API pública,
alineación #6, permutaciones, inmutabilidad, límites de cobertura, null, meses
ausentes, cero, duplicados, empates, dominio de tipos, varianza cero, infinitos
y escalas extremas. Comandos desde el checkout:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
git diff --check
python -m pip wheel --no-deps --no-build-isolation --wheel-dir /tmp/typewell-wheel .
```

El PR registra SHA base/final, wheel y prueba instalada en un venv limpio con
`python -I` desde fuera del checkout. No se cotejó contra software/datos de
proveedor, ni se verificaron otros sistemas operativos o versiones de Python.
