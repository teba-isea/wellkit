# Gas por gravedad: pseudocríticos de McCain (Sutton reproducido)

## Estado y alcance

Implementación parcial de «Propiedades de gas a partir de gravedad específica».
Entrega presión y temperatura pseudocríticas y transformación a coordenadas
pseudorreducidas. La casilla amplia permanece abierta: no entrega Z, Bg, densidad,
viscosidad, compresibilidad ni correcciones por impurezas. No promete paridad de
selectores ni aptitud de campo. No modifica ni conecta automáticamente el módulo
PVT de agua.

## Fuente primaria y versión de la ecuación

W.D. McCain Jr., *Reservoir-Fluid Property Correlations—State of the Art*, SPE 18571,
1991, p. 267, ecuaciones 23–25, [original TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf),
[DOI](https://doi.org/10.2118/18571-PA). Se inspeccionó la página original, no solo OCR.
El artículo atribuye las relaciones a R.P. Sutton, *Compressibility Factors for
High-Molecular-Weight Reservoir Gases*, SPE 14265 (1985), ecuaciones 14–15.
El original de Sutton se pudo leer en [reproducción textual pública](https://www.scribd.com/document/314947720/Sutton-Z-Factor-Paper-SPE-14265-MS)
para contexto y rango de gravedad de sus muestras (0.571–1.679). El PDF de OnePetro
no fue accesible; no se tomaron coeficientes de fórmulas truncadas en esa transcripción.

La fórmula implementada es exactamente la impresa en McCain:

```text
Ppc [psia] = 756.8 - 131.0 gamma - 3.6 gamma²
Tpc [°R]   = 169.2 + 349.5 gamma - 74.0 gamma²
Ppr = p [psia] / Ppc [psia]
Tpr = T [°R] / Tpc [°R]
```

Se nombra `mccain`, porque el coeficiente impreso es 131.0; no se sustituye por
131.07 de otras reproducciones de Sutton. No se mezclan ambas versiones. Los
pseudocríticos son parámetros de correlación, no un punto crítico físico del gas.
El alcance superior 1.6 de gravedad figura en la evaluación de McCain; este contrato
adopta 0.6–1.6 inclusive como subconjunto conservador de las gravedades documentadas,
no como un nuevo límite físico. Las cifras de precisión de Z del artículo no se
atribuyen a esta API, que no calcula Z.

## Entradas y reglas

```python
from petro_methods.pvt.gas_gravity import pseudocritical_mccain, pseudoreduced_mccain
critical = pseudocritical_mccain(
    gas_specific_gravity_air=0.75, dry_hydrocarbon_gas=True,
)
reduced = pseudoreduced_mccain(
    gas_specific_gravity_air=0.75, dry_hydrocarbon_gas=True,
    pressure_psia=2500, temperature_rankine=640,
)
```

Todos los argumentos son obligatorios y solo por nombre. Los números aceptan
`int` o `float` finitos, excepto booleanos. No se infieren unidades.

`gas_specific_gravity_air` es la gravedad de gas relativa al aire=1, no gravedad
API, de líquido o relativa al hidrógeno. Se requiere 0.6–1.6 inclusive. La gravedad
es una entrada, sin calcular composición ni masa molecular de una mezcla. Si se
obtiene de densidades, deben corresponder al mismo estado de referencia apropiado
para la definición de gravedad del gas, no a condiciones distintas o a una mezcla
bifásica.

`dry_hydrocarbon_gas` debe ser exactamente `True`. Es una afirmación del llamador:
gas natural hidrocarburo seco, sin aportes de CO2, H2S, N2, agua u otros no
hidrocarburos que requieran correcciones. No se interpreta «sweet» como permiso para
ignorar N2 o CO2. Seco excluye gas asociado rico en condensado; no se efectúa flash
ni se deduce sequedad a partir de gamma. La API no comprueba una composición ausente.
La fórmula puede producir números para otros fluidos, pero no están admitidos por
este contrato. El llamador debe establecer una fase gas para interpretar el estado.

En `pseudoreduced_mccain`, p es absoluta en psia y T es absoluta en °Rankine; ambas
estrictamente positivas. No se acepta psig, °F o °C ni se añaden offsets. Se validan
números en orden gamma,p,T, después dominio de gamma, afirmación de gas y positividad
de p,T. No hay un modelo termodinámico ni un rango de validez de Z asociado al
resultado: cualquier uso posterior debe validar su propio dominio. Esta función
solo divide coordenadas; aceptar un p,T positivo no acredita estabilidad de fase.

No se usan volúmenes estándar. No se fija una presión/temperatura estándar implícita
para Bg o scf y no se toman las condiciones estándar del agua. Agregar esas
propiedades requerirá un contrato y comprobación separados.

## Salidas y rechazos

`pseudocritical_mccain` devuelve `PseudocriticalProperties` inmutable con
`pressure_psia` y `temperature_rankine`. `pseudoreduced_mccain` devuelve
`PseudoreducedState` inmutable con `pressure_reduced` y `temperature_reduced`,
adimensionales. Los campos son `float` sin redondeo añadido; no existe estado global.

`GasGravityInputError` deriva de `ValueError` y expone `code` y `field` estables.
El fallo es total, sin resultado parcial.

| Código | Condición |
|---|---|
| `INVALID_NUMBER` | Tipo incorrecto, booleano, no finito o entero no convertible a float |
| `OUTSIDE_DOMAIN` | gamma fuera del intervalo o estado absoluto no positivo |
| `UNSUPPORTED_GAS` | Afirmación de gas distinta del booleano True |
| `UNREPRESENTABLE_RESULT` | Una coordenada reducida no puede representarse como float positivo finito |

Un argumento ausente o desconocido produce `TypeError`. En la API de pseudocríticos
se valida primero gamma numérica, después dominio y afirmación de gas.

## Casos sintéticos y aceptación

La [fixture interoperable](cases/pvt-gas-gravity.json) incluye cuatro estados
propios, extremos e interiores y cinco rechazos. El oráculo independiente usa
Decimal de 60 dígitos, polinomios Horner y división; los resultados se conservan
como cadenas decimales y se comparan con tolerancia relativa 1e-12. El caso gamma=1
se comprueba además a mano: Ppc=622.2 psia y Tpc=444.7 °R.

Las pruebas invocan ambas API desde el paquete instalado, verifican límites y el
float inmediatamente exterior, tipos/no finitos, afirmación de composición,
positividad absoluta, subdesbordamiento, inmutabilidad y reconstrucción de p,T.
Se ejecuta la suite completa y el ejemplo público existente usando una wheel
instalada en un venv limpio fuera del checkout, con Python -I y comprobación de la
ruta de importación. La prueba numérica acredita transcripción y aritmética, no
precisión experimental ni un oráculo de campo.

## Pendientes

Z exige una formulación identificada, selección de raíz, dominio reducido y
comprobación numérica propios. Bg requiere además condiciones estándar y unidades
volumétricas explícitas. También quedan pendientes las demás propiedades de gas,
correcciones/composición y casos fuera de este subconjunto. No se consultan ni
incorporan código, datos, formatos o binarios de software legacy.
