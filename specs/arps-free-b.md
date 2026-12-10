# Arps hiperbólico mensual: ajuste acotado de q0, D y b

API experimental mínima: `petro_methods._kernels.decline.arps_free_b.fit`. Ajusta tres
parámetros por volúmenes mensuales integrados, sin elegir familia. Reutiliza
`arps_general.Model.volume` y devuelve ese mismo Model para `forecast`. Solo
biblioteca estándar. Este cambio completa «Arps hiperbólico.» en el alcance
mensual definido junto con #14 y #20: proyección y ajuste q0/D/b con dominio
explícito y rechazo de casos no resueltos. No completa ajuste clásico tasa–tiempo,
tasa–acumulado, cortes económicos ni otras casillas. No modifica TODO ni APIs
anteriores. «Arps armónico.» ya estaba completo con b=1 en #20.

## Contrato y entrada pública

```python
from datetime import date
from petro_methods._kernels.decline.arps_monthly import Observation, prepare
from petro_methods._kernels.decline.arps_free_b import fit
from petro_methods._kernels.decline.arps_general import forecast

# Sintético: meses naturales ausentes, nunca sustituidos por cero.
data = prepare([
    Observation(date(2024, 2, 1), 3043.086694516491),
    Observation(date(2024, 4, 1), 1536.7541243515234),
    Observation(date(2024, 5, 1), 1184.733963792346),
    Observation(date(2024, 8, 1), 580.4862815679066),
    Observation(date(2024, 11, 1), 325.61714185513426),
    Observation(date(2025, 2, 1), 195.50686607368837),
    Observation(date(2025, 5, 1), 149.5403800094184),
    Observation(date(2025, 9, 1), 94.72443449734643),
])
result = fit(data, b_bounds=(0.05, 0.95), decline_bounds_per_day=(0, 0.1))
print(result.model, result.sse_bbl2, result.quality, result.profile_interval_b)
print(forecast(result.model, as_of=date(2025, 9, 30), months=1)[-1])
```

`fit(data: Prepared, *, b_bounds, decline_bounds_per_day)` requiere ambos límites:
`0<b_min<b_max<1`, `0<=D_min<D_max` finitos. Son pares de int/float Python,
excluidos bool y cadenas. No se incluyen b=0/1 ni se selecciona exponencial o
armónico cuando los datos se parecen a ellos: se rechaza la frontera del dominio
solicitado. El llamador debe decidir el dominio; no se amplía silenciosamente.

Se reutiliza `arps_monthly.prepare`: selección `[start,stop)` opcional de primeros
de mes, ancla explícita o primer mes seleccionado, orden cronológico, conservación
de huecos de calendario. Cada volumen en bbl corresponde al mes natural completo,
con fechas date sin hora. El ajuste revalida Prepared incluso manual, y exige
cinco meses positivos distintos. Ceros medidos se conservan al preparar pero se
rechazan al ajustar. Duplicados, negativos, no finitos, parciales y Prepared sin
orden válido son errores. La ordenación debe hacerse en prepare; invertir entradas
a prepare produce el mismo resultado. La ventana de este fit es todo Prepared;
se selecciona antes de invocarlo, sin una API adicional de ventanas.

q0 es bbl/d al inicio del ancla; D es nominal diario en esa misma fecha, b es
adimensional. Se usan días naturales reales y no tasas promedio de cada mes.
El Model devuelto entra directamente en forecast: filas iniciales de volumen y
acumulado cero, luego integrales de meses completos con bbl/bbl/d y cierre del
último día entendido como inicio del siguiente. No se incluye volumen histórico.

FitResult inmutable declara modelo, SSE bbl², ambos dominios, número de meses,
escala de volumen, SSE normalizado, intervalo competitivo de b, incremento de
SSE que define ese intervalo, `quality` y `context`. La calidad aceptada es
`resolved_interior_profile`: resolución según el criterio siguiente, sin declarar
identificación física, unicidad global o bondad de ajuste. SSE normalizado y
contexto permiten revisar un resultado ruidoso; no hay aceptación automática de
adecuación física por tener un mínimo interior.

## Función objetivo, escala y minimizador

Para t en días desde el ancla y q0>0, D>=0, 0<b<1:

```
q(t) = q0 (1+b D t)^(-1/b)                            [bbl/d]
F(t) = q0/[D(1-b)] [1-(1+b D t)^((b-1)/b)]            [bbl], D>0
F(t) = q0 t                                         [bbl], D=0
A_i(D,b) = integral mensual con q0=1
q0(D,b) = sum(A_i Y_i)/sum(A_i²)
SSE(D,b) = sum((q0(D,b) A_i-Y_i)²)                    [bbl²]
```

El objetivo es SSE sin pesos, sin transformar a logaritmos ni dividir por días.
La integral del módulo general usa log1p/expm1 localmente; no resta acumulados
casi iguales. Y se escala por `s=max(Y)` y cada vector A por `max(A)`. Se minimiza
el SSE normalizado E; la salida se restaura a bbl² multiplicando por s². La energía
normalizada es `U=sum((Y_i/s)²)`. La escala no cambia el minimizador ni el criterio
de calidad. No se usa una biblioteca de proveedor ni un optimizador externo.

Para cada b se perfila q0 analíticamente y se minimiza D en el intervalo cerrado
pedido. La malla de D une 64 intervalos uniformes en D, 64 en `log(1+D*T)` donde T
es el final del último mes desde el ancla, y 40 potencias de dos desde el límite
inferior. Se refinan todos los mínimos muestreados locales (estrictos en al menos
un vecino) con 70 iteraciones de sección áurea; se comparan extremos. El perfil
P(b) toma el menor E encontrado. Se explora b con 32 intervalos uniformes y el
mismo refinamiento. Los valores perfilados se cachean durante una sola llamada.

Esto es una búsqueda acotada finita con refinamientos locales; no certifica el
mínimo global. Las pruebas cotejan el objetivo en un muestreo independiente de
las aristas/interior del dominio, y el mínimo ruidoso con un oráculo Decimal que
usa otro minimizador. Los límites no son restricciones universales del yacimiento.

## Criterio de resolución, fronteras y ambigüedad

Se rechaza cualquier mejor b a distancia <=1e-6 de la anchura de su dominio de
un extremo, o mejor D a distancia <=1e-8 de la anchura del suyo. Un perfil b
muestreado con variación <=1e-12 U se rechaza como plano. No se llama identificado
a un parámetro porque la búsqueda simplemente terminara.

Con n meses y E_min normalizado se define una banda competitiva:

```
delta = max(1e-12 U, 4 E_min/(n-3))
P(b) <= E_min + delta
```

El primer término es un piso de resolución numérica; el segundo usa la escala
residual con n-3 grados de libertad y un factor conservador 4. Es una heurística
de sensibilidad/ruido, **no un intervalo de confianza**, ni presupone que el ruido
real sea independiente u homoscedástico. No se obtiene incertidumbre probabilística.

Se rechaza si un extremo de D es competitivo manteniendo b en el mejor valor,
o si hay mínimos D competitivos separados más de 1/64 de la anchura de D.
Se rechazan mínimos b competitivos separados más de 1/32 de la anchura de b.
Un extremo b competitivo indica falta de información; otros mínimos separados
indican ambigüedad. Además, la banda se evalúa en la malla b más los candidatos:
varias componentes desconectadas se rechazan. Sus dos cruces exteriores se
refinan con 35 bisecciones. Se exige que la banda no alcance límites b y mida
como máximo la mitad del dominio solicitado. Solo entonces se devuelve el modelo.

Casos que fallan: D=0, declinación tan pequeña/ventana tan corta que no informa
sobre curvatura, perfiles casi planos, ruido que hace competir un dominio amplio,
mejor solución en una frontera, o mínimos competitivos separados. El resultado no
asegura que no existan otros mínimos entre nodos, ni detecta toda mala condición
local o dependencia de parámetros. Ante rechazo, revisar datos, ampliar la
ventana informativa o usar b fijo de forma explícita con la API de #20; nunca
convertir el rechazo automáticamente en selección de otra familia.

FitError(ValueError) tiene `code` y `context` con b/D candidatos, SSE normalizado
y dominios cuando están disponibles:

| code | Motivo |
| --- | --- |
| insufficient_data | Menos de cinco meses positivos |
| measured_zero | Cero medido en Prepared |
| boundary | Mejor b o D en/tan cerca de una frontera como las tolerancias anteriores |
| weak_curvature | Perfil plano, frontera competitiva o banda demasiado ancha |
| ambiguous | Mínimos separados competitivos o regiones competitivas desconectadas |
| numeric_range | Objetivo, malla, q0, SSE o delta no representables |

Errores de tipos, fechas, volúmenes o dominios inválidos son ValueError. Se usa
binary64; anclas remotas, subdesbordamientos y parámetros extremos pueden perder
precisión o causar rechazo. No se promete cubrir todo float finito. Meses sin
fin exclusivo representable por datetime.date son inválidos. No se devuelve
modelo exitoso junto a un rechazo. La interfaz sigue marcada experimental para
no prometer una política universal de calidad.

## Bibliografía y oráculos sintéticos

J. J. Arps (1945), *Analysis of Decline Curves*,
[DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G),
[resumen público AIME](https://onetunnel.org/documents/petroleum-economics-analysis-of-decline-curves-t-p-1758-petr-tech-sept-1944-).
La ecuación tasa–tiempo está accesible en H. Dou et al. (2009), *Analysis and
Comparison of Decline Models*, [DOI 10.2118/106440-PA](https://doi.org/10.2118/106440-PA),
[texto público depositado por el autor](https://www.researchgate.net/publication/250089911_Analysis_and_Comparison_of_Decline_Models_A_Field_Case_Study_for_the_Intercampo_Oil_Field_Venezuela),
ecuaciones 1/6. No se reclama lectura del texto completo de Arps de 1945 ni se
usan datos del artículo. Perfil de q0, búsqueda y criterio de resolución son
los aquí descritos, no un criterio estadístico atribuido a esas fuentes.

`cases/arps-free-b.json` es portable. Dos tripletas independientes: (128, 0,015,
0,42) y (82, 0,007, 0,72), ancla 2024-02-01, observaciones febrero/abril/mayo/
agosto/noviembre de 2024 y febrero/mayo/septiembre de 2025. Se calculan por
antiderivadas Decimal de 70 dígitos, sin el kernel de producción. El ruido suma
`[0.7,-1.1,0.4,1.3,-0.6,0.9,-0.8,0.2]` bbl a los valores decimales publicados.

El oráculo ruidoso perfila q0 con esas antiderivadas y resuelve en (D,b) mediante
Newton amortiguado Decimal a 70 dígitos. Parte de (1,05 D, 0,95 b), usa gradiente
y Hessiano de diferencias simétricas con pasos h_D=1e-12 y h_b=1e-10, 20 pasos,
y reduce cada paso a la mitad hasta permanecer en el dominio y no aumentar SSE.
Es independiente de la malla/sección áurea de producción. Tolerancias de pruebas:
2e-10 relativa en parámetros exactos, 2e-7 con ruido, 2e-10 en SSE ruidoso.

Las pruebas de API cubren recuperación, fit→forecast, ruido, función objetivo en
el dominio, ordenación, ausencia de curvatura, fronteras, b=0/1 sin selección de
familia, validación y rango. La prueba de rechazo ambiguo usa un kernel analítico
de dos cuencas como doble de prueba del buscador; no se presenta como serie de
pozo Arps. Las pruebas de recuperación y objetivo usan siempre la integral real.

## Verificación de paquete

Construir wheel sin dependencias y crear venv limpio. Copiar tests y fixtures
fuera del checkout, ejecutar allí con `python -I -m unittest discover -s tests -v`
y ejecutar también el bloque de entrada pública anterior con Python -I. Confirmar
import desde site-packages, Requires-Dist vacío y hash del módulo instalado igual
al fuente. SHA exacto y hash de wheel se registran en el PR. No se verifica aquí
Windows/macOS, otros Python ni idoneidad con datos de campo. No se hace merge ni
se reintenta CI.
