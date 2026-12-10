# Transporte de gas seco/dulce: densidad, viscosidad y Cg

## Estado y alcance

Implementadas tres API independientes en `petro_methods._kernels.pvt.gas_transport`:
densidad por gas real con Z impuesto, viscosidad de Lee–Gonzalez–Eakin (variante
original 1966, ecuaciones 6–9) y Cg con derivada impuesta a T y composición fijas.
No se modifican `gas_gravity.py`, `gas_z.py`, agua ni sus fixtures aceptadas.

Son avances de «Propiedades de gas a partir de gravedad específica». Se cubren
estas magnitudes en el contrato acotado; la casilla amplia no se marca: quedan
otras familias/rangos y una preparación autónoma de Cg por derivada de un modelo
validada. No se recuperan selectores ni se garantiza paridad o aptitud de campo.
Composición e impurezas son otra capacidad y no se implementan aquí.

## Fuentes originales y versión

1. Lee, A.L., Gonzalez, M.H. y Eakin, B.E., *The Viscosity of Natural Gases*, JPT
   18(8), 997–1000 (1966), [DOI](https://doi.org/10.2118/1340-PA).
   Se leyó el [original reproducido públicamente](https://www.academia.edu/29781399/The_Viscosity_of_Natural_Gases)
   y se inspeccionó visualmente el [recorte de las ecuaciones 6–9](https://figures.academia-assets.com/50234255/figure_002.jpg).
   La [transcripción pública del mismo original](https://es.scribd.com/document/1065675256/1966-natural-gas-viscosity)
   permite contrastar nomenclatura y alcance. No se infieren coeficientes de texto
   ambiguo: el recorte distingue 9.4, 0.02, 209, 19, 986 y los restantes.
   Es la variante ajustada con densidades estimadas descrita en ese artículo, no
   las ecuaciones 2–5 ni un refit posterior de otros autores.
2. Londono, Archer y Blasingame, *Simplified Correlations for Hydrocarbon Gas
   Viscosity and Gas Density*, SPE 75721 (2002),
   [original TAMU](https://blasingame.engr.tamu.edu/0_TAB_Public/TAB_Publications/SPE_075721_%28Londono%29_Gas_Density_y_Viscosity.pdf),
   p. 2, documenta la ecuación de densidad y R=10.732 en unidades de campo. Sus
   coeficientes de viscosidad 9.379/0.01607/etc. no se mezclan con Lee 1966.
3. McCain (1991), SPE 18571, [original TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf),
   ecuación 20 y definición 33a/identidad 34, fundamenta gas real y Cg. Se usa la
   definición isoterma, no una derivada de Kareem inferida o aproximada por defecto.

Solo se implementan ecuaciones publicadas mediante código nuevo y casos sintéticos;
no se incorporan código, datos o binarios de un proveedor de software.

## Densidad y gravedad relativa

```python
from petro_methods._kernels.pvt.gas_transport import density_from_z
rho = density_from_z(pressure_psia=2500, temperature_rankine=640,
    z_factor=0.85, molar_mass_g_mol=21.75, dry_sweet_hydrocarbon_gas=True)
```

Salida `float` en lbm/ft³:

```text
rho = p M / (Z R T)
R = 10.732 psia ft³ / (lbmol °R)
```

p es presión absoluta en psia, T temperatura absoluta en °Rankine, Z adimensional.
M se suministra en g/mol, numéricamente igual a lbm/lbmol. Es masa molar, no gravedad
relativa ni densidad. Si se parte de gravedad respecto del aire, el llamador debe
proporcionar su convención de masa molar de aire y calcular M explícitamente. El
caso compuesto elige Mair=29 g/mol y gamma=.75, de donde M=21.75 g/mol; no existe un
valor de Mair oculto en la función.

Los cuatro números deben ser finitos y estrictamente positivos. La identidad de
gas real no añade un dominio empírico propio; el llamador aporta Z válido a T,p y
establece la fase gas. R se fija con el redondeo publicado indicado: no se afirma
que sea la constante universal exacta. No se requieren condiciones estándar porque
no se entrega un cociente de volúmenes estándar. La evaluación separa exponentes y
mantisas para evitar productos intermedios desbordados que se cancelan.

## Viscosidad original Lee 1966

```python
from petro_methods._kernels.pvt.gas_transport import viscosity_lee1966
mu_cp = viscosity_lee1966(pressure_psia=2000, temperature_rankine=650,
    molar_mass_g_mol=22, density_g_cm3=0.08, dry_sweet_hydrocarbon_gas=True)
```

```text
K = (9.4 + 0.02 M) T^1.5 / (209 + 19 M + T)
X = 3.5 + 986/T + 0.01 M
Y = 2.4 - 0.2 X
mu [micropoise] = K exp(X rho^Y)
mu [cP] = mu [micropoise] * 1e-4
```

T es absoluta en °Rankine, M en g/mol y rho en g/cm³, no lbm/ft³. El llamador
suministra densidad a la misma T,p, composición y fase; la función no predice una
segunda densidad. La presión solo comprueba el rango. No se convierten densidades
ni masas molares implícitamente.

El artículo estudia 100–340 °F y 100–8000 psia. Se admite ese rango T,p, con
559.67–799.67 °R inclusive y los límites de presión inclusivos. El contrato restringe
además M a 20–24 g/mol y rho a 0.01–0.30 g/cm³: es una envolvente conservadora de
uso de este porte para mezclas ligeras, no límites globales publicados de masa o
densidad. El artículo no declara un dominio independiente completo para M y rho;
no se pretende validar todo gas de gravedad alta ni todo producto cartesiano de
entradas. El llamador establece un gas ligero seco/dulce y densidad físicamente
coherente; las comprobaciones de rango no acreditan estabilidad de fase. No se
admiten valores fuera de esta envolvente aunque la fórmula dé un número.

La incertidumbre del ajuste empírico no se confunde con la tolerancia de cómputo.
No se promete la precisión publicada de mezclas específicas para una muestra nueva.

## Cg con derivada explícita suministrada

```python
from petro_methods._kernels.pvt.gas_transport import cg_from_z_derivative
cg = cg_from_z_derivative(pressure_psia=2500, z_factor=1.25,
    dz_dp_per_psi=0.0001, dry_sweet_hydrocarbon_gas=True)
```

Salida `float` en psi^-1:

```text
Cg = -(1/V) (dV/dp)_T = 1/p - (1/Z) (dZ/dp)_T
```

p absoluta en psia y Z deben ser positivos finitos; `dz_dp_per_psi` es finita y
puede ser negativa, cero o positiva. Es la derivada respecto de presión absoluta
en psi, a T absoluta, composición y cantidad de gas fijas. No es dZ/dPpr ni una
derivada a lo largo de un recorrido con temperatura variable. Si procede de
coordenadas reducidas, el llamador debe convertirla mediante Ppc explícitamente.
No se calcula una derivada de Kareem ni se usa un paso numérico oculto.

Solo se devuelve Cg positivo finito. Un valor no positivo se rechaza, sin recortarlo,
como incompatibilidad del resultado con este contrato de gas compresible estable;
no equivale a una demostración física de inestabilidad del gas real. Para restas
casi canceladas no se ofrece garantía especial de precisión relativa.

## Gas admitido, validación y rechazos

En las tres funciones `dry_sweet_hydrocarbon_gas` debe ser exactamente `True`: el
llamador afirma una fase gas hidrocarbura seca/dulce sin impurezas que requieran
correcciones. No se deduce composición, sequedad, dulzura ni fase desde gamma, M,
rho o Z. No se implementan CO2/H2S/N2/agua, flash, líquido o regímenes multifásicos.

Todos los argumentos son obligatorios y solo por nombre. Se validan primero todos
los tipos/finitud en el orden de cada firma, después positividad o intervalos, y
finalmente la afirmación de gas. Se aceptan `int`/`float` finitos, no booleanos.
`GasTransportInputError` hereda de `ValueError` y expone `code` y `field` estables.

| Código | Condición |
|---|---|
| `INVALID_NUMBER` | Tipo incorrecto, booleano, no finito o entero no convertible a float |
| `OUTSIDE_DOMAIN` | Campo no positivo o fuera del intervalo de viscosidad |
| `UNSUPPORTED_GAS` | Afirmación de gas distinta de True |
| `UNREPRESENTABLE_RESULT` | Resultado no finito o densidad/viscosidad redondeada a cero |
| `NONPOSITIVE_COMPRESSIBILITY` | Cg calculado <=0 |

Un argumento ausente o desconocido produce `TypeError`. El fallo es total, sin
estado global ni resultado parcial. Las salidas no añaden redondeo.

## Fixture sintético y aceptación

La [fixture portable](cases/pvt-gas-transport.json) contiene cuatro estados propios
de densidad, cuatro de viscosidad, tres de Cg y cinco rechazos. Un caso adicional
compone las API previas con masa molar de aire explícita y convierte densidad usando
1 lbm=0.45359237 kg y 1 ft=0.3048 m antes de llamar a viscosidad. No confunde rho con
gamma. El oráculo independiente usa Decimal de 80 dígitos: primero volumen molar
para densidad, forma logarítmica para viscosidad y expresión racional para Cg.
Tolerancia relativa 1e-12 (1e-11 para el caso compuesto con Z de la fixture anterior).

Cg se verifica además mediante derivada numérica del volumen de una isoterma
sintética Z=1+a p, donde Cg=1/[p(1+a p)], y con Z constante, Cg=1/p. Se prueban
unidades, densidad impuesta, límites y floats inmediatamente exteriores,
no finitos/booleanos, parámetros ausentes y desbordamientos. La comprobación es de
aritmética y contrato, no una validación experimental nueva ni datos de campo.

Se exige wheel en venv limpio fuera del checkout, importación confirmada con
Python -I, suite completa y ejemplo público. Queda pendiente una derivada de modelo
Kareem validada de forma autónoma; el contrato con derivada impuesta sí está
implementado. No se amplían los rangos anteriores ni se marca la casilla amplia.
