# decline-classic-rate-cumulative

## Estado: casilla parcial

Núcleo independiente para ajustar pares explícitos **tasa instantánea bbl/d frente a acumulado bbl**, con origen acumulado suministrado. Contrato `decline-classic-rate-cumulative/v1`: exponencial `b=0` y un único hiperbólico fijo `b=1/2`, mediante objetivos linealizados explícitos. Sin selección automática de familia, ajuste libre de b, restricciones activas de usuario, score heredado, armónico b=1 ni salida indefinida. No ajusta tiempo, tasa mensual media ni volúmenes mensuales.

Base `0182e4bc9f5257a1ce48da000a2f7710aadec1ee`. Solo se cubre **parcialmente** esta línea exacta, conservada sin editar:

```text
TODO.md:12: - [ ] Ajuste clásico tasa–acumulado en los casos definidos y cotejados.
```

La casilla debe permanecer abierta: se comprueban estos dos casos matemáticos sintéticos y sus rechazos, sin afirmar paridad del conjunto histórico. Ajuste tasa–tiempo y anclaje pertenecen a trabajos separados; no se modifican sus módulos ni archivos comunes. Sin nuevas dependencias ni material externo ejecutable o incorporado al paquete.

## Evidencia descriptiva y fuente primaria

Se consultó exclusivamente el archivo solicitado de la evidencia de recuperación: [final-ratecum-proof.json al SHA 47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/dca-schedule-closure/docs/final-ratecum-proof.json). Declara 197 casos lógicos y excluye explícitamente dos salidas indefinidas de b=1 (casos 179 y 180). Es un resumen de comprobaciones; no contiene pares de entrada, objetivos completos ni restricciones suficientes para convertirlo en un oráculo de ajuste. No se ejecutó ni se importó material de ese repositorio, ni se consultaron sus implementaciones. Ningún dato numérico de esa evidencia se usa como expectativa en fixtures.

Fuente primaria: J. J. Arps, [Analysis of Decline Curves, Transactions of the AIME 160, 228–247 (1945), DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G). Se consultó el texto original en una [reproducción pública OCR](https://www.docsity.com/en/docs/analysis-of-decline-curves/8743316/), sección Rate-cumulative Relationship, ecuación 4 y discusión de relaciones hiperbólicas. La descarga directa del PDF editorial no fue accesible mediante la herramienta. La relación exponencial tasa–acumulado se deriva abajo; no se trasladan tablas, ejemplos ni algoritmos de ajuste del artículo. El objetivo OLS y las restricciones de aceptación son decisiones explícitas de este contrato, no atribuciones de comportamiento a otra herramienta.

## Derivación y significado de parámetros

Partir de la familia empírica de Arps con tasa inicial q0, declinación nominal inicial D0 y exponente fijo b:

```text
q(t) = q0*exp(-D0*t)                         b=0
q(t) = q0*(1+b*D0*t)^(-1/b)                 b>0
dN/dt = q(t)
```

Usando `dq/dN=(dq/dt)/q` se obtiene `dq/dN=-D0*(q/q0)^b`. Para b<1:

```text
q(N)^(1-b) = A - B*(N-N0)
A = q0^(1-b)
B = (1-b)*D0/q0^b
```

N0 es el origen acumulado suministrado. q0 es la tasa del modelo en ese origen, **no una observación forzada ni una fecha**. D0 es declinación nominal instantánea por día, no porcentaje efectivo mensual/anual.

Casos implementados:

- b=0: `q(N)=A-B*(N-N0)`, q0=A, D0=B. Se minimiza SSE **en tasa**, no log(tasa).
- b=1/2: `sqrt(q(N))=A-B*(N-N0)`, q0=A², D0=2*A*B. Se minimiza SSE **en raíz de tasa**, que difiere de minimizar SSE en tasa. No se etiqueta como mínimo no lineal en tasa.

Dominio de parámetros aceptados: q0>0, D0>=0, b exactamente 0 o 1/2, todos finitos. Con D0>0 el dominio físico de tasas positivas es `N0 <= N < N0 + q0/((1-b)*D0)`; con D0=0 es tasa constante para N>=N0. No se evalúa más allá ni se permite que el cuadrado de una raíz lineal negativa produzca una subida artificial. Este módulo devuelve solo el ajuste de los pares suministrados, sin generar un pronóstico ni declarar reservas.

## API, pares, origen y unidades

```python
from petro_methods.decline.classic_rate_cumulative import (
    RateCumulativeError, fit_rate_cumulative,
)

result = fit_rate_cumulative(
    [
        {"cumulative_bbl": 1000, "rate_bbl_day": 100},
        {"cumulative_bbl": 2000, "rate_bbl_day": 90},
    ],
    cumulative_origin_bbl=1000,
    rate_unit="bbl/d", cumulative_unit="bbl", fixed_b=0,
)
# q0_bbl_day=100, decline_per_day=0.01, b=0
```

`pairs` debe ser una lista de 2..1024 diccionarios con exactamente los campos `cumulative_bbl` y `rate_bbl_day`. Números Python `int`/`float` finitos interpretados como binary64; booleanos, strings numéricos y `None` se rechazan. Todas las tasas deben ser estrictamente positivas. Un cero observado no se transforma en ausencia ni se elimina: queda fuera del dominio reducido de este ajuste positivo y se rechaza. No hay selección de puntos ni filtrado implícitos.

Los acumulados deben ser estrictamente crecientes en el orden suministrado. No se ordenan ni promedian duplicados; acumulados todos iguales son degeneración explícita, otros duplicados o inversiones se rechazan. N0 debe ser finito, >=0 y <=cada acumulado. No se infiere automáticamente del primer punto ni se ajusta como parámetro adicional. Cambiar N0 cambia el significado de q0 y, para b=1/2, de D0; no equivale a desplazar una fecha.

`rate_unit` debe ser literalmente `bbl/d` y `cumulative_unit` literalmente `bbl`; no se convierten unidades. Los acumulados no son índices de tiempo. Las tasas no son volúmenes de un mes ni medias calculadas de ese volumen. La API no puede detectar valores numéricos mal etiquetados: suministrar verdaderas tasas instantáneas es responsabilidad del llamador.

## Objetivo, solución y restricciones reproducibles

Para x_i=N_i-N0 y y_i=q_i o sqrt(q_i), minimizar sin ponderación:

```text
S(A,B) = sum((y_i - (A-B*x_i))²)
mx = mean(x), my = mean(y)
Sxx = sum((x_i-mx)²)
B = -sum((x_i-mx)*(y_i-my))/Sxx
A = my+B*mx
```

Hay dos parámetros libres A/B; b y N0 son fijos. No se impone pasar por la primera observación. Tasas individuales pueden no ser monótonas por ruido, siempre que el ajuste aceptado sea físicamente decreciente o constante.

Se calcula el mínimo OLS **no restringido** y se acepta solo si B>=0, A>0 y todos los valores linealizados ajustados son >0. B<0 produce `NON_DECLINING_FIT`; una recta que cruza cero dentro de las observaciones produce `NON_POSITIVE_FIT`. No se proyecta al borde D0=0, no se aplica límite artificial de D0 y no se recortan predicciones. Por tanto este núcleo no resuelve una optimización con restricciones activas cuando el mínimo libre es no físico: esos casos permanecen fuera del alcance, con rechazo explícito. Datos constantes positivos dan D0=0 válido; no permiten identificar b y este permanece como elección suministrada.

La regresión utiliza racionales exactos de los números binary64 con `Fraction`, restando el origen y centrando exactamente antes de sumas y productos. Esto evita cancelación de acumulados grandes y cuadrados intermedios desbordados en las ecuaciones normales. Para b=1/2, `math.sqrt(q_i)` se redondea primero a binary64; OLS es exacto sobre esas raíces ya redondeadas. La reconstrucción racional al cuadrado puede diferir por redondeo del q original incluso para tasa constante no cuadrada; el SSE en tasa lo refleja.

Solo se convierten a float los números de salida. Un resultado no finito se rechaza con `NON_FINITE_RESULT`; un número exacto no cero que redondearía a cero se rechaza con `UNREPRESENTABLE_RESULT`, también en parámetros, residuos o diagnósticos. No se convierte una declinación positiva subdesbordada en tasa constante ni un error en cero aparente. Esto es conservador y puede rechazar datos físicamente válidos cuyos diagnósticos no caben en binary64. La fiabilidad se refiere a las entradas binary64, sin recuperar precisión de medición ni prometer exactitud real de raíces irracionales.

## Salida y diagnósticos

Se devuelve un diccionario nuevo con exactamente:

- `cumulative_origin_bbl`, `q0_bbl_day`, `decline_per_day`, `b`.
- `objective`: `unweighted_rate_sse` o `unweighted_sqrt_rate_sse`.
- `objective_value`, `objective_unit`: `(bbl/d)^2` para b=0; `bbl/d` para b=1/2.
- `rate_sse`, `rate_sse_unit: "(bbl/d)^2"`: diagnóstico en tasa original para ambos modelos, distinto del objetivo con b=1/2.
- `fitted_rates_bbl_day`, `residuals_bbl_day`: listas en el orden de entrada; residuo definido como observado menos ajustado.
- `n_observations`, `rate_unit: "bbl/d"`, `cumulative_unit: "bbl"`.

SSEs y residuos se calculan sobre los valores ajustados racionales antes del redondeo de salida. Los parámetros devueltos también están redondeados; recalcular a partir de ellos no promete igualdad bit a bit de las listas. Las expectativas sintéticas se comprueban con tolerancia relativa explícita. No se devuelve R², score heredado, incertidumbre ni etiqueta de mejor modelo. No se modifican entradas ni se comparten listas con ellas.

## Orden de validación y códigos

Primero etiquetas de unidades; tipo/finitud de origen y b; rango de origen y b soportado; estructura/límite de pares; todos sus tipos/números en orden acumulado y tasa; dominio positivo y origen; degeneración; orden acumulado; OLS y restricciones físicas; conversión de salida. Una entrada inválida no se oculta detrás de degeneración o filtrado.

| Código | Condición |
| --- | --- |
| `UNIT_MISMATCH` | Etiquetas distintas de las dos unidades literales admitidas. |
| `INVALID_INPUT` | Tipo numérico no admitido, incluido bool/null/string. |
| `NON_FINITE_INPUT` | Número no finito o fuera de rango binary64. |
| `INVALID_ORIGIN` | Origen acumulado negativo. |
| `UNSUPPORTED_B` | b distinto de 0 o 1/2, incluido 1. |
| `INVALID_PAIRS` | Estructura/campos/cantidad inválidos. |
| `INVALID_DOMAIN` | Acumulado anterior al origen o tasa <=0. |
| `DEGENERATE_FIT` | Todos los acumulados coinciden; sin pendiente identificable. |
| `INVALID_CUMULATIVE_ORDER` | Duplicados restantes o acumulados no crecientes. |
| `NON_DECLINING_FIT` | B<0, pendiente de tasa creciente. |
| `NON_POSITIVE_FIT` | Intercepto o valor linealizado ajustado no positivo. |
| `NON_FINITE_RESULT` | Parámetro/diagnóstico/salida fuera del rango finito. |
| `UNREPRESENTABLE_RESULT` | Salida exacta no cero que redondearía a cero. |

Errores de clase propia `RateCumulativeError(ValueError)` con atributo estable `code`. La entrada pública está solo en `petro_methods.decline.classic_rate_cumulative`; no modifica módulos o exportaciones anteriores.

## Casos sintéticos independientes y aceptación

[Fixture](cases/decline-classic-rate-cumulative.json): 18 casos nuevos, `contract`, `scope` parcial, `cases`, cada uno con `id`, `input` y `expected: {result: ...}` o `{error: ...}`. Todos los valores esperados son constantes analíticas independientes; no se usan resultados de recuperación.

Referencias: exponencial exacto de dos/tres puntos, origen acumulado explícito, OLS ruidoso con q0=31/3, D0=2, SSE=2/3; datos no monótonos; constante; b=1/2 exacto (q0=100,D0=.02) y ruidoso con raíces 10,8,7, q0=3481/36, D0=59/2 y objetivo 1/6; restricciones no físicas, degeneración, orden, cero, b=1, origen y extremos.

Las pruebas públicas adicionales derivan pares de una trayectoria independiente de Arps b=1/2: q(t)=100/(1+.01t)^2 y N(t)=10000*(1-1/(1+.01t)), en t=0,25,100,300, dan N=0,2000,5000,7500 y q=100,64,25,6.25. Comprueban q0=100,D0=.02 sin pasar ningún tiempo a la API. Otras verifican eliminación exponencial, ecuaciones normales con Decimal a 80 dígitos, unidades, objetivos diferentes, traslado de origen hasta 2^50, escalas 1e-100/1e100, constante subnormal, no mutación, tipos/finitud/precedencia, parámetros o SSE desbordados y declinación subdesbordada. Fixture: ceros y metadatos exactos, otros números finitos con error relativo <=1e-12, sin piso absoluto.

Verificar wheel instalada en venv limpio desde fuera del checkout con `Python -I`, importación en `site-packages` y suite completa con pruebas/fixtures copiados. SHA exacto, hash wheel y resultados se registran en el PR. No se verifican paridad de los 197 casos descriptivos, otros b, b=1, selección automática, restricciones activas, score histórico ni adecuación a un pozo real. Por estas exclusiones, la casilla sigue **parcial y abierta**.
