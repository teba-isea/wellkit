# decline-rate-cum-active

## Estado y alcance cerrado del complemento

Contrato `decline-rate-cum-active/v1`: ajuste tasa instantánea–acumulado por familia explícita con restricciones activas **resueltas dentro del objetivo**, no aplicadas después. Complementa #51/#57 en un módulo separado sin cambiar sus APIs. El núcleo convexo acotado queda cerrado y cotejado para:

1. b=0: intervalos cerrados de q0 y D nominal, ambos libres o fijados.
2. Cualquier b fijo en [0,1]: intervalo de q0 y D>=0 sin otra cota directa de D.
3. Cualquier b fijo en [0,1]: q0 fijado por dos límites iguales y un intervalo cerrado de D nominal.

Todos requieren un piso positivo explícito de tasa ajustada en cada acumulado. **No** se declara cerrado el caso general de q0/D ambos libres con cotas nominales de D para b>0: su transformación introduce fronteras no lineales distintas de los semiplanos probados aquí; se rechaza con `UNSUPPORTED_CONSTRAINTS`. Tampoco se implementan b libre, selección numérica ni selector histórico. No se comparan SSE transformadas entre familias. El cierre de este contrato acotado no depende de imitar un selector ni casos indefinidos.

Base `2fbccbb6507efd2173ade8705e4b6c484179aefd`. Amplía los casos reproducibles de esta línea, conservada sin editar:

```text
TODO.md:12: - [ ] Ajuste clásico tasa–acumulado en los casos definidos y cotejados.
```

No cambia otros módulos, exportaciones, TODO, CI, infraestructura o dependencias. Datos, oráculos y matemática propios; no incorpora ni ejecuta material histórico.

## API y restricciones inequívocas

```python
from petro_methods._kernels.decline.classic_rate_cumulative_active import fit_rate_cumulative

result = fit_rate_cumulative(
    [
        {"cumulative_bbl": 0, "rate_bbl_day": 10},
        {"cumulative_bbl": 1, "rate_bbl_day": 9},
        {"cumulative_bbl": 2, "rate_bbl_day": 6},
    ],
    cumulative_origin_bbl=0, rate_unit="bbl/d", cumulative_unit="bbl",
    fixed_b=0, q0_bounds_bbl_day=[1, 9], decline_bounds_per_day=[0, 3],
    minimum_fitted_rate_bbl_day=0.1,
)
# q0=9, D=1.2; q0_upper activa. No es q0=9,D=2 por clipping de OLS.
```

Datos y unidades conservan el dominio de [#57](decline-rate-cum-bounds.md): lista de 2..1024 pares con exactamente `cumulative_bbl`, `rate_bbl_day`, números finitos binary64 sin bool/string/null, tasas positivas, acumulados estrictamente crecientes y origen suministrado no negativo <=todos los acumulados. No son volúmenes mensuales ni tiempos. b es obligatorio y fijo en [0,1]; incluye exponencial, hiperbólico y armónico matemático.

`q0_bounds_bbl_day=[lower,upper]` es obligatorio: lista de dos números finitos con `0<lower<=upper`. Límites iguales fijan q0. `decline_bounds_per_day` es `None` (equivale a `[0,None]`) o lista `[lower,upper]`, con lower finito >=0 y upper finito >=lower o `None` sin límite. Límites iguales fijan D. D es declinación nominal inicial por día, sin porcentajes efectivos ni conversiones.

`minimum_fitted_rate_bbl_day` es obligatorio, finito y **estrictamente positivo**. No se inventa un valor mínimo por defecto. Es una restricción del ajuste en los acumulados observados, no un límite económico ni un recorte de pronóstico. Hace cerrado el conjunto factible y evita buscar un mínimo que solo existiría como límite de tasas tendiendo a cero. Incluso observaciones menores que ese piso se conservan en el objetivo; se restringen las predicciones, no se filtran datos.

Para b>0 con q0 libre, únicamente se admite D>=0 (lower=0,upper=None). Una cota nominal adicional exige q0 fijo en este núcleo. La API no reduce, ignora o aproxima silenciosamente una combinación no soportada.

## Objetivo y transformación de restricciones

Se usa el objetivo de #57, con q_ref=max tasa observada, p=1-b:

```text
z(q)=((q/q_ref)^p-1)/p    p>0
z(q)=log(q/q_ref)        p=0
z_fit(N)=a-c*(N-N0)
minimize sum((z_i-a+c*x_i)^2), x_i=N_i-N0
```

No hay selector. El objetivo es específico de b y de la normalización; el SSE en tasa original es un diagnóstico, no un criterio de comparación implementado.

Restricciones lineales en (a,c):

```text
z(q0_lower) <= a <= z(q0_upper)
c >= 0
z(minimum_rate) <= a-c*x_max
```

Puesto que c>=0 y x_i>=0, el último acumulado tiene la tasa ajustada mínima; imponer ahí el piso implica positividad en **todos** los acumulados. Se auditan de nuevo todas las predicciones entregadas. No se valida solo el origen ni se eleva una base de potencia negativa.

La relación nominal es `D=c*q_ref*(q0/q_ref)^b`. Para b=0 es `D=c*q_ref`, de modo que sus dos límites se convierten en límites constantes de c. Para q0 fijo, el factor `K=q_ref*(q0/q_ref)^b` también es constante y `D_lower/K <= c <= D_upper/K`. Esto explica exactamente las combinaciones soportadas. Si q0 y D están libres y b>0, K depende de a, y sustituirlo por una constante no resolvería el problema pedido: el núcleo rechaza ese caso.

## Solución global, fronteras y conjunto vacío

En los acumulados distintos, la matriz del diseño `[1,-x_i]` tiene rango 2; su suma de cuadrados es una cuadrática estrictamente convexa en (a,c). El conjunto admisible es la intersección de semiplanos cerrados. Los límites finitos de q0 acotan a; c>=0 y el piso en x_max>0 acotan c. Por tanto el conjunto factible es compacto si no está vacío, y la cuadrática tiene un único mínimo, incluidas regiones degeneradas a un segmento o punto.

El algoritmo enumera:

1. El mínimo libre OLS, si satisface todas las desigualdades.
2. Para cada recta frontera, su mínimo cuadrático en el intervalo que las demás desigualdades dejan sobre esa recta.

Se parametriza una frontera `u*a+v*c=w` como `P0+t*(-v,u)`. Cada semiplano impone un intervalo exacto para t. El objetivo restringido a la recta es una parábola estrictamente convexa; se calcula analíticamente su vértice y, si queda fuera del intervalo factible, el extremo correspondiente es el mínimo de **ese problema unidimensional restringido**. Los vértices de la región quedan incluidos como extremos. Se escoge la menor pérdida entre candidatos factibles. No es clipping de q0/D de una solución libre: al activar una frontera se reoptimiza la otra dirección.

Un mínimo global interior debe ser el libre; uno no interior pertenece a alguna frontera enumerada. Esa exhaustividad en dimensión 2 prueba el mínimo global del núcleo convexo, sin muestreo de parámetros, optimizador local ni criterio de parada arbitrario. Si no existe ningún candidato factible, se devuelve `INFEASIBLE_CONSTRAINTS`. No se sustituyen por null ni por una curva recortada. Una caja de un único par de parámetros factible es válida.

Los cálculos del sistema, desigualdades, intervalos y pérdidas se realizan con `Fraction` exactamente sobre las transformaciones Decimal calculadas. Se usa la misma normalización adaptativa de #57, ampliando el rango de precisión para incluir ambos límites de q0 y el piso de tasa: `100+ceil((1-b)*log(max_rate/min_rate)/log(10))`. Contexto local HALF_EVEN y exponentes [-999999,999999]. Los límites nominales transformados están sujetos al redondeo trascendente declarado, sin afirmar exactitud real infinita.

Parámetros y tasas se recuperan en logaritmos; además se verifica sobre los binary64 entregados `q0_lower<=q0<=q0_upper`, límites nominales de D y cada tasa >=piso. Una conversión que incumpla un límite provoca `UNRELIABLE_CONSTRAINT_SOLUTION`, sin desplazar el resultado a una frontera. D positivo subdesbordado y parámetros/tasas no representables se rechazan conforme a #57. Diagnósticos SSE positivos subdesbordados llevan sus indicadores explícitos.

## Oráculos analíticos que distinguen clipping

Exponencial, N=(0,1,2), q=(10,9,6): OLS libre q0=31/3,D=2. Con q0<=9, en la frontera q0=9 se minimiza en D y se obtiene `D=sum(x*(9-q))/sum(x²)=6/5`. Predicciones (9,7.8,6.6), SSE en tasa 2.8. Recortar solo q0 y conservar D=2 daría SSE=6, por lo que no es la solución. Con D>=3, se reoptimiza q0=34/3; no se conserva el intercepto libre.

Hiperbólico b=1/2, mismos acumulados y q=(100,64,49): raíces (10,8,7), OLS A=59/6 y D=29.5. Con q0<=81, A<=9; en A=9, `B=sum(x*(9-sqrt(q)))/sum(x²)=1`, por lo que D=2*A*B=18. Predicciones (81,64,49), objetivo normalizado 0.04. Recortar q0 a 81 pero conservar D=29.5 no minimiza el objetivo.

Con q0 fijado en 81 y D<=10, el mismo b=1/2 tiene D=10 activo y predicciones `(81,5776/81,5041/81)`. Son fronteras nominales explícitas; no se toca la salida después de recuperar los parámetros.

Piso activo exponencial: N=(0,1,2), q=(10,8,1), piso=3. En q0-2D=3, el mínimo da D=19/5, q0=53/5 y predicciones (10.6,6.8,3), sobre una misma curva. Datos crecientes pueden tener el óptimo restringido D=0, aunque la entrada libre anterior rechace su pendiente; el núcleo resuelve esa frontera en vez de rechazar el OLS antes de imponer restricciones.

## Salida y compatibilidad

Se devuelven los campos de resultado normalizado de #57: parámetros, origen/b, referencia de transformación, objetivo adimensional, SSE en tasa con unidad `(bbl/d)^2`, flags de subdesbordamiento, tasas, residuos observado menos predicción binary64 entregada, cantidad y etiquetas. Se añaden:

```python
"constraints": {
    "q0_bounds_bbl_day": [lower, upper],
    "decline_bounds_per_day": [lower, upper_or_None],
    "minimum_fitted_rate_bbl_day": positive_floor,
},
"active_constraints": ["q0_upper"],
"solver": "exact_convex_active_set",
```

Nombres posibles: `q0_lower`, `q0_upper`, `decline_lower`, `decline_upper`, `minimum_fitted_rate`. Los límites iguales pueden activar ambos nombres. La activación se decide por igualdad exacta en el problema transformado racional, no por una tolerancia sobre parámetros ya redondeados. Si restricciones no ligan, el mínimo coincide con OLS de #57, salvo redondeos declarados. No se modifican entradas ni se comparten listas/diccionarios con ellas.

APIs de #51/#57 y otros modelos permanecen intactas. No se añade selección de b; para hacerlo habría que definir y verificar un objetivo vectorial común, diferente de comparar objetivos transformados por comodidad.

## Errores y validación

Orden: unidades; tipos/finitud/rango de origen y b; estructura y todos los números de pares; dominio; degeneración; orden; intervalo q0, intervalo D, piso; combinación soportada; transformaciones; solución factible; inversión/auditoría; diagnósticos. No se rechaza un OLS libre por no físico antes de buscar el mínimo restringido.

Se reutilizan códigos de #51/#57 para datos, unidades y representación numérica. Nuevos códigos:

| Código | Condición |
| --- | --- |
| `INVALID_CONSTRAINTS` | Forma/rangos de intervalos o piso inválidos. |
| `UNSUPPORTED_CONSTRAINTS` | q0 libre, b>0 y cotas nominales adicionales de D. |
| `INFEASIBLE_CONSTRAINTS` | Intersección factible vacía, aun si cada intervalo separado es válido. |
| `UNRELIABLE_CONSTRAINT_SOLUTION` | Inversión o parámetros/tasas redondeados incumplen el dominio o los límites. |

Tipos numéricos no admitidos y no finitos usan `INVALID_INPUT`/`NON_FINITE_INPUT`; límites invertidos son inválidos, mientras límites individualmente válidos incompatibles con el piso son infactibles. Errores de la clase previa `RateCumulativeError(ValueError)` con atributo `code`, sin salida parcial.

## Aceptación y límites pendientes

[Fixture](cases/decline-rate-cum-active.json): 12 casos sintéticos con `contract`, `cases`, `id`, `input`, expectativas de parámetros/tasas/fronteras o error. Cubre q0 superior, D inferior, ambas fronteras, caso b=1/2 distinto de clipping, q0 fijo con D superior, piso, D=0 restringido para datos crecientes, OLS no ligante, conjuntos vacíos exponencial/armónico, combinación no soportada e intervalo inválido.

Pruebas públicas adicionales: oráculo independiente de q0 fijo a 120 dígitos para b=.1,.5,.8,1, sobre datos ruidosos dispersos, con D superior activo o no activo. Regresa potencia sin normalizar o log(q) y minimiza analíticamente su cuadrática unidimensional, sin usar el solver de semiplanos. Comparación con #57 cuando no liga para b=0,.25,.75,.999999,1, continuidad armónica, región reducida a un punto, traslados hasta 2^50, tasa constante 1e-300, no mutación, unidades/finitud y restricciones inválidas. Tolerancia relativa 2e-12; referencia cero con tolerancia absoluta 1e-25.

Wheel en venv limpio, importación con `Python -I` desde fuera del checkout y suite completa instalada; SHA y hash wheel registrados en PR. El contrato acotado se considera cerrado por el método global probado y esos casos independientes, sin necesitar selector legado. Permanecen abiertos límites conjuntos q0/D libres para b>0, b libre, selección, incertidumbre, datos reales y adecuación física; no se declaran resueltos por este complemento.
