# pvt-oil-equilibrium

## Estado parcial y procedencia verificable

Contrato `pvt-oil-equilibrium/v1`: Pb, Rs y Bo de petróleo negro usando un solo conjunto de ecuaciones publicado, Standing tal como está presentado en McCain (1991). Por encima de Pb, Bo exige compresibilidad isotérmica constante **suministrada**, no correlacionada por este módulo. **La capacidad PVT de petróleo queda parcial y abierta:** faltan correlaciones coherentes de co y viscosidad, y no se declara validación física sobre muestras reales.

Base `8a43265166db5e4d57499dc8de690162d7f344f6`. Cubre parcialmente la línea exacta, conservada sin editar:

```text
TODO.md:85: - [ ] Correlaciones PVT de petróleo en los dominios cotejados.
```

Fuente consultada: W. D. McCain Jr., *Reservoir-Fluid Property Correlations—State of the Art*, SPE Reservoir Engineering, mayo de 1991, SPE 18571, pp. 266–272, [PDF público TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf). SHA256 del PDF leído: `eef2e2e679e3cf56b9c73d656164d659def29559a282bbae347fe06ecc6582dd`.

Se descargó y renderizó el PDF, comprobando **visualmente** p.266, ecuaciones 2–5; p.267, ecuación 6; pp.268–269 para referencia estándar del gas; pp.271–272 para nomenclatura, conversión API y referencia 4 (Standing). No se usó OCR como única base para coeficientes. La implementación transcribe matemática pública, sin copiar software ni datos ajenos. El PDF no contiene un ejemplo numérico trabajado de petróleo que se haya podido usar como punto publicado; las expectativas son sintéticas de alta precisión. No se incorporan el PDF o sus imágenes al paquete.

## Ecuaciones y conjunto coherente

Con T en °F, presión en psia, Rsb/Rs en scf/STB, gravedad de gas relativa al aire y gravedad de aceite de tanque:

```text
Cpb = (Rsb/gas_gravity)^0.83 * 10^(0.00091*T - 0.0125*API)
Pb = 18.2 * (Cpb - 1.4)
oil_gravity = 141.5/(131.5+API)
```

La inversión algebraica de las mismas ecuaciones, sin introducir otro exponente aproximado, da:

```text
Rs(p) = gas_gravity * [(p/18.2+1.4)*10^(0.0125*API-0.00091*T)]^(1/0.83)
Cbo = Rs * sqrt(gas_gravity/oil_gravity) + 1.25*T
Bo_saturated = 0.9759 + 0.000120*Cbo^1.2
```

Bo en RB/STB. Se conserva `1/0.83`, en vez de sustituirlo por 1.2048, para que Pb/Rs sean la misma pareja matemática. No se mezcla la variante con otros coeficientes de Bo que aparece en algunas fuentes secundarias.

Por encima de Pb, se usa la ecuación 6 con Bob calculado con Rsb:

```text
Bo = Bob * exp(-co*(p-Pb))
Rs = Rsb
```

co debe representar un coeficiente isotérmico constante sobre todo el intervalo [Pb,p], en psi^-1. No se evalúa una correlación de co ni se introduce la compresibilidad de otra familia. El llamador debe justificar el dato; un valor local aislado no equivale automáticamente al coeficiente constante del intervalo. Se admite co=0 como límite explícito de contracción nula, sin inferirlo por ausencia de dato.

La derivación y los casos comprueban las ecuaciones, no prometen exactitud de laboratorio ni los errores empíricos citados en otros contextos. Para un fluido real sigue siendo necesaria evidencia de que es un petróleo negro y de que las hipótesis de equilibrio y gravedad de gas son aplicables.

## Condiciones estándar y rangos: distinción explícita

El papel fija 14.65 psia y 60 °F en sus relaciones de volumen estándar del gas. Este contrato adopta y exige **literalmente esa convención declarada** para scf/STB y la referencia de tanque. No convierte datos a otra base, ni considera equivalentes 14.65, 14.7 o una atmósfera exacta. El PDF no demuestra por separado las condiciones de todas las muestras originales de Standing; no se afirma una recalibración de esos datos ni intercambiabilidad de bases. Esta limitación forma parte del estado parcial.

La restricción superior **T<=325 °F** de las ecuaciones 2–5 está explícita y fue comprobada en p.266. Para reducir el dominio numérico de este primer contrato se adopta además esta ventana operativa:

| Entrada/resultado | Ventana de esta API |
| --- | --- |
| T | 100..325 °F, ambos incluidos. |
| API de tanque | 16.5<=API<45. |
| Gravedad de gas (aire=1) | 0.59..0.95. |
| Rsb | 20..1425 scf/STB. |
| Presión solicitada y Pb calculado | 130..7000 psia. |
| co suministrado | 0..0.001 psi^-1. |

**Salvo el techo térmico señalado, estos límites son una política acotada de aceptación de v1, no una afirmación de que McCain publicó o validó todos esos rangos ni todas sus combinaciones.** No se ha verificado en la fuente primaria la tabla completa de calibración original. La etiqueta black_oil y el techo API tampoco diagnostican por sí solos el fluido. El Pb resultante debe caer en su ventana además de cumplir cada entrada individual. Rs por debajo de Pb puede ser menor que el Rsb mínimo de entrada; no se fuerza ni se recorta a 20.

No se extrapola fuera de esta ventana ni se estima automáticamente una propiedad faltante. No se admiten petróleo volátil, condensado, corrección composicional, gas libre de otro estrato/capa ni calibración con Pb medido. Rsb debe incluir el gas de tanque además del separador; no se infiere de un GOR de producción que omita una corriente.

## API y declaración de estado

```python
from petro_methods._kernels.pvt.oil_equilibrium import bubblepoint_pressure, oil_equilibrium

fluid = {
    "fluid_kind": "black_oil",
    "temperature_f": 180,
    "stock_tank_api": 35,
    "gas_specific_gravity": 0.75,
    "solution_gor_at_bubblepoint_scf_stb": 600,
    "standard_pressure_psia": 14.65,
    "standard_temperature_f": 60,
    "units": {
        "pressure": "psia", "temperature": "degF", "solution_gor": "scf/STB",
        "formation_volume_factor": "RB/STB", "gas_gravity": "air=1",
        "oil_gravity": "API", "compressibility": "1/psi",
    },
}
pb = bubblepoint_pressure(fluid)  # aproximadamente 2463.011016023688 psia
at_pb = oil_equilibrium(fluid, pressure_psia=pb, phase="bubblepoint")
below = oil_equilibrium(fluid, pressure_psia=1000, phase="saturated_oil_with_free_gas")
above = oil_equilibrium(fluid, pressure_psia=4000, phase="undersaturated_oil",
                        above_pb_compressibility_per_psi=1.2e-5)
```

`fluid` debe tener exactamente los campos del ejemplo y el diccionario completo de unidades. Todas las cantidades son `int`/`float` Python finitos interpretados como binary64; bool, string numérico y None no son números válidos. Las cadenas se comparan literalmente. No hay conversión implícita de psig a psia, °R/°C a °F o volúmenes estándar a otra base. Presiones siempre **absolutas**.

El estado se declara respecto del **Pb correlacionado devuelto por este módulo**, sin tolerancia que mueva presiones entre ramas:

- p<Pb: `phase="saturated_oil_with_free_gas"`. Se invierte Rs y se calcula Bo del líquido saturado. No se devuelve volumen de la fase gas.
- p==Pb en binary64: `phase="bubblepoint"`. Rs es exactamente el Rsb suministrado y Bo es Bob.
- p>Pb: `phase="undersaturated_oil"`. Rs permanece exactamente Rsb y se exige `above_pb_compressibility_per_psi` para Bo.

Un estado declarado incompatible es error; no se infiere el tipo de fluido ni se reemplaza el estado real por el modelo. Para probar exactamente Pb, usar el float del helper; el redondeo de un Pb calculado externamente puede caer en otra rama. En p<=Pb no se acepta co suministrado que no participaría en la operación. Todo dato no finito se rechaza antes de esas ramas.

## Salida, errores y orden

`bubblepoint_pressure` devuelve float en psia. `oil_equilibrium` devuelve un diccionario nuevo con exactamente: `correlation`, `bubblepoint_pressure_psia`, `solution_gor_scf_stb`, `formation_volume_factor_rb_stb`, `pressure_psia`, `temperature_f`, `phase`, `units`, `standard_conditions` y `compressibility_source` (None en/bajo Pb; `caller_supplied_constant_isothermal` arriba). `correlation` identifica `standing_as_printed_mccain_1991_eq2_6`. No hay co estimado ni viscosidad. Entradas sin mutación y diccionarios anidados independientes.

Orden: estructura de fluido; declaración black_oil; unidades; tipos/finitud de todos sus números; estándar; rangos; presión/co suministrados; sus rangos; Pb y su rango; fase; co obligatorio/no utilizado; Rs/Bo y finitud/positividad de salida. El helper termina tras Pb. Rechazo sin salida parcial.

| Código | Condición |
| --- | --- |
| `INVALID_FLUID` | Campos o estructura inválidos. |
| `UNSUPPORTED_FLUID` | Declaración distinta de black_oil. |
| `UNIT_MISMATCH` | Unidades incompatibles o incompletas. |
| `INVALID_NUMBER` | Tipo no numérico admitido, incluidos bool/null. |
| `NON_FINITE_INPUT` | Entrada no finita o no representable en binary64. |
| `STANDARD_CONDITION_MISMATCH` | Base estándar distinta de 14.65 psia/60 °F. |
| `OUTSIDE_DOMAIN` | Entrada, Pb o co fuera de ventana declarada. |
| `PHASE_MISMATCH` | Estado incompatible con la rama exacta de Pb. |
| `MISSING_COMPRESSIBILITY` | p>Pb sin co suministrado. |
| `UNUSED_COMPRESSIBILITY` | p<=Pb con co que no se usaría. |
| `NON_FINITE_RESULT` | Resultado no finito o no positivo. |

Clase propia `OilEquilibriumError(ValueError)` con `code` y `field`. Ventanas acotadas evitan potencias enormes; fuera de dominio se rechaza antes de aritmética de correlación. No se cambia ningún otro módulo PVT ni exportación común.

## Aceptación sintética y pendientes

[Fixture](cases/pvt-oil-equilibrium.json): 12 casos con `contract`, `status: partial`, `cases`, operación helper/equilibrio y expectativas numéricas/error. Valores de referencia calculados con Decimal a 100 dígitos usando logaritmos/exponenciales, independientes de la evaluación float por potencias de la implementación. Cobertura: Pb, Rs/Bo bajo Pb, presión inferior de ventana, Bo arriba con co explícito y co=0, T=325, API inferior, co faltante, fase incorrecta, co no utilizado, estándar y límite API.

Pruebas públicas adicionales: inversión de Rs a presiones construidas independientemente para Rs=100,300,550; Bo Decimal; continuidad en Pb y floats adyacentes por un ULP; ramas sin tolerancia; Rs constante arriba y Bo decreciente con co>0; monotonicidad bajo Pb; unidades psig/°R incompatibles; estándar explícito; tipos/no finitos, combinaciones cuyo Pb cae fuera de ventana, no mutación y propiedad de metadatos. Tolerancia relativa numérica <=2e-12, metadatos y Rs en/arriba de Pb exactos.

Wheel instalada sin dependencias en venv limpio, importación con `Python -I` fuera del checkout y suite completa; SHA y hash wheel registrados en PR. Sin datos reales ni ejemplo numérico publicado de petróleo verificado. Quedan pendientes: co correlacionado, viscosidad, verificación primaria más amplia de bases/rangos de calibración, puntos de laboratorio y extensión fuera de ventana. La casilla PVT de petróleo permanece **parcial**, sin afirmar cierre por estas tres propiedades.
