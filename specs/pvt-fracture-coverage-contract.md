# Geometría fracturada: contrato PSS independiente

## Alcance

Este contrato reúne dos modelos independientes de geometría fracturada:
[fractura ideal entre dos losas cerradas (#71)](pvt-fractured-linear-pss.md) y
[fractura de conductividad finita en un rectángulo cerrado (#86)](pvt-fractured-rectangle-pss.md).
Define sus supuestos, entradas, pruebas y exclusiones dentro de esta biblioteca.
Ambos subcasos están implementados y verificados en el dominio declarado.
La cobertura se limita a penetración completa y cierre pseudoestacionario (PSS):
no incluye penetración parcial ni difusión transitoria.

| Modelo | Alcance documentado | Fuera de su contrato |
| --- | --- | --- |
| #71 | Dos losas iguales cerradas y fractura ideal de presión uniforme; perfil lineal PSS declarado. | Drenaje parcial de un rectángulo, presión variable dentro de la fractura y difusión transitoria. |
| #86 | Rectángulo cerrado completo, conductividad finita, pozo central, dos caras y dos alas; acoplamiento matriz–fractura en PSS. | Fractura que termina antes del límite, altura parcial y flujo bilineal temprano. |

## Familias y significados de penetración

La [geometría vertical](pvt-vertical-pss.md) designa aquí un **pozo vertical**;
una fractura vertical no convierte al pozo fracturado en ese modelo radial.
La [geometría horizontal](pvt-horizontal-pss.md) designa un **pozo horizontal**;
sus correcciones de entrada restringida requieren su propio contrato.
Tampoco el [pozo vertical en rectángulo](pvt-vertical-rectangle.md) acredita una
fractura rectangular por compartir la forma del contorno.

«Penetración parcial» necesita como mínimo dos precisiones: menor altura de
fractura que espesor del estrato, o menor longitud en planta que la dimensión
correspondiente del bloque. Son problemas diferentes y ambos quedan excluidos.
#86 declara altura completa y longitud que alcanza ambos extremos sellados.
#71 acredita su geometría de dos losas por A y L; al reducir #86 al límite ideal
se identifica A=2Hh por cara. A no representa un rectángulo parcialmente drenado.

## Supuestos, entradas y evidencia portable de #71/#86

Ambos subcasos suponen matriz homogénea, monofásica, propiedades constantes,
Darcy y fronteras cerradas. Se declaran unidades SI, presión media de matriz,
caudal total y almacenamiento total; no se añaden factores por caras o alas
después de haberlos contado. No contienen skin radial ni conversión PVT/superficie.

| Subcaso completo dentro de su contrato | Entrada y dominio | Evidencia portable existente |
| --- | --- | --- |
| Fractura ideal entre dos losas iguales (#71) | k, mu, área A de cada cara y longitud L de cada losa, todos positivos; presión uniforme en fractura y flujo perpendicular PSS declarado. | [Fixture sintético](cases/pvt-fractured-linear-pss.json) y [pruebas](../tests/test_pvt_fractured_linear_pss.py): `test_independent_nested_profile_integration_and_two_faces`, `test_independent_fixture_through_public_geometry_forecast`. Integración independiente del perfil y media espacial. |
| Fractura finita en conductividad en rectángulo simétrico completo (#86) | Bloque [-L,L]×[-H,H] de altura h, fractura x=0, longitud 2H y pozo central. F=kf*w; 1/4<=L/H<=4, .01<=F/(kH)<=1e6. Ventana propia de verificación numérica, no rango empírico. | [Fixture sintético](cases/pvt-fractured-rectangle-pss.json) y [pruebas](../tests/test_pvt_fractured_rectangle_pss.py): `test_high_precision_integral_oracles_through_public_constructor`, `test_independent_2d_matrix_1d_fracture_conservation_and_refinement`. Cuadratura de alta precisión y discretización independiente de Poisson acoplada a fractura 1D. |
| Compatibilidad del límite ideal | Con A=2Hh, la resistencia de #86 tiende a la de #71 al aumentar la conductividad. | `test_infinite_conductivity_limit_two_faces_two_wings_and_bounds` en las [pruebas #86](../tests/test_pvt_fractured_rectangle_pss.py). Incluye cotas y muestra que sumar una resistencia alimentada uniformemente no es la solución acoplada. |
| Estados dinámicos bajo cierre de forma PSS | J constante derivado y S total explícito; presión de fondo constante, tiempos no negativos; tasa/acumulado a condiciones de yacimiento. | `test_forecast_explicit_total_storage_half_life_and_public_composition` en [#86](../tests/test_pvt_fractured_rectangle_pss.py) y `test_exact_public_balance_composition_order_and_zero_head` en [#71](../tests/test_pvt_fractured_linear_pss.py). Composición con el [tanque público](pvt-pss-material-balance.md). |
| Dominio operacional y errores | Unidades, tipos, ventanas, rangos representables, escalado, no mutación y entradas rechazadas. | Métodos `test_validation_*`, `test_scaling_*`, `test_extreme_products_*` de [#86](../tests/test_pvt_fractured_rectangle_pss.py); `test_validation_context_units_and_no_implicit_skin` y `test_public_balance_errors_and_numerical_range` de [#71](../tests/test_pvt_fractured_linear_pss.py). |

El criterio de cierre de **este contrato** es que esas entradas, salidas,
hipótesis, rechazos y comprobaciones permanezcan reproducibles desde el paquete
instalado. La implementación y la evidencia enlazadas cubren ambos subcasos de
penetración completa. La prueba por mallas demuestra convergencia con el error declarado en #86, no precisión
de tabla ni aceptación de campo. La composición de tasa variable con el tanque
es una aproximación de forma PSS, no difusión transitoria exacta ni una predicción
del comienzo de PSS.

## Experimento transitorio propuesto, fuera del contrato implementado

Un siguiente experimento concreto, separado del cierre anterior, podría estudiar
una fractura de conductividad finita y altura completa, medio limitado a su
longitud en planta e infinito normal a ella, con tasa total constante, estado
inicial uniforme, puntas sin flujo y almacenamiento de fractura despreciado.
Es el problema del apéndice A de [Luo et al. (2018), ecuación 1/A-21](https://doi.org/10.1016/j.petrol.2017.11.053),
cuya formulación pública en Laplace corresponde a ese dominio. La frontera
normal infinita y el estado inicial lo separan del rectángulo cerrado PSS.

Oráculo propuesto: contrastar inversión numérica de esa ecuación con integración
temporal independiente de difusión 2D y conservación Darcy en una fractura 1D.
Usar k, mu, phi*c_t y H explícitos, C_fD=F/(kH)=1 y
t_D=k*t/(phi*mu*c_t*H²)=.01/.1/1/10; medir caída de presión en el pozo
bajo q **total** impuesto, con p_D=2*pi*k*h*(p_initial-pwf)/(q*mu), y
comprobar conservación q*t. Refinar malla y paso temporal y alejar la frontera
normal truncada antes de aceptar cifras; verificar escala temporal, dos caras,
dos alas y condición inicial por separado. No es presión de fondo impuesta,
ni influjo acumulado de acuífero. Los resultados y tolerancias aún no existen:
es una propuesta verificable, no evidencia de cobertura ni una API implementada.

## Reproducción

Las fichas enlazadas contienen los ejemplos públicos y las unidades de cada API.
Las pruebas usan únicamente casos sintéticos. La suite y los ejemplos deben
poder ejecutarse desde el paquete instalado fuera del checkout con Python -I.
Esta verificación acredita los subcasos PSS declarados; no valida las variantes
excluidas ni el experimento transitorio propuesto.
