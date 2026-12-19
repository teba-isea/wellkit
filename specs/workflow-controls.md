# Controles de flujos de ingeniería · v2

El [catálogo](catalog.toml) identifica los contratos vigentes. El [evaluador](../evaluation/evaluate.py) y las pruebas comprueban la API instalada. Los datos son sintéticos. Las relaciones de conservación y aritmética de calendario se derivan aquí. No se infieren reservas ni incertidumbre de campo.

## Producción por fecha de corte

Para [Arps mensual](arps-monthly.md) se ajustan únicamente meses completos dentro de [inicio, día posterior al corte). El corte es fin de mes. La fila inicial tiene volumen cero y el horizonte cuenta meses posteriores. El origen del ajuste puede preceder al corte. La integral de 10 bbl/d durante enero, febrero y marzo de 2024 produce 310, 290 y 310 bbl. La proyección resulta en 300 y 310 bbl en abril y mayo. La observación de abril debe quedar fuera del ajuste. Para b=1 la integral entre a y b días de 100/(1+0,01t) es 10000 ln((100+b)/(100+a)). [Derivación de Arps](arps-general.md) · [Pruebas](../tests/test_production.py)

El evaluador también compara ajuste y persistencia con los mismos volúmenes
sintéticos de junio y julio, 650 y 730 bbl. Con 310, 620 y 930 bbl en enero,
marzo y mayo (31 días cada uno), el mejor ajuste no creciente por mínimos
cuadrados es constante, 20 bbl/d. La persistencia prolonga 30 bbl/d, la media
del último mes observado. Aplicar los días del calendario da (600, 620) y
(900, 930) bbl, respectivamente. El WAPE, suma de errores absolutos dividida
por el volumen observado total, da 160/1380 y 450/1380. Sustituir el primer
volumen por cero debe dar `measured_zero`, para una proporción de rechazos
de 1/2 en los dos historiales. Estas métricas solo describen los casos
sintéticos del evaluador.

## Cohortes mensuales

La [alineación](typewell-alignment.md) se aplica a volúmenes de meses completos antes de construir la serie de [percentiles](typewell-statistics.md). El ancla se calcula sobre las observaciones suministradas. Para una evaluación retrospectiva se recorta el histórico de cada pozo al corte antes de buscar su pico. La cohorte y el criterio para incluir pozos corresponden al investigador.

Para un volumen V en un mes de d días y un mes destino de D días, conservar volumen da V y conservar tasa calendario da V×D/d. Esta segunda expresión se obtiene de exigir que la tasa media sea la misma en ambos meses. No se infieren días activos. Se conservan los huecos y los ceros. Las filas se vuelven a fechar al [proyectar la mediana](typewell-forecast.md) con el mismo mes base. Con tasas 8, 10 y 12 bbl/d, mover enero-marzo de 2024 a febrero-abril da medianas 290, 310 y 300 bbl al preservar tasa. El pronóstico de mayo es 310 bbl. La mediana mensual describe el grupo observado, sin cuantificar por sí sola la incertidumbre de un pozo futuro.

## Conciliación por completación y mes

Sean P e I los volúmenes brutos, f los factores y L las pérdidas por patrón. Se conserva [la regla de asignación](pattern-allocation.md). Por definición, el residual de producción es P−Σ(Pf) y el de inyección es I−Σ(If), antes de pérdidas. Se evalúa V×(1−Σf) sumando primero los factores con `fsum` para evitar un falso residual por redondeo de productos individuales cuando la suma vale uno. El balance de inyección se reconstruye sumando residual, pérdidas Σ(IfL) e inyección neta Σ(If(1−L)). Un residual negativo cuantifica solapamiento. Cada resultado que depende de un factor desconocido queda indeterminado. La pérdida desconocida deja calculable la participación bruta.

Con P=100, I=200 m³ y dos factores de 0,8, los residuales son −60 y −120 m³. Con pérdidas del 10 % en ambos patrones, la pérdida asignada suma 32 m³. Con factores 0,25 y 0,75, el neto es 180 m³. [Pruebas de conciliación y calendario](../tests/test_workflows.py)

## Controles independientes sobre la instalación

| Control | Expectativa y condiciones |
| --- | --- |
| [Balance cerrado](pvt-pss-material-balance.md) | De S dp/dt = −J(p−pwf) se deduce que cada (S/J) ln 2 segundos se reduce a la mitad el diferencial. Con S=10⁻⁵ m³/Pa y diferencial inicial 10 MPa, los acumulados a 0, 1, 2 y 4 semividas son 0, 50, 75 y 93,75 m³ de yacimiento. |
| [Gas](pvt-gas-explicit-z.md) | A cantidad fija, pV=ZnRT proporciona Bg=(Z/Zsc)(T/Tsc)(psc/p). Se suministra Z y se comparan volúmenes en pies cúbicos con presiones y temperaturas absolutas. |
| [IDW](grid-idw.md) | Valores 0 y 9 a distancias 1 y 2ᵏ, exponente n/k. El promedio ponderado es 9/(1+2ⁿ). El racional exacto permite detectar el redondeo a enteros, medios y cuartos mediante k=2,4,8. |
| [Integración espacial](grid-coverage-integral.md) | Un espesor constante de 8 m sobre 0,75 m² aporta 6 m³ de roca. Se desconoce la otra mitad del área solicitada. |
| [Tránsito radial](pattern-travel-time.md) | Un anillo entre 1 y 5 m, espesor 6 m y porosidad 0,25 contiene 36π m³ de poro. Dividir por 12π m³/d da 3 días bajo flujo uniforme en ángulo, monofásico e incompresible. |

La tolerancia relativa 10⁻¹² con piso absoluto cero es una decisión de verificación numérica para estos casos regulares en binary64. Es un margen mayor que el redondeo de las pocas operaciones de las referencias y permite diferencias entre plataformas. No representa una cota general de los algoritmos. Los ceros de referencia requieren cero exacto. Un cambio de criterio exige volver a medir con el protocolo revisado.
