# Comparaciones independientes del estado PR por composición

Esta ficha describe cómo contrastar `gas_state_peng_robinson1976` con ocho
puntos publicados que el lector debe obtener por su cuenta. **No contiene
filas medidas, fixture experimental ni prueba distribuida con esas filas.**
Los fixtures del paquete permanecen exclusivamente sintéticos. Los resultados
agregados no establecen un rango continuo ni validación de campo.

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

La evaluación se realizó leyendo XML, no curvas ni OCR. No se afirma haber
inspeccionado las tablas originales de los tres artículos. NIST es una
extracción curada que puede contener errores; su [descripción del archivo](https://trc.nist.gov/ThermoML/)
explica esta limitación. Para reproducirla, el lector debe obtener los XML
desde esos enlaces oficiales, conservarlos en un directorio propio externo
al checkout y verificar los hashes siguientes (bytes del archivo completo):

| Artículo | SHA256 XML |
|---|---|
| CH4/N2, 2006 | `39e9fa7a4d33175ca26c1a9151ca15fdb928ab2bc253b17db6c77210af0e1166` |
| CH4/CO2, 2018 | `c716f937064ed26f6114f4d3c928f111014f2cd026a0adfd192f833e88c3a501` |
| CH4/H2S, 2016 | `c584e010d99cd8d58311f9939e5bfdfe6857a65d39a3c2b3163bf2c0fa6235bd` |

No se descarga nada automáticamente ni se agregan esos archivos a la suite
o a los fixtures. Un hash distinto requiere revisar la versión y los
selectores; no debe aceptarse silenciosamente como la misma evidencia.

La propiedad es `Mass density, kg/m3`; las variables son fracción molar,
`Temperature, K` y `Pressure, kPa` (presión absoluta termodinámica). En los
tres conjuntos elegidos la fase está etiquetada `Gas`. Se conserva esa
etiqueta como metadato de la fuente: no es una certificación propia de
estabilidad ni un resultado de flash. `U` es la incertidumbre expandida
de densidad registrada por el compilador NIST (nivel de confianza 95 %),
leída de cada punto aportado por el lector; aquí no se transcriben sus valores.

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

## Procedimiento con archivos aportados por el lector

Los selectores no contienen densidades ni coordenadas medidas:

| XML | `nPureOrMixtureDataNumber` | Índices `NumValues`, desde 1 |
|---|---:|---|
| CH4/N2 | 2 | 97, 204 |
| CH4/CO2 | 1 | 1, 85, 142 |
| CH4/H2S | 1 | 468, 319, 139 |

1. Verificar SHA256 y DOI del XML local. Procesar con
   `xml.etree.ElementTree`, usando el namespace
   `http://www.iupac.org/namespaces/ThermoML`. Seleccionar el conjunto por su
   número explícito, no por la posición de un elemento XML.
2. Confirmar `Property` número 1: `Mass density, kg/m3`, y `PhaseID/ePhase`
   igual a `Gas`. Comprobar `VariableID`: variable 1 es fracción molar,
   variable 2 temperatura K y variable 3 presión kPa. La fracción variable
   corresponde al componente `nOrgNum=1`: CH4 en N2/H2S y CO2 en el otro
   XML. Verificar la identidad en `Compound`, sin asumirla por el orden.
3. Leer exclusivamente las filas indicadas de la lista `NumValues`. Asociar
   cada `VariableValue` mediante `nVarNumber`; leer `nPropValue` de propiedad
   1 y su `CombinedUncertainty/nCombExpandUncertValue`. Comprobar el nivel
   de confianza 95 % en los metadatos de `Property`. Mantener las cadenas
   decimales originales en el experimento local del lector.
4. Construir las dos fracciones, x y `Decimal(1)-Decimal(x)`, según la
   identidad anterior. No normalizar ni redondear la composición. Crear
   `PRComponent` con las constantes de la tabla anterior y las fuentes
   explícitas; crear `ComponentMolarMass` para ambos componentes.
5. Llamar a `gas_state_peng_robinson1976` con `PRInteraction` explícito de
   k_ij=0 y fuente `Explicit zero-interaction baseline; not fitted`, p y T
   de cada fila, referencia 100 kPa/400 K y ambas afirmaciones de fase
   `True`. Registrar cualquier rechazo del contrato, sin cambiar parámetros
   o eliminar el punto para mejorar la comparación.
6. Calcular `delta_rho=100*(rho_PR/rho_exp-1)` y contar los puntos donde
   `abs(rho_PR-rho_exp)>U`. Agregar conteo y extremos; no guardar las filas
   obtenidas en `specs/cases`, en la suite ni en artefactos distribuidos.

No se incluye un descargador o script de experimento en el paquete. Este
procedimiento utiliza solo XML que el lector obtiene y proporciona de forma
explícita. No depende de red en pruebas, ni modifica dependencias o APIs.

## Resultados agregados y significado

En la evaluación de estos ocho puntos, todos superaron los controles
numéricos del contrato, incluidas ambas raíces y el margen de
condicionamiento. El intervalo de desviaciones de densidad fue
**−6.31604 % a +4.26772 %**. En **7 de 8** puntos la discrepancia absoluta
superó U registrada. No se declara acuerdo dentro de incertidumbre
experimental ni un rango físico validado. Las incertidumbres de parámetros
y composición no se propagaron; la comparación con U tampoco constituye
una prueba estadística de validación.

Solo se comparó densidad. Un Z deducido de densidad experimental y la misma
masa molar no sería otra medición independiente. No se validan Bg, Cg,
viscosidad ni estabilidad mediante esos resultados agregados. No se
redescriben las mediciones como datos sintéticos: permanecen fuera de los
fixtures y de la suite distribuida.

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
