# Volumen de gas por composición: Peng–Robinson original (1976)

Contrato independiente: `petro_methods._kernels.pvt.gas_composition_eos`. Calcula Z y
volumen molar de una composición suministrada, bajo el supuesto explícito del
llamador de gas homogéneo. Solo acepta una raíz real separada numéricamente.
No determina fase, estabilidad, equilibrio, punto de rocío ni flash. Una raíz
única de la cúbica no certifica estabilidad ni que el estado sea gaseoso.

## Fuentes y formulación

Peng, D.-Y. y Robinson, D. B., *A New Two-Constant Equation of State*, Industrial
& Engineering Chemistry Fundamentals 15(1), 59–64 (1976),
[DOI original](https://doi.org/10.1021/i160057a011),
[copia visual del artículo](https://www.slideshare.net/slideshow/peng-amp-robinson-1976/67750123).
Se inspeccionó visualmente p. 60: ecuaciones 4–10, 12–13, 17–18 y 20–22.
La [especificación oficial NIST TDE](https://trc.nist.gov/TDE/Help/TDE103b/Model_Fitting_Control_Center/Activity_Coefficient_Model_Fitting/BinaryEOS-Peng-Robinson.htm)
confirma coeficientes y regla de mezcla simétrica. Se implementa la formulación
original no trasladada, sin cambios posteriores de alfa ni de volumen.

Para cada componente, con `Tr_i=T/Tc_i`:

```
kappa_i = 0.37464 + 1.54226*w_i - 0.26992*w_i²
alpha_i = [1 + kappa_i*(1 - sqrt(Tr_i))]²
a_i = 0.45724*(R*Tc_i)²*alpha_i/Pc_i
b_i = 0.07780*R*Tc_i/Pc_i
a = sum_i sum_j y_i*y_j*(1-k_ij)*sqrt(a_i*a_j)
b = sum_i y_i*b_i
A = a*p/(R*T)²; B = b*p/(R*T)
p = R*T/(v-b) - a/(v²+2*v*b-b²)
Z³ + (B-1)*Z² + (A-3*B²-2*B)*Z - A*B+B²+B³ = 0
v = Z*R*T/p
```

La implementación mezcla parámetros adimensionales equivalentes para cancelar R
antes de calcular A y B. Usa `R=0.00831446261815324 kPa m³/(mol K)`, producto
de las constantes SI exactas `k_B` y `N_A` dividido por 1000;
[NIST CODATA](https://physics.nist.gov/cgi-bin/cuu/Value?r=).
No hay estado estándar implícito. Los volúmenes corresponden a la presión y
temperatura absolutas entregadas, sin usar Zsc=1.

## API y datos obligatorios

```python
from petro_methods._kernels.pvt.gas_composition_eos import (
    PRComponent, PRInteraction, gas_volume_peng_robinson1976,
)

# Propiedades deliberadamente sintéticas; no son un catálogo de metano.
components = [PRComponent(
    name="HC-A", species_class="hydrocarbon", mole_fraction=1.0,
    critical_temperature_k=200.0, critical_pressure_kpa=4500.0,
    acentric_factor=0.01, source="Synthetic example, not field data",
)]
state = gas_volume_peng_robinson1976(
    components, interactions=[], pressure_kpa=1000.0,
    temperature_k=400.0, gas_phase_assumed=True,
)
assert abs(state.z_factor - 0.9910885702814650) < 2e-13
assert abs(state.molar_volume_m3_mol - 0.003296147547553673) < 2e-15
```

`PRComponent` exige nombre único, clase (`hydrocarbon`, `CO2`, `H2S` o `N2`),
fracción molar, Tc en K, Pc en kPa absolutos, factor acéntrico y referencia
`source` no vacía. No proporciona propiedades, pesos moleculares ni C7+.
La referencia se conserva como trazabilidad del llamador; la biblioteca no
comprueba la autenticidad ni la pertinencia física de esa referencia.

De 1 a 32 componentes; fracciones en [0,1], `math.fsum(y_i)==1.0` exactamente
en aritmética binaria. Se rechaza cualquier otra suma. No hay normalización;
el llamador debe hacer explícitamente cualquier cambio de composición.
Se validan también filas con fracción cero.

`interactions` es obligatorio, incluso para el caso puro (colección vacía).
Para **cada par distinto**, incluidas filas con fracción cero, se exige un
`PRInteraction(component_1, component_2, kij, source)`. Cada par se entrega
una sola vez, en cualquier orden; simetría impuesta, diagonal k_ii=0 por la
convención del parámetro puro. No se admiten pares diagonales, duplicados o
con nombres desconocidos. Un k_ij=0 exige entrega y referencia explícitas.
CO2, H2S y N2 conservan identidades separadas; no se infieren interacciones
entre ellos ni se les aplica corrección por ácido. Esta regla cuadrática no
es Kay ni Wichert–Aziz.

`PRGasVolume` es inmutable: contiene filas y pares ordenados por nombre,
p y T, A, B, Z, volumen molar m³/mol y `root_policy="unique_real_root"`.
Los números aceptados son `int`/`float` finitos, excluidos booleanos.

## Dominio implementado y selección de raíz

El sobre **numérico de esta API**, no un rango experimental de validación
universal para gases ácidos, exige:

- p, T, Tc_i, Pc_i positivos; `-0.5 <= w_i <= 0.5`.
- `-1 <= k_ij <= 1`, `0.2 <= T/Tc_i <= 5` para cada fila y
  `1+kappa_i*(1-sqrt(T/Tc_i)) > 0`.
- `1e-5 <= A <= 5` y `1e-5 <= B <= 0.5`.

La formulación permite usar parámetros explícitos de impurezas; la precisión
física depende de sus datos e interacciones. Los casos sintéticos verifican
la ecuación y el algoritmo, **no calibración de H2S/CO2/N2 ni aptitud de campo**.
No se garantiza éxito para todo punto del sobre: se rechazan estados con más
de una raíz real o mal condicionados.

Para coeficientes c2,c1,c0 de la cúbica mónica, se forman
`P=c1-c2²/3`, `Q=2*c2³/27-c2*c1/3+c0` y `D=(Q/2)²+(P/3)³`.
Si `abs(D)<=1e-12*max(abs((Q/2)²),abs((P/3)³),1e-30)`, se rechaza por
ambigüedad numérica. Si D<0 se rechaza por raíces múltiples. Para D positivo
se acota la raíz entre B y `1+max(abs(c2),abs(c1),abs(c0))` (cota de Cauchy),
se verifican signos y se biseca hasta 100 pasos o estancamiento de float.
Se exige separación `Z-B>1e-10*max(1,Z)`, pendiente de la cúbica >1e-8 y
residuo relativo a la suma absoluta de términos <=1e-13. Esta política no
selecciona automáticamente una rama líquida o gaseosa en coexistencia.

`GasCompositionEOSError(ValueError)` expone `code` y `field`. Códigos:
`INVALID_NUMBER`, `INVALID_TEXT`, `INVALID_COLLECTION`, `INVALID_COMPONENT`,
`DUPLICATE_COMPONENT`, `UNSUPPORTED_SPECIES`, `SPECIES_MISMATCH`,
`SUM_NOT_ONE`, `INVALID_INTERACTION`, `INVALID_PAIR`, `DUPLICATE_PAIR`,
`MISSING_PAIR`, `OUTSIDE_DOMAIN`, `GAS_ASSUMPTION_REQUIRED`,
`AMBIGUOUS_ROOT`, `NON_UNIQUE_ROOT`, `NUMERICAL_FAILURE`.

## Casos y límites de evidencia

[Fixture JSON portátil](cases/pvt-gas-composition-eos.json): cinco casos,
puro, diluido y mezcla sintética con las tres impurezas; dos estados de la
misma mezcla usan referencia **elegida** 100 kPa/300 K. El oráculo usa Decimal
90 cifras, parámetros dimensionales y bisección de la ecuación p(v), sin
usar la cúbica ni el algoritmo de producción. La prueba lo reproduce.
Incluye Z, v, A y B con cadenas decimales para evitar pérdida de precisión.

Las pruebas cotejan además una malla de p/T, reducción pura y a fracción cero,
invariancia de permutación, un límite espinodal construido independientemente
con Decimal y rechazos de datos, pares y dominio. Un cociente de volúmenes de
la misma composición demuestra cómo obtener volumen de yacimiento/volumen de
referencia sin asumir Z de referencia; una masa molar sintética explícita
comprueba rho=M/v. No se añade API de Bg ni densidad ni se llama a módulos
validados solo para gas dulce.

La casilla `Propiedades de gas por composición, con impurezas en los rangos
cotejados.` sigue **parcial**. Faltan una validación física de parámetros y
estados de mezclas reales, viscosidad ácida y las demás propiedades compuestas
no verificadas. No hay corrección Wichert–Aziz, viscosidad Lee para gas ácido,
flash, estabilidad, derivadas ni paridad con selectores históricos. No se
modifican los módulos de Kay, gas por gravedad, Kareem, transporte ni agua.
