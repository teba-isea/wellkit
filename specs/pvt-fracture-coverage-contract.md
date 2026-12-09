# Geometría fracturada: contrato PSS acotado y límite de la cobertura

## Resultado de la revisión

En la base `a4a12e3f01b159f66fc43591dee5eda4eb647d48`, TODO.md:90 dice
«Pronóstico físico para geometría fracturada en los casos cotejados». Esa frase
no enumera geometrías, régimen, condiciones de borde ni criterios de aceptación.
Por sí sola **no exige penetración parcial**, ni significa todas las variantes
posibles de una fractura. Tampoco autoriza a declarar equivalencia histórica a
partir de un caso independiente distinto.

Los documentos descriptivos originales revisados identifican familias fracturada
y horizontal, y rutas de curvas tipo y balance PSS separadas. No especifican
penetración parcial como requisito de la familia fracturada. Es una conclusión
sobre **esas fuentes revisadas**, no una afirmación de que tal opción nunca
existiera en otro contexto. No se extraen algoritmos, coeficientes, tablas,
observables ni datos del proveedor.

[La ficha #71](pvt-fractured-linear-pss.md) y
[la ficha #86](pvt-fractured-rectangle-pss.md) completan los dos subcasos del
contrato independiente siguiente, con las comprobaciones enlazadas. Siguen
siendo una entrega parcial respecto de la casilla general: no implementan las
curvas tipo transitorias ni certifican los casos originales. Esta revisión no
cambia TODO, APIs ni el alcance de las fichas previas.

## Qué está documentado y qué no se deduce

| Evidencia | Afirmación que sostiene | Inferencia que no sostiene |
| --- | --- | --- |
| Inventario descriptivo original: fila de pronóstico físico | Hay familias vertical, fracturada y horizontal y matrices de alcance declarado. | Que cada familia deba cubrir toda penetración parcial, azimut o frontera imaginable. |
| Auditoría descriptiva por rama | Las curvas tipo y el balance cerrado PSS son rutas distintas; un cotejo de una ruta no prueba la otra. | Que una resistencia PSS constante sustituya un núcleo transitorio. |
| Descripción de geometría/PVT y suplemento de curvas tipo | Las variantes geométricas descritas incluyen cambios de forma/frontera y anisotropía; los alcances de series directas y pronósticos integrados difieren. | Que «rectangular» signifique necesariamente fractura de longitud menor que el bloque, ni que la lista defina una penetración parcial en altura. |
| Ficha #71 | Dos losas iguales cerradas y fractura ideal de presión uniforme; perfil lineal PSS declarado. | Un rectángulo con drenaje parcial, presión variable dentro de la fractura o difusión transitoria. |
| Ficha #86 | Un rectángulo cerrado completo, fractura finita en conductividad, pozo central, dos caras y dos alas; acoplamiento matriz–fractura en PSS. | Una fractura que termina antes del límite, altura parcial o bilineal temprano. |
| Exclusiones de #71/#86 | Identifican lo que esos módulos no cubren. | Una obligación histórica de implementar cada exclusión para aceptar su contrato independiente. |

Fuentes descriptivas originales consultadas, fijadas al commit
`47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef` del archivo de investigación:
[inventario](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/INVENTARIO-RECUPERACION.md),
[auditoría de cobertura](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/dca-consolidated/docs/coverage-audit.md),
[contrato geométrico descriptivo](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/pvt-geometry-validation/docs/geometry-contract-current.md),
[suplemento TypeCurve](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/pvt-geometry-validation/docs/typecurve-validation.md)
y [descripción de la etapa posterior](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/horizontal-numerics/README.md).
Sus afirmaciones se usan solo para clasificar alcance. No se presentan como
oráculos numéricos nuevos ni se mezclan informes iniciales con el cierre posterior.
El contrato y las pruebas que siguen son autocontenidos en petro-methods; no
necesitan acceso al archivo histórico para ejecutarse.

## Familias y significados de penetración

La [geometría vertical](pvt-vertical-pss.md) designa aquí un **pozo vertical**;
una fractura vertical no convierte al pozo fracturado en ese modelo radial.
La [geometría horizontal](pvt-horizontal-pss.md) designa un **pozo horizontal**;
su nota sobre entrada restringida no es un requisito trasladable a fracturas.
Estas familias tienen casillas diferentes (TODO.md:89/90/91 en la base citada).
Tampoco el [pozo vertical en rectángulo](pvt-vertical-rectangle.md) acredita una
fractura rectangular por compartir la forma del contorno.

«Penetración parcial» necesita como mínimo dos precisiones: menor altura de
fractura que espesor del estrato, o menor longitud en planta que la dimensión
correspondiente del bloque. Son problemas diferentes. #86 declara altura
completa y longitud que alcanza ambos extremos sellados. #71 solo acredita
su geometría de dos losas por A y L; al reducir #86 al límite ideal se identifica
A=2Hh por cara. No se reinterpreta A como un rectángulo parcialmente drenado.
Ninguna de esas exclusiones demuestra que una variante parcial formase parte
de los cotejos originales.

## Contrato independiente aceptable con #71/#86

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
instalado. Ya existe la implementación y evidencia para ambos subcasos; no es
necesario inventar penetración parcial para completar ese criterio. La prueba
por mallas demuestra convergencia con el error declarado en #86, no precisión
de tabla ni aceptación de campo. La composición de tasa variable con el tanque
es una aproximación de forma PSS, no difusión transitoria exacta ni una predicción
del comienzo de PSS.

## Laguna confirmada y siguiente experimento, si se amplía el objetivo

La laguna documentada frente a la familia histórica amplia incluye **régimen
transitorio**; no se ha demostrado que la variante esencial faltante sea
penetración parcial. Para exigir esta última haría falta un contrato descriptivo
que identificase cuál de las dos penetraciones, sus fronteras, magnitudes medidas
y normalización, además de un oráculo independiente. No se presupone tal contrato.

Un siguiente experimento concreto, separado del cierre anterior, podría estudiar
una fractura de conductividad finita y altura completa, medio limitado a su
longitud en planta e infinito normal a ella, con tasa total constante, estado
inicial uniforme, puntas sin flujo y almacenamiento de fractura despreciado.
Es el problema del apéndice A de [Luo et al. (2018), ecuación 1/A-21](https://doi.org/10.1016/j.petrol.2017.11.053),
cuya formulación pública en Laplace está disponible en HTML; el PDF editorial
no fue accesible en la investigación #86. No es un rectángulo cerrado PSS.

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
No se reutiliza ni se repite el experimento Wd.

## Estado de entrega de esta revisión

Solo síntesis de contratos y enlaces a pruebas existentes: sin algoritmos,
fixtures nuevos, dependencias, cambios de APIs ni modificación de TODO. El PR
registra base, SHA, digest de wheel y ejecución de la suite y ejemplos públicos
instalados fuera del checkout con Python -I. Es una regresión del paquete actual,
no validación de las variantes excluidas o del experimento propuesto.
