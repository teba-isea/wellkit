# Gas: pseudocríticos de McCain y Bg desde Z impuesto

## Estado y alcance

Implementación parcial de «Propiedades de gas a partir de gravedad específica».
Entrega presión y temperatura pseudocríticas, transformación a coordenadas
pseudorreducidas y Bg desde Z impuesto. La casilla amplia permanece abierta: no calcula Z, densidad,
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
from petro_methods._kernels.pvt.gas_gravity import pseudocritical_mccain, pseudoreduced_mccain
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

Las API de pseudocríticos y coordenadas reducidas no usan volúmenes estándar.
El contrato separado de Bg, definido a continuación, exige la referencia explícita;
no se toman las condiciones estándar del agua.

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
comprobación numérica propios. Bg se calcula únicamente desde Z impuesto en el contrato siguiente.
También quedan pendientes las demás propiedades de gas,
correcciones/composición y casos fuera de este subconjunto. No se consultan ni
incorporan código, datos, formatos o binarios de software legacy.

## Bg desde Z impuesto: contrato independiente

Se leyó la ecuación de gas real `pV=ZnRT` en McCain, p. 267, ecuación 20. Para el
mismo número de moles de la misma composición en dos estados gaseosos:

```text
Bg [reservoir ft³ / standard ft³] = (Z T Psc) / (Zsc Tsc P)
Bg [reservoir bbl / standard ft³] = Bg [ft³/ft³] * 96/539
```

El barril petrolero tiene 42 galones US ([EIA, definición](https://www.eia.gov/tools/glossary/index.php?id=barrel));
1 galón US = 231 in³ y 1 ft³ = 1728 in³, de modo que 1 bbl = 539/96 ft³.
No se emplean los coeficientes redondeados 0.0282 o 0.00504, que incorporan una
referencia particular. La conversión es geométrica, sin dependencia del fluido.

```python
from petro_methods._kernels.pvt.gas_gravity import bg_from_z
result = bg_from_z(
    pressure_psia=2400, temperature_rankine=600, z_factor=0.8,
    standard_pressure_psia=15, standard_temperature_rankine=500,
    standard_z_factor=1, dry_hydrocarbon_gas=True,
)
# result.bg_rcf_scf = 0.006, result.bg_rb_scf = 0.006 * 96/539
```

Todos los argumentos son obligatorios y solo por nombre. Los seis números deben
ser `int` o `float` finitos, no booleanos, estrictamente positivos. Ambas presiones
son absolutas en psia y ambas temperaturas absolutas en °Rankine. Z y Zsc son
adimensionales suministrados por el llamador: no se calculan por gravedad y no se
supone Zsc=1. La referencia estándar puede variar entre llamadas y se conserva en
la salida. Aquí `scf` significa ft³ en esa referencia explícita, sin valor universal
implícito. No se puede cambiar la referencia omitiendo Zsc ni reutilizando un Bg
sin sus metadatos.

`dry_hydrocarbon_gas is True` exige el mismo gas hidrocarburo seco, de composición
constante, en una fase gas en ambos estados. El llamador establece esas condiciones;
la API no infiere fase/composición de gravedad ni valida el origen de los Z.
No se representan condensación, liberación/disolución de gas ni cambio de cantidad
de moles. Esta identidad no tiene un dominio empírico de correlación T,p: su dominio
computacional son los números positivos finitos cuyos dos cocientes de salida sean
representables. Eso no acredita validez física para un Z o estado arbitrario.

La dataclass inmutable `GasFormationVolumeFactor` devuelve `bg_rcf_scf` (reservoir
ft³/scf), `bg_rb_scf` (reservoir bbl/scf), `standard_pressure_psia`,
`standard_temperature_rankine` y `standard_z_factor`. No se conecta con Cw del agua.
Para suministrar `bg_rb_scf` a otro contrato, el llamador debe comprobar que las
referencias coinciden y pasar el campo explícitamente; no hay adaptación automática.

Se validan primero los seis tipos/finitud en el orden de la firma; después sus
positividades, en el mismo orden; finalmente la afirmación de gas. Se conservan
`INVALID_NUMBER`, `OUTSIDE_DOMAIN`, `UNSUPPORTED_GAS`, y `TypeError` para argumentos
ausentes/desconocidos. `UNREPRESENTABLE_RESULT` identifica `bg_rcf_scf` o `bg_rb_scf`
si una salida desborda o redondea a cero. El fallo es total. La evaluación separa
mantisas y exponentes binarios para evitar que productos intermedios desbordados
destruyan un cociente final representable; se verifican ambas unidades por separado.

La sección `bg_from_z` de la fixture agrega seis estados sintéticos y cuatro
rechazos sin cambiar los casos aceptados. Su oráculo Decimal de 80 dígitos construye
los dos volúmenes molares independientemente y divide, con conversión exacta de
unidades; tolerancia relativa 1e-12 para esos casos. El ejemplo manual produce
`.8*(600/500)*(15/2400)=.006` ft³/scf. Se prueban Zsc no ideal, referencias diferentes,
estados idénticos, cancelación de productos extremos, unidades, campos ausentes,
no finitos, booleanos y resultados no representables. No se verifica experimentalmente
ningún Z suministrado ni se promete aptitud de campo.

## Estado de las fuentes para calcular Z

Se evaluó la vía DAK (Dranchuk y Abou-Kassem, 1975,
[DOI 10.2118/75-03-03](https://doi.org/10.2118/75-03-03)) y Hall–Yarborough.
El PDF original de DAK en OnePetro no fue accesible; la reproducción textual pública
en Academia no contiene las ecuaciones legibles. El [artículo original de Yarborough
y Hall (1974), subido por Hall](https://www.researchgate.net/publication/279648344_How_to_solve_equation_of_state_for_Z-factors)
se localizó, pero su enlace de PDF devolvió HTML, no el artículo inspeccionable.
No se infieren coeficientes de OCR truncado ni de páginas secundarias. La formulación
DAK reproducida en McCain se identificó, pero no se implementa en esta entrega sin
el contraste pedido con las páginas originales.

Queda pendiente calcular Z, definir y validar su raíz física en un dominio acotado
y comprobar resultados independientes. Bg desde Z impuesto sí queda implementado;
la casilla amplia de propiedades por gravedad específica permanece parcial.
