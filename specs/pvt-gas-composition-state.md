# Estado de gas por composición con Peng–Robinson original

API: `petro_methods._kernels.pvt.gas_composition_state.gas_state_peng_robinson1976`.
Compone la EOS aceptada de [Peng–Robinson 1976](pvt-gas-composition-eos.md) con
masas molares de componente y un estado de referencia explícitos. Devuelve Z,
densidad, factor volumétrico Bg, dZ/dp y compresibilidad isotérmica Cg.
Ambos estados son gas homogéneo **supuesto por el llamador**; no se calcula
estabilidad, equilibrio ni flash. Una raíz única no demuestra fase gaseosa.

## Fuente y derivación

Peng y Robinson, *A New Two-Constant Equation of State*, I&EC Fundamentals
15(1), 59–64 (1976), [DOI](https://doi.org/10.1021/i160057a011),
[copia visual del original, p.60](https://www.slideshare.net/slideshow/peng-amp-robinson-1976/67750123):
Ec.5 (cúbica), 6–8 (A, B, Z), 9–10, 12–13, 17–18 y 20–22 (parámetros y
mezcla). La [especificación oficial NIST](https://trc.nist.gov/TDE/Help/TDE103b/Model_Fitting_Control_Center/Activity_Coefficient_Model_Fitting/BinaryEOS-Peng-Robinson.htm)
confirma la EOS dimensional, los coeficientes originales y la mezcla
cuadrática simétrica. No se usan Kay, Wichert–Aziz, Kareem ni Lee.

Las siguientes relaciones son derivaciones algebraicas de esa EOS, no una
nueva correlación empírica. A T y composición constantes, con propiedades
de componente y k_ij constantes respecto a p:

```
F = Z³ + (B-1)*Z² + (A-3B²-2B)*Z - AB+B²+B³ = 0
A' = A/p; B' = B/p
F_Z = 3Z² + 2(B-1)Z + A-3B²-2B
F_A = Z-B
F_B = Z² - (6B+2)Z - A+2B+3B²
dZ/dp = -(A*F_A + B*F_B)/(p*F_Z)
Cg = -(1/v)*(dv/dp) = 1/p - (1/Z)*(dZ/dp)
M = sum_i(y_i*M_i)
rho = (M/1000)/v
Bg = v_reservoir/v_reference
```

La implementación calcula primero `p*dZ/dp` y después
`Cg=(1-p*dZ/dp/Z)/p` para evitar dividir términos intermedios por p.
`math.fsum` reduce cancelación al formar la pendiente y el numerador.
No evalúa presiones desplazadas ni deriva fuera del dominio.

## Entradas, unidades y referencia

`components` e `interactions` tienen el contrato completo de la EOS base:
`PRComponent` exige fracción molar, Tc K, Pc kPa absolutos, factor acéntrico,
clase y referencia; `PRInteraction` exige k_ij y referencia para cada par,
incluso para CO2/H2S/N2 y ceros. Fracciones con `math.fsum(y)==1.0` exacto,
sin normalización. Se conservan las identidades de las tres impurezas.
La regla de mezcla es la de PR, sin corrección adicional por ácido.

`molar_masses` es obligatorio: una fila
`ComponentMolarMass(name, molar_mass_g_mol, source)` para **cada** componente,
incluidas fracciones cero, sin nombres extra ni duplicados. Masa positiva
finita en g/mol y referencia no vacía; no hay catálogo ni masa inferida de
gravedad. Las referencias se conservan, sin autenticar su validez física.
El cambio de masa modifica M y rho, no la EOS, Bg ni Cg.

Se exige `pressure_kpa`, `temperature_k`, `reference_pressure_kpa`,
`reference_temperature_k`, `gas_phase_assumed=True` y
`reference_gas_phase_assumed=True`. Ambas presiones son **absolutas** y las
temperaturas están en K. No hay estado estándar predeterminado. El llamador
elige y declara el estado que utilizará como estándar o referencia; la API
resuelve allí otra raíz con la misma composición y los mismos datos.
No supone Z de referencia igual a uno, ni pérdida de componentes o condensado.

`PRGasState` es inmutable y contiene `reservoir` y `reference` (resultados
`PRGasVolume` con sus entradas y raíces), masas ordenadas por nombre,
`molar_mass_g_mol`, `density_kg_m3`, `bg_m3_m3`, `dz_dp_per_kpa` y
`cg_per_kpa`. Las propiedades `z_factor` y `reference_z_factor` acceden a
cada raíz. Bg expresa m³ en el estado de yacimiento por m³ en la referencia;
Cg y dZ/dp están en kPa⁻¹. No se convierten automáticamente a psi, scf o bbl.

```python
from petro_methods._kernels.pvt.gas_composition_eos import PRComponent
from petro_methods._kernels.pvt.gas_composition_state import (
    ComponentMolarMass, gas_state_peng_robinson1976,
)

# Valores sintéticos; HC-A no designa un componente físico de catálogo.
rows = [PRComponent("HC-A", "hydrocarbon", 1.0, 200.0, 4500.0, 0.01,
                    "Synthetic EOS parameters")]
state = gas_state_peng_robinson1976(
    rows, interactions=[],
    molar_masses=[ComponentMolarMass("HC-A", 16.0, "Synthetic mass")],
    pressure_kpa=1000.0, temperature_k=400.0,
    reference_pressure_kpa=100.0, reference_temperature_k=400.0,
    gas_phase_assumed=True, reference_gas_phase_assumed=True,
)
assert abs(state.z_factor - 0.9910885702814650) < 2e-13
assert abs(state.reference_z_factor - 0.9990816953472512) < 2e-13
assert abs(state.density_kg_m3 - 4.854151632828101) < 2e-11
assert abs(state.bg_m3_m3 - 0.09919995280636104) < 2e-13
assert abs(state.cg_per_kpa - 0.0010086844820427683) < 2e-15
```

## Dominio y rechazos

Cada estado debe superar por separado el dominio de la EOS base: 1–32
componentes, w en [-0.5,0.5], k_ij en [-1,1], T/Tc_i en [0.2,5], raíz de
alfa positiva, A en [1e-5,5], B en [1e-5,0.5], discriminante de raíz única
bien separado, Z>B y controles de residuo. Estos límites son un sobre
numérico implementado, **no rangos experimentales de validación de gas ácido**.

Esta composición añade un margen más estricto en **ambas** raíces:

```
F_Z > 1e-3*max(1, 3Z² + abs(2(B-1)Z) + abs(A-3B²-2B))
```

Se rechaza el estado completo si falla una raíz, incluso la de referencia.
No se devuelve derivada cerca de degeneración ni un Bg apoyado en una raíz
mal condicionada. Se exige dZ/dp finita, sin subdesbordamiento de un resultado
no nulo, Cg finita positiva y M/rho/Bg finitos positivos representables.
No se promete éxito para todo punto del sobre.

`GasCompositionStateError(ValueError)` expone `code` y `field`. Los errores
heredados de EOS conservan su código con prefijo `reservoir.` o `reference.`
en el campo. Códigos propios: `INVALID_COLLECTION`, `INVALID_TEXT`,
`INVALID_NUMBER`, `OUTSIDE_DOMAIN`, `INVALID_MOLAR_MASS`,
`DUPLICATE_MOLAR_MASS`, `MOLAR_MASS_NAMES_MISMATCH`, `ILL_CONDITIONED_ROOT`,
`UNREPRESENTABLE_RESULT`, `NONPOSITIVE_COMPRESSIBILITY`.

## Evidencia y alcance pendiente

[Fixture JSON](cases/pvt-gas-composition-state.json): cuatro casos sintéticos
(puro, diluido, denso y mezcla con CO2/H2S/N2) y rechazos portátiles. El
oráculo reproducible en las pruebas usa Decimal90, parámetros dimensionales,
bisección de p(v) y su derivada independiente:

```
dp/dv = -RT/(v-b)² + a*(2v+2b)/(v²+2vb-b²)²
Cg = -1/(v*dp/dv)
dZ/dp = [v+p/(dp/dv)]/(RT)
```

También contrasta diferencias finitas de cinco puntos en Z con pasos 0.001
y 0.0005 kPa, una malla p/T, condicionamiento cerca del punto triple de la
cúbica y fallos independientes de cada raíz. Casos fixture: tolerancia
relativa 5e-12 para estados, diferencia absoluta <=2e-15 kPa⁻¹ para dZ/dp
frente a diferencias finitas. Malla y caso cerca del margen: tolerancia
relativa 2e-9 en Cg; esto es evidencia numérica en esos casos, no una garantía
uniforme de error empírico. Se verifican identidad Bg=1 en estados iguales,
consistencia de masa y conversión g/kg, y generadores/permutaciones.

La casilla `Propiedades de gas por composición, con impurezas en los rangos
cotejados.` sigue **parcial**. No se ha cotejado un rango empírico para Z,
rho, Bg o Cg de mezclas ácidas reales con datos de componente/k_ij calibrados.
La viscosidad ácida sigue sin fuente/casos/rango experimental verificados:
esta API no devuelve viscosidad ni acepta un valor para presentarlo como
correlación. No hay estabilidad, flash, composiciones de equilibrio ni
aptitud de campo validada. Los datos sintéticos verifican implementación y
unidades; no son datos experimentales ni reproducen material legacy.
