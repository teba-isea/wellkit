# Comparaciones independientes del estado PR por composición

Se contrasta `gas_state_peng_robinson1976` con **ocho puntos experimentales
publicados**, conservados en el [fixture portátil](cases/pvt-gas-composition-evidence.json).
No se cambia la API ni se ajusta ningún parámetro. Es una comparación puntual
con un modelo basal explícito; los resultados no establecen un dominio
continuo de precisión ni validación de campo.

## Fuentes de las mediciones

Se utiliza la extracción oficial NIST/TRC ThermoML de artículos originales:

- Chamorro et al. (2006), CH4/N2, *J. Chem. Thermodyn.* 38, 916–922,
  [DOI](https://doi.org/10.1016/j.jct.2005.10.004),
  [registro NIST](https://trc.nist.gov/ThermoML/10.1016/j.jct.2005.10.004.html),
  [XML](https://trc.nist.gov/ThermoML/10.1016/j.jct.2005.10.004.xml).
- Liu et al. (2018), CH4/CO2, *J. Chem. Eng. Data* 63, 4368–4380,
  [DOI](https://doi.org/10.1021/acs.jced.8b00433),
  [registro NIST](https://trc.nist.gov/ThermoML/10.1021/acs.jced.8b00433.html),
  [XML](https://trc.nist.gov/ThermoML/10.1021/acs.jced.8b00433.xml).
- Gonzalez Perez et al. (2016), CH4/H2S, *Fluid Phase Equilib.* 427, 371–383,
  [DOI](https://doi.org/10.1016/j.fluid.2016.08.002),
  [registro NIST](https://trc.nist.gov/ThermoML/10.1016/j.fluid.2016.08.002.html),
  [XML](https://trc.nist.gov/ThermoML/10.1016/j.fluid.2016.08.002.xml).

Los valores se leen del XML, no de curvas ni OCR. No se afirma haber
inspeccionado las tablas originales de los tres artículos. NIST es una
extracción curada que puede contener errores; su [descripción del archivo](https://trc.nist.gov/ThermoML/)
explica esta limitación. Cada punto guarda DOI, URL, SHA256 del XML completo,
número `PureOrMixtureData`, índice `NumValues` contado desde 1 y valores
originales como cadenas decimales. Solo se incluyen ocho filas, no tablas
extensas. No se requieren red, XML originales ni software externo para las
pruebas del repositorio.

La propiedad es `Mass density, kg/m3`; las variables son fracción molar,
`Temperature, K` y `Pressure, kPa` (presión absoluta termodinámica). En los
tres conjuntos elegidos la fase está etiquetada `Gas`. Se conserva esa
etiqueta como metadato de la fuente: no es una certificación propia de
estabilidad ni un resultado de flash. `U` abajo es la incertidumbre expandida
de densidad registrada por el compilador NIST (nivel de confianza 95 %).

## Parámetros fijados y selección

Se fijan antes de calcular las desviaciones: k_ij=0 explícito para cada
binario; no es un valor calibrado ni una recomendación para gas ácido.
No se usan parámetros ajustados por los autores a los puntos de prueba.
La formulación y selección de raíz son las de la
[EOS aceptada](pvt-gas-composition-eos.md) y del
[estado aceptado](pvt-gas-composition-state.md).

Las constantes de entrada siguientes son una elección pública, redondeada,
de las tablas `Fluid Information` de la documentación oficial de CoolProp;
son datos de configuración del ensayo, no un nuevo catálogo incorporado a
la biblioteca. No se instala ni ejecuta CoolProp y sus predicciones no son
el oráculo experimental. En particular, estos factores acéntricos se toman
de esa documentación, **no** se atribuyen a una medición primaria nueva ni
se deducen de una gráfica del original PR.

| Componente y fuente de parámetros | Tc K | Pc kPa abs | w | M g/mol |
|---|---:|---:|---:|---:|
| [CH4](https://coolprop.org/fluid_properties/fluids/Methane.html) | 190.564 | 4599.2 | 0.01142 | 16.0428 |
| [N2](https://coolprop.org/fluid_properties/fluids/Nitrogen.html) | 126.192 | 3395.8 | 0.0372 | 28.01348 |
| [CO2](https://coolprop.org/fluid_properties/fluids/CarbonDioxide.html) | 304.1282 | 7377.3 | 0.22394 | 44.0098 |
| [H2S](https://coolprop.org/fluid_properties/fluids/HydrogenSulfide.html) | 373.1 | 8999 | 0.1005 | 34.08088 |

Estas páginas citan las formulaciones originales de Setzmann–Wagner,
Span et al., Span–Wagner y Lemmon–Span respectivamente. No se confunden sus
EOS de referencia con PR. Los resultados dependen de las constantes y del
k_ij declarado; no se ha hecho análisis de sensibilidad o propagación de
incertidumbre de esos parámetros.

Regla de selección independiente del resultado: primer conjunto XML
etiquetado `Gas`; ordenar las composiciones distintas de su variable 1;
usarlas todas si hay hasta tres y, si hay más, tomar primera, índice
`len//2` y última. Para cada composición, tomar la primera fila en orden
XML con p>=3000 kPa y T>=300 K (T>=290 K para H2S). El resultado es 2, 3 y
3 filas respectivamente. La regla se fijó antes de evaluar PR y no se
eliminaron puntos por su desviación. No es una muestra estadística.

Para componer el estado se elige referencia **de cálculo** 100 kPa abs y
400 K, igual composición; se resuelve su propia raíz. No es un estándar de
industria implícito. No se validan experimentalmente Bg o Cg con estas
mediciones de densidad.

## Resultados reproducibles

`delta_rho = 100*(rho_PR/rho_exp - 1)`. Todas las filas superan los controles
numéricos del contrato, incluidas ambas raíces y el margen de condicionamiento.
`x` es fracción de la impureza indicada; la fracción de CH4 es 1-x.

| Punto (dataset/fila XML) | Impureza x | T K | p kPa abs | rho exp kg/m³ | U kg/m³ | rho PR kg/m³ | delta rho % |
|---|---:|---:|---:|---:|---:|---:|---:|
| N2 (2/97) | 0.20002 | 300.002 | 6904.71 | 55.4385 | 0.0136 | 56.66401 | +2.21058 |
| N2 (2/204) | 0.10016 | 300 | 8009.69 | 61.8592 | 0.0151 | 63.36830 | +2.43957 |
| CO2 (1/1) | 0.0998 | 313.17 | 3002 | 22.748 | 0.178 | 23.11365 | +1.60741 |
| CO2 (1/85) | 0.6015 | 313.13 | 4002 | 56.419 | 0.281 | 58.82680 | +4.26772 |
| CO2 (1/142) | 0.8988 | 313.1 | 4001 | 75.134 | 0.342 | 78.06813 | +3.90519 |
| H2S (1/468) | 0.2860 | 293.29 | 3489 | 33.95 | 0.81 | 34.94032 | +2.91700 |
| H2S (1/319) | 0.1803 | 293.33 | 3440 | 30.85 | 0.77 | 30.51377 | −1.08989 |
| H2S (1/139) | 0.1315 | 293.19 | 3396 | 30.35 | 0.76 | 28.43308 | −6.31604 |

En siete de ocho puntos, `abs(rho_PR-rho_exp)>U` registrada. No se declara
acuerdo dentro de incertidumbre experimental. El cambio de signo y la
magnitud de los errores de H2S tampoco se ocultan mediante ajuste posterior.

Las pruebas ejecutan la entrada pública, reproducen la densidad basal y la
desviación con aritmética Decimal, verifican composición/procedencia/unidades
y dejan explícito que el Z deducido de densidad experimental usa la misma M.
Ese Z deducido no es una medición independiente adicional. Las tolerancias
de regresión numérica no son tolerancias de aceptación física.

## Evaluación de viscosidad y brechas

Hay evidencia primaria relevante, pero no una implementación nueva verificada
en esta entrega:

- Humberg et al. (2018), [DOI 10.1016/j.jct.2018.01.015](https://doi.org/10.1016/j.jct.2018.01.015),
  [NIST](https://trc.nist.gov/ThermoML/10.1016/j.jct.2018.01.015.html):
  datos de N2/CO2 entre 253.15 y 473.15 K y hasta 2 MPa, y un modelo Enskog
  modificado. Es un candidato para comparación futura de ese binario;
  no aporta por sí solo validación de CH4/H2S ni de alta presión de yacimiento.
  No se implementan coeficientes a partir del resumen.
- Vogel (2011), [DOI 10.1021/je200371n](https://doi.org/10.1021/je200371n),
  [NIST](https://trc.nist.gov/ThermoML/10.1021/je200371n.html):
  mediciones a baja densidad de CH4 y H2S **puros**, 292–682 K. No constituyen
  una ley de mezcla validada. La existencia de una correlación de H2S puro,
  [Quiñones-Cisneros et al. (2012)](https://doi.org/10.1021/je300601h),
  tampoco cierra esa brecha.
- Wilke (1950), [DOI 10.1063/1.1747673](https://doi.org/10.1063/1.1747673):
  candidato de mezcla diluida con viscosidades puras explícitas. El PDF del
  editor no fue accesible en esta sesión y no se verificaron visualmente sus
  ecuaciones/tablas originales. No se convierte una reproducción secundaria
  en implementación ni se extrapola a alta presión.

No se reutiliza Lee de gas dulce. Sigue abierta una correlación de viscosidad
con fórmula primaria inspeccionada, viscosidades puras consistentes y un
oráculo de mezcla independiente en composición/T/p delimitados.

La casilla `Propiedades de gas por composición, con impurezas en los rangos
cotejados.` permanece **parcial**. Se han cotejado estos ocho estados binarios
con sus desviaciones, no un intervalo continuo ni una mezcla ternaria
CH4/CO2/N2 o con las tres impurezas simultáneas. Faltan validación empírica
más amplia de rho/Z y de Bg/Cg, viscosidad de mezcla, estabilidad y equilibrio;
no se promete aptitud de campo ni paridad con selectores históricos.
