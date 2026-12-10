# decline-rate-cum-bounds

## Alcance por familia explícita

Contrato `decline-rate-cum-bounds/v1`: ajuste independiente a pares explícitos tasa instantánea `bbl/d` frente a acumulado `bbl`, con **b fijo suministrado en todo [0,1]**. Incluye exponencial b=0, hiperbólico 0<b<1 y armónico b=1 mediante su límite logarítmico propio. No selecciona familias ni compara scores entre b. No imita salidas indefinidas ni utiliza datos, código o dependencias de recuperación.

Base `817d4b58ca757b1c529fc367b698ba355f2a77e8`. Amplía la cobertura matemática por familia de esta línea exacta, conservada sin editar:

```text
TODO.md:12: - [ ] Ajuste clásico tasa–acumulado en los casos definidos y cotejados.
```

La API de #51 en `classic_rate_cumulative.py` conserva implementación, firma, objetivos, unidades y rechazos intactos. Este módulo nuevo tiene otra entrada explícita y un objetivo normalizado. Las familias básicas quedan definidas y cotejadas en el alcance de este contrato; no se afirma exhaustividad del selector histórico. **Restricciones activas de q0/D, b libre, selección automática y equivalencias históricas siguen pendientes.** No se implementa clipping posterior como sustituto de resolver restricciones activas.

Solo módulo, test, ficha y fixture nuevos; sin cambios comunes, TODO, CI, infraestructura o dependencias.

## Derivación y límite armónico

La base matemática es la familia de [Arps, Analysis of Decline Curves (1945), DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G), con la derivación independiente descrita en [el contrato anterior](decline-classic-rate-cumulative.md). Para `dN/dt=q`, `dq/dN=-D0*(q/q0)^b`, y b<1:

```text
q(N)^(1-b) = q0^(1-b) - (1-b)*D0/q0^b * (N-N0)
```

N0 es un origen acumulado suministrado, q0 es la tasa del modelo en ese origen y D0 la declinación nominal inicial por día. No son una fecha, volumen mensual ni porcentaje efectivo.

Sea `p=1-b` y `q_ref=max(q_i)` sobre todas las observaciones. Se define la transformación adimensional:

```text
z_p(q) = ((q/q_ref)^p - 1)/p       p>0
z_0(q) = log(q/q_ref)             p=0, b=1
```

Con L=log(q/q_ref), `(exp(p*L)-1)/p -> L` cuando p→0. Por tanto existe un límite continuo, sin dividir por cero en b=1. Se ajusta `z_i = a-c*(N_i-N0)` por mínimos cuadrados sin ponderación. Para p>0, z es una transformación afín de q^p: normalizar preserva el mínimo de ese objetivo de potencia, pero cambia su escala. Para b=1, la integración directa da `log(q/q0)=-(D0/q0)*(N-N0)`.

Inversión y parámetros:

```text
p>0: log(q0/q_ref)=log(1+p*a)/p
p=0: log(q0/q_ref)=a
D0 = c*q_ref*(q0/q_ref)^b
```

En b=1 esto da `q0=q_ref*exp(a)`, `D0=c*q0`. No se fuerza el cálculo hiperbólico con divisor cero ni se reproduce ninguna salida indefinida. Para conjuntos positivos finitos fijos, las observaciones transformadas, el OLS centrado y la inversión convergen continuamente a los armónicos si se mantienen en el dominio positivo y representable. La tolerancia de convergencia depende de los datos; no se afirma igualdad de parámetros para b próximos pero distintos.

Dominio físico: q0>0 y D0>=0. Para b<1 y D0>0, tasas positivas en `N0 <= N < N0+q0/((1-b)*D0)`; para b=1, todo N>=N0 con q positivo matemáticamente. Si una tasa o parámetro no puede representarse como binary64 positivo, se rechaza la salida. D0=0 da tasa constante y b sigue siendo una elección suministrada, no identificada por esos datos.

## API, datos y compatibilidad

```python
from petro_methods._kernels.decline.classic_rate_cumulative_bounds import fit_rate_cumulative

result = fit_rate_cumulative(
    [
        {"cumulative_bbl": 0, "rate_bbl_day": 64},
        {"cumulative_bbl": 100, "rate_bbl_day": 32},
        {"cumulative_bbl": 200, "rate_bbl_day": 16},
    ],
    cumulative_origin_bbl=0, rate_unit="bbl/d", cumulative_unit="bbl",
    fixed_b=1,
)
```

b es obligatorio: no hay valor por defecto que elija una familia. Números Python `int`/`float` finitos, sin booleanos, cadenas numéricas o `None`. b debe estar en [0,1]. El origen debe ser >=0 y <=cada acumulado. Pares: lista de 2..1024 diccionarios con exactamente los dos campos del ejemplo, acumulados estrictamente crecientes, tasas estrictamente positivas. No se ordenan, agrupan, filtran ni imputan datos. Todos los números se validan antes de comprobar dominio o degeneración. Acumulados todos iguales son degeneración explícita.

Las unidades deben ser literalmente `bbl/d` y `bbl`, sin conversión. El módulo no detecta tasas medias o volúmenes numéricos mal etiquetados; el llamador debe suministrar tasas instantáneas. El espaciado entre observaciones puede ser irregular, con grandes huecos acumulados: no se presupone intervalo temporal ni se densifican los datos.

La clase de error es la misma `RateCumulativeError(ValueError)` de #51 con atributo estable `code`. Nada cambia en su entrada pública anterior: sigue admitiendo solo b=0 o b=1/2 y devuelve su objetivo original. El nuevo objetivo dimensionless coincide matemáticamente con su OLS tras escala positiva para esas dos familias, pero los redondeos de transformación y diagnósticos no prometen igualdad bit a bit.

## Objetivo y restricciones de aceptación

Se minimiza `sum((z_i-(a-c*x_i))²)` con `x_i=N_i-N0`, por las ecuaciones normales centradas:

```text
c = -sum((x_i-mean(x))*(z_i-mean(z))) / sum((x_i-mean(x))²)
a = mean(z)+c*mean(x)
```

El mínimo libre se rechaza si c<0, sin proyectarlo a cero. En b<1, todos los `1+p*z_fit` y `1+p*a` deben ser estrictamente positivos: no se eleva una base negativa a una potencia para crear una tasa artificial. En armónico, la inversión exponencial mantiene positividad matemática; los límites de representación se comprueban aparte.

No hay q0/D fijados por el usuario ni cotas activas de mínimo/máximo, restricciones de tasa al primer punto, ni clipping a posteriori. Esas extensiones requerirían demostrar que se resuelve su objetivo restringido, con casos que toquen bordes, y permanecen pendientes. No se ajusta b y no se comparan objetivos transformados entre distintas familias, incluso aunque todos se expresen sin dimensiones: cada b transforma de forma diferente los residuos. Tampoco se ofrecen scores para un selector ni una etiqueta de mejor modelo.

## Normalización y precisión reproducible

q_ref limita los cocientes a (0,1]. Se evita calcularlos en float: la transformación se evalúa con `Decimal` de la biblioteca estándar, desde los binary64 de entrada. El contexto local fija redondeo HALF_EVEN y exponentes [-999999,999999], independientemente del contexto Decimal del llamador. El número de dígitos decimales es:

```text
precision = 100 + ceil((1-b)*(log(q_max)-log(q_min))/log(10))
```

Los logaritmos de esta selección de precisión son binary64; el margen de 100 dígitos evita que un posible redondeo de un dígito en la estimación afecte al objetivo práctico. La amplitud completa de tasas finite binary64 requiere menos de 734 dígitos. El término adicional retiene el extremo pequeño de la potencia al restar uno, evitando saturar z a `-1/p` y perder una tasa positiva. Cerca de b=1, los 100 dígitos base también resuelven la resta de exp(p*L) menos uno; se usa la rama logarítmica exacta del contrato cuando b=1.

Los z calculados se convierten a racionales `Fraction` y la regresión centrada se resuelve exactamente sobre esos valores ya redondeados. Se resta el origen acumulado de modo racional para evitar cancelación con grandes traslados. Inversión y D0 se calculan en logaritmos Decimal; no se forman potencias de tasas que desborden ni se permite que el subdesbordamiento de un cociente float haga desaparecer una observación. Compuertas logarítmicas amplias evitan exponentes Decimal enormes; la conversión final decide representabilidad binary64.

Los parámetros y tasas ajustadas deben ser positivos representables, salvo D0=0 exacto. Un D0 positivo que redondearía a cero es error, no una curva constante silenciosa. Un parámetro/tasa desbordado rechaza todo el ajuste. La precisión descrita es una política numérica reproducible contrastada con oráculos independientes, no una garantía de redondeo correctamente dirigido para todas las funciones trascendentes ni de precisión física de observaciones.

Los residuos en tasa se calculan exactamente como observado binary64 menos **predicción binary64 entregada**. El SSE en tasa se suma racionalmente sobre esos residuos. El objetivo transformado se calcula sobre los z/racionales anteriores al redondeo final. Un SSE positivo que subdesborda puede devolverse como 0, pero se marca explícitamente en `diagnostic_underflow`; no equivale a error exacto cero. Un diagnóstico desbordado produce rechazo `NON_FINITE_RESULT`. Las pérdidas muy pequeñas de transformaciones trascendentes tampoco deben interpretarse como evidencia de ruido real.

## Salida

Diccionario nuevo con:

- `cumulative_origin_bbl`, `q0_bbl_day`, `decline_per_day`, `b`.
- `transform_reference_rate_bbl_day`, igual al máximo observado.
- `objective: "normalized_fixed_b_transform_sse"`, `objective_unit: "1"`, `objective_value`.
- `rate_sse`, `rate_sse_unit: "(bbl/d)^2"`.
- `diagnostic_underflow: {"objective": bool, "rate_sse": bool}`.
- `fitted_rates_bbl_day`, `residuals_bbl_day`, en orden de entrada, con residuo observado menos predicción entregada.
- `n_observations`, `rate_unit: "bbl/d"`, `cumulative_unit: "bbl"`.

Entradas sin mutación y listas/diccionarios de salida independientes. No se devuelve un pronóstico, incertidumbre, comparativa de familias o estado heredado.

## Errores y orden

Orden: unidades; tipo/finitud de origen y b; rango del origen y b; estructura/límite de pares; todos sus números, acumulado y tasa; dominio; degeneración; orden acumulado; transformación/OLS; restricciones físicas; parámetros y tasas; diagnósticos. Cualquier rechazo invalida la operación completa.

Códigos conservados de la clase anterior: `UNIT_MISMATCH`, `INVALID_INPUT`, `NON_FINITE_INPUT`, `INVALID_ORIGIN`, `UNSUPPORTED_B` (ahora significa fuera de [0,1] en esta entrada), `INVALID_PAIRS`, `INVALID_DOMAIN`, `DEGENERATE_FIT`, `INVALID_CUMULATIVE_ORDER`, `NON_DECLINING_FIT`, `NON_POSITIVE_FIT`, `NON_FINITE_RESULT`, `UNREPRESENTABLE_RESULT`. Sus condiciones corresponden a las reglas anteriores. La semántica de estos códigos en la API de #51 no cambia.

## Referencias analíticas y aceptación

[Fixture](cases/decline-rate-cum-bounds.json): 14 casos independientes, con `contract`, `cases`, `id`, `input` y `expected: {parameters: ...}` o `{error: ...}`. Casos calculables:

- b=1/4: N=(0,148,224,252), q=(256,81,16,1), q^(3/4)=(64,27,8,1), q0=256,D0=4/3.
- b=3/4: N=(0,100,200,300), mismas q, q^(1/4)=(4,3,2,1), q0=256,D0=2.56.
- b=1: N=(0,100,200,300), q=(64,32,16,8), q0=64,D0=64*log(2)/100, calculado con Decimal.
- b=0 y b=1/2 anteriores, origen trasladado, constantes, restricciones, degeneración, cero, base de potencia no física y parámetro armónico desbordado.

El test incluye un **oráculo independiente para datos ruidosos y dispersos**, a 120 dígitos: regresa q^(1-b) sin normalizar (o log(q) en armónico), con OLS Decimal, en vez de la formulación z/Fraction de implementación. Comprueba q0,D0,tasas y conversión del SSE para b=0,.1,.25,.5,.8,.99,1. Tolerancia relativa <=2e-12; constantes analíticas del fixture, mismo criterio y tolerancia absoluta 1e-25 solo cuando el valor de referencia es cero.

Se comprueba continuidad b→1 con b=.999,.999999 y el float inmediatamente inferior a 1; tolerancias relativas de parámetros 3e-3,3e-6,2e-12 respectivamente. La identidad armónica independiente usa `q(t)=100/(1+.02t)` y `N(t)=5000*log(1+.02t)` antes de formar pares: el ajuste nunca recibe tiempos. Extremos de dos puntos entre 1e-300 y 1e300, constantes subnormal y 1e308, traslado 2^50, D0 subdesbordado, diagnósticos diminutos señalados y errores de unidades/dominio/tipos/orden. La prueba de compatibilidad invoca también la API previa y sus rechazos intactos.

Verificar wheel instalada sin dependencias nuevas en venv limpio, importación con `Python -I` desde fuera del checkout y suite completa. Registrar SHA exacto, hash wheel y evidencia en PR. No se verifica exhaustividad de un selector histórico, salidas indefinidas ajenas, restricciones activas ni adecuación de un modelo a un pozo real; son ámbitos distintos y permanecen abiertos.
