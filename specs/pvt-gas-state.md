# Estado de gas por gravedad: contrato seco/dulce completo y acotado

## Estado y alcance

`petro_methods._kernels.pvt.gas_state.gas_state_from_gravity` entrega de punta a punta un
único contrato de gas natural hidrocarburo seco/dulce: masa molar, pseudocríticos
McCain, coordenadas pseudorreducidas, Z Kareem, Bg con referencia/Zsc explícitos,
densidad, viscosidad Lee 1966 y compresibilidad isoterma Cg del mismo modelo Z.

Este contrato cubre «Propiedades de gas a partir de gravedad específica» en el
dominio común definido abajo. No exige ni promete implementar todas las
correlaciones alternativas para esa capacidad. La evidencia permite proponer
cerrar esa casilla con este alcance explícito; esta ficha no modifica TODO.md.
La capacidad separada de composición/impurezas no queda cubierta. No se declara
paridad de selectores, estabilidad de fase determinada por la biblioteca ni aptitud
de campo. Se preservan todas las API anteriores y sus dominios independientes.

## Fuentes y composición de métodos

Se componen las API existentes sin cambiar sus fórmulas o unidades:

- [Pseudocríticos McCain y Bg con Z impuesto](pvt-gas-gravity.md): McCain (1991),
  SPE 18571, ecuaciones 20 y 23–25, [original TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
  Se conserva el coeficiente de presión 131.0 de McCain.
- [Z explícito](pvt-gas-explicit-z.md): Kareem, Iwalewa y Al-Marhoun (2016),
  ecuaciones 14–15 y tabla 3, [original](https://link.springer.com/article/10.1007/s13202-015-0209-3).
  Se conserva esa versión, incluida la discrepancia documentada con el ejemplo
  numérico del artículo; no se ajustan constantes para hacer coincidir el ejemplo.
- [Transporte](pvt-gas-transport.md): densidad por gas real con R=10.732 en unidades
  de campo; viscosidad de Lee–Gonzalez–Eakin (1966), ecuaciones 6–9, y
  Cg=1/p-(dZ/dp)/Z. Las referencias primarias y conversiones están en esa ficha.

Mair se suministra explícitamente y se acota por contrato a [28.964,29.0] g/mol,
entre la convención de aire de la tabla 1 de [Sutton (1985)](https://www.scribd.com/document/314947720/Sutton-Z-Factor-Paper-SPE-14265-MS) y el redondeo 29 usado
en la ecuación 26 de McCain. Es una elección de convenciones numéricas admitidas,
no un cálculo de composición del aire. No hay masa molar del aire por defecto.
El llamador debe usar una gravedad relativa coherente con su Mair suministrada.

## Entradas y dominio común

```python
from petro_methods._kernels.pvt.gas_state import gas_state_from_gravity
state = gas_state_from_gravity(
    gas_specific_gravity_air=0.75, air_molar_mass_g_mol=29,
    pressure_psia=2500, temperature_rankine=640,
    standard_pressure_psia=14.65, standard_temperature_rankine=519.67,
    standard_z_factor=0.99, dry_sweet_hydrocarbon_gas=True,
)
```

Todos los argumentos son obligatorios y solo por nombre. Los siete números deben
ser `int`/`float` finitos, no booleanos, estrictamente positivos. No se infieren
unidades ni se convierten presiones manométricas o temperaturas relativas.

| Campo o condición | Dominio/unidad |
|---|---|
| `gas_specific_gravity_air` | gamma relativa a aire=1, con dominio McCain [0.6,1.6] |
| `air_molar_mass_g_mol` | [28.964,29.0] g/mol |
| M=gamma*Mair | [20,24] g/mol, obligatoria para Lee |
| `pressure_psia` | [100,8000] psia absoluta |
| `temperature_rankine` | [559.67,799.67] °R absoluta |
| Ppr=p/Ppc | [0.2,15] adimensional |
| Tpr=T/Tpc | [1.15,3] adimensional |
| rho calculada | [0.01,0.30] g/cm³, obligatoria para Lee |
| `standard_pressure_psia` | Positiva finita, absoluta en psia |
| `standard_temperature_rankine` | Positiva finita, absoluta en °R |
| `standard_z_factor` | Positivo finito, adimensional, impuesto |
| Cg y las demás propiedades positivas | Finitas y representables |

Todos los intervalos son inclusivos. El dominio es la intersección de condiciones,
no todo el rectángulo p,T,gamma. En particular, M limita gamma a
[20/Mair,24/Mair], y una presión aceptada por Z puede dar una densidad demasiado
baja para Lee: en ese caso se rechaza el estado completo. No se recorta ni omite
viscosidad para devolver un estado parcial.

La envolvente M/rho de Lee es la restricción conservadora del contrato aceptado de
transporte, no un dominio empírico global publicado. Las condiciones estándar
pueden quedar fuera del dominio Kareem: no se evalúa Z allí ni se supone Zsc=1.
Se usa exactamente el Zsc declarado, y se conserva la referencia en la salida.

`dry_sweet_hydrocarbon_gas` debe ser exactamente `True`. Es una afirmación del
llamador sobre el gas natural hidrocarburo seco/dulce y una fase gas en el estado
y su referencia, con composición constante. No se infieren esos hechos a partir
de gamma, masa molar, Z o densidad. No se implementan impurezas, flash, separación,
condensado, gas disuelto, líquido ni mezcla multifásica.

## Una sola T,p y conversiones explícitas

Se calcula M=gamma*Mair. Los pseudocríticos y Z se evalúan con los mismos gamma,p,T.
La densidad se calcula con M y ese Z, y se convierte de lbm/ft³ a g/cm³ mediante
rho*0.45359237/(0.3048³)/1000. Lee recibe esa densidad, M y exactamente la misma
T,p. Bg usa ese Z a esa T,p y los tres parámetros estándar suministrados. Ninguna
propiedad usa una densidad, masa molar, presión o referencia alternativa oculta.

## Derivada analítica de Kareem a T fija

La derivada se obtiene por regla de la cadena de las ecuaciones 14–15 con las
constantes de la tabla 3. No se estima con un paso numérico en producción, no se
itera ni se seleccionan raíces. No se evalúa ningún estado vecino, incluso en los
bordes del dominio. T, gamma, Mair, composición y Ppc se mantienen fijos.

Sea q=Ppr, y A,B,C,D,E,F,G los intermedios de la ficha de Z. Una prima indica
parcial respecto de q, con t=1/Tpr constante:

```text
A' = A/q
B' = 6 a5 t^6 q^5
C' = a8 t + 2 a7 t² q + 3 a6 t³ q²
S = (1+A²)/C - A² B/C³
S' = 2AA'/C - (1+A²) C'/C²
     - (2AA'B + A²B')/C³ + 3 A² B C'/C⁴
y = Dq/S; y' = D/S - Dq S'/S²
H = 1+y+y²-y³; H' = (1+2y-3y²)y'
J = Dq+Ey²-Fy^G; J' = D+(2Ey-FG y^(G-1))y'
(dZ/dp)_T = (Z/Ppc) [1/q + H'/H - J'/J + 3y'/(1-y)]
Cg [psi^-1] = 1/p - ((dZ/dp)_T / Z)
```

Ppc está en psia; por ello la derivada final es por psi, no por unidad de Ppr.
El valor escalar Z reconstruido por la expresión diferenciada debe coincidir con
`z_kareem` a tolerancia relativa 1e-12: una divergencia rechaza el estado. Este
control detecta discrepancias escalares entre ambas expresiones en el estado actual,
además de las pruebas que fijan la versión de la fórmula. Las propiedades solo se devuelven si
la derivada y Cg son finitas y Cg>0. No se convierte una falta de precisión o un
resultado inválido en otro modelo por defecto.

## Salida y rechazos

La dataclass inmutable `GasState` conserva p,T,gamma,Mair,M, Ppc/Tpc en psia/°R,
Ppr/Tpr adimensionales, `z_factor`, `dz_dp_per_psi`, `bg_rcf_scf`, `bg_rb_scf`,
`density_lbm_ft3`, `density_g_cm3`, `viscosity_cp`, `cg_per_psi`, y los tres
parámetros de referencia estándar. Esos sufijos fijan las unidades sin ambigüedad;
las salidas son `float` sin redondeo añadido.

`GasStateInputError` hereda de `ValueError` y expone `code` y `field`. El fallo es
total: nunca se devuelve solo parte de un estado. Primero se comprueban tipos y
finitud de todos los números en el orden de la firma, después sus positividades,
afirmación de gas, Mair/p/T, masa calculada y las validaciones de cada componente.
Los rechazos originales se convierten conservando código y campo, con causa trazable.

| Código | Condición |
|---|---|
| `INVALID_NUMBER` | Tipo incorrecto, booleano, no finito o entero no convertible a float |
| `OUTSIDE_DOMAIN` | Entrada o cantidad calculada fuera del dominio compartido |
| `UNSUPPORTED_GAS` | Afirmación de gas distinta de True |
| `CORRELATION_UNDEFINED` | Intermedio de Kareem inválido |
| `DERIVATIVE_MODEL_MISMATCH` | La expresión diferenciada no reproduce el Z aceptado |
| `UNREPRESENTABLE_RESULT` | Propiedad/derivada no finita o salida positiva no representable |
| `NONPOSITIVE_COMPRESSIBILITY` | Cg<=0 |

Argumentos ausentes o desconocidos producen `TypeError`. No hay estado de sesión,
estimación automática de fase o dependencia de un formato legacy.

## Aceptación y evidencia de derivada independiente

La [fixture sintética portable](cases/pvt-gas-state.json) contiene siete estados
completos y siete rechazos. Compara todos los campos físicos calculados con un
oráculo Decimal de 90 dígitos, que evalúa los modelos escalares mediante formas
algebraicas distintas y obtiene la derivada por diferencias finitas de cinco
puntos. No reutiliza la derivada analítica de producción.

Se usan pasos físicos h=0.01 psi y h/2=0.005 psi. El oráculo registra la diferencia
entre ambos resultados. En puntos interiores usa diferencias centrales; en p=8000
usa la fórmula hacia atrás (25f(p)-48f(p-h)+36f(p-2h)-16f(p-3h)+3f(p-4h))/(12h).
Ningún sondeo sobrepasa el borde físico ni el dominio de Kareem en esos casos.
Los campos escalares se comparan con tolerancia relativa 1e-10, y la derivada con
1e-12 psi^-1 de tolerancia absoluta adicional. La diferencia entre pasos debe ser
<1e-15 psi^-1. Es evidencia reproducible de aritmética/derivada, no una cota formal
de error uniforme sobre todos los reales ni validación experimental de campo.

Las pruebas invocan la API pública instalada: casos completos, temperaturas y
masas límite, presión máxima, floats inmediatamente exteriores, unidades y Zsc,
fallos de tipo/finitud, protección frente a cambio del modelo, diferencia numérica
de Z y volumen a T fija y malla representativa de la intersección de dominios.
Los puntos que no tienen densidad admisible se rechazan explícitamente. Se exige
wheel en venv limpio, Python -I desde fuera del checkout, ruta de importación,
suite completa, ejemplo público y git diff --check.

El resultado completa este contrato único para la capacidad de gravedad específica.
No incluye la casilla de composición/impurezas, otras correlaciones alternativas,
regímenes fuera del dominio común ni validación del estado físico de un gas real.
