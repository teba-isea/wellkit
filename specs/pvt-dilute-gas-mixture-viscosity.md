# Viscosidad binaria diluida con interacción suministrada

## Fuente científica primaria verificada

Se utiliza [Vogel, Bich y Hellmann (2023), International Journal of Thermophysics
44:129](https://doi.org/10.1007/s10765-023-03233-y), texto completo abierto del
editor, sección 3, ecuaciones **13, 15 y 17**. Es su formulación binaria en el
límite de densidad cero de la aproximación cinética de primer orden. La interacción
η12 y A*12 son entradas, distintas de las viscosidades puras. No se usa Wilke:
no se resolvió la lectura de su ecuación original a resolución suficiente.

Escribiendo x=y1, y=y2, r=m2/m1, a=5/(3A*12),
`c=2xy m1 m2/[η12(m1+m2)²]`, las ecuaciones dan:

```text
H11 = x²/η1 + c(a+r)
H22 = y²/η2 + c(a+1/r)
H12 = H21 = -c(a-1)
ηmix = (x² H22 + y² H11 - 2xy H12)/(H11 H22 - H12²)
```

Las masas solo intervienen como razones; se pueden usar masas molares en la
misma base. A*12 es una razón adimensional de secciones eficaces. Esta entrega
se limita a esas ecuaciones, sin sus extensiones en densidad o inferencias de
interacción a partir de mediciones.

## Contrato independiente de API

`petro_methods._kernels.pvt.dilute_gas_mixture_viscosity.binary_dilute_viscosity` exige
exactamente dos objetos `DiluteComponent(name, mole_fraction,
molar_mass_kg_per_mol, viscosity_pa_s)`. Los nombres identifican entradas del
consumidor; no consultan un registro de especies ni seleccionan una correlación.
Las viscosidades son **dinámicas**, no cinemáticas. Se devuelven Pa*s.

Son obligatorios:

- `interaction_viscosity_pa_s`: η12 positiva, suministrada para el par;
- `cross_section_ratio`: A*12 positivo, suministrado para el mismo par;
- `temperature_k`: temperatura común positiva de todas esas propiedades;
- `temperature_unit='K'`, `molar_mass_unit='kg/mol'`, `viscosity_unit='Pa*s'`;
- `composition_basis='mole_fraction'`, `regime='zero_density_limit'`.

Las propiedades puras y de interacción deben corresponder a esa temperatura y
base de densidad cero. La temperatura es metadato explícito; la rutina **no**
calcula una dependencia con T. Cambiar solo ese metadato conserva el valor
numérico: el consumidor debe aportar las nuevas propiedades si cambia T.
No se determina compatibilidad experimental de datos aportados ni estabilidad
de fase mediante etiquetas.

Las dos fracciones están en [0,1] y su suma `math.fsum` en binary64 debe ser
exactamente 1.0. No se normalizan, ni se convierten porcentajes, masas o volúmenes
en fracciones molares. Cada nombre es un string no vacío tras comprobar espacios;
los nombres suministrados deben ser diferentes y se conservan sin alterar.
La molaridad/viscosidad de ambos componentes, incluso uno de fracción cero,
se valida como positiva finita. Todos los números son int/float incorporados,
sin bool, subtipos numéricos o strings; se convierten a float finito.

La salida inmutable `DiluteViscosity` registra viscosidad, temperatura, componentes,
η12, A*12 y régimen. No muta las entradas. Para x=0 o y=0 devuelve exactamente
la viscosidad del componente presente, límite puro; siguen siendo obligatorios
y válidos los datos de interacción. En el interior utiliza aritmética racional
exacta de las entradas float y redondea solo el cociente final a float.

Con datos positivos, el determinante es positivo: su contribución cuadrática en
c contiene `a(r+1/r+2)>0`, además de términos diagonales positivos. No se impone
un epsilon ni se recorta un determinante pequeño. La aritmética racional evita
cancelación y desbordamiento intermedio, incluso si el resultado es representable
pero H no lo sería en una evaluación float directa. No hace exactos los datos
físicos ni elimina el redondeo previo al convertirlos a float.

## Oráculo algebraico independiente

El [fixture](cases/pvt-dilute-gas-mixture-viscosity.json) contiene componentes
hipotéticos A/B, sin identidad de gas real, a 350 K y viscosidad de escala
u=1e−5 Pa*s. No hay filas medidas, parámetros ajustados a experimentos ni código
de otra implementación.

Para x=1/4, y=3/4, M1=0.02, M2=0.04 kg/mol, η1=u, η2=2u, η12=3u/2 y A*=1,
el sistema cinético tiene matriz independiente, expresada en 1/u:

```text
H = [[115/432, -1/27], [-1/27, 347/864]] / u
```

La prueba resuelve `H z = [x,y]` por eliminación y sustitución, y evalúa
`[x,y]·z`. Este oráculo de mezcla es **2609u/1459**, sin llamar a las ecuaciones
de construcción del módulo ni usar su fórmula del determinante. Verifica también
el límite diagonal de masas iguales, η1=u, η2=4u, η12=2u y A*=5/3, que da 2u
(a redondeo de A*). Dividir una especie hipotética idéntica en dos etiquetas con
η1=η2=η12 y masas iguales devuelve esa misma viscosidad para varias fracciones
y A*. Se cotejan permutación, homogeneidad al escalar las tres viscosidades,
invariancia al escalar ambas masas, continuidad a componente puro e inmutabilidad.

El error cotejado contra estos oráculos es **algebraico/numérico**, tolerancia
relativa 2e−15 en los casos ordinarios. No es error de medición ni una cota de
error físico del modelo. No se realizó comparación experimental en esta entrega;
no se asignan incertidumbres de medición a datos sintéticos ni se afirma acuerdo
con experimentos. Una futura comparación tendría que obtener fuera del paquete
viscosidades puras y de interacción consistentes, composición/T/base y mediciones
de mezcla independientes, separando incertidumbre de entradas, truncamiento del
modelo y redondeo numérico. No bastaría repetir esta fórmula como oráculo físico.

## Alcance y brecha que permanece

Queda implementada y comprobada la **evaluación algebraica binaria de densidad
cero con transporte de par externo explícito**. No es una predicción de
viscosidad a partir de composición y estado termodinámico solamente. No se
inventa η12 por promedio de η1/η2 ni se fija A* a una constante por defecto.

No se acepta presión ni densidad; suministrarlas como argumentos provoca
`TypeError`, en lugar de aparentar una corrección. Densidad cero es el límite
matemático diluido, no una afirmación de aptitud a una presión positiva concreta.
No hay corrección de presión moderada, gas ácido denso, mezcla multicomponente,
EOS, PVT, equilibrio, conversión de unidades o correlación de componentes puros.
No se invoca ni reutiliza Lee de gas dulce. Una composición N2/CO2 o con impurezas
solo podría usar esta API tras aportar su transporte de par y justificar el
régimen: los nombres no acreditan esas propiedades ni validación empírica.

La casilla general de gas por composición/impurezas sigue parcial. El contrato
nuevo aporta una mezcla diluida comprobable; no reemplaza una viscosidad validada
en presión/T/composición de yacimiento. No modifica las APIs o fichas previas,
TODO, dependencias ni infraestructura.

## Errores y extremos

`DiluteViscosityError(ValueError)` expone `.code` estable:
`unsupported_units`, `unsupported_basis`, `binary_required`, `invalid_component`,
`invalid_name`, `duplicate_name`, `invalid_fraction`, `fraction_sum`,
`invalid_molar_mass`, `invalid_viscosity`, `invalid_temperature`,
`invalid_interaction_viscosity`, `invalid_cross_section_ratio`,
`nonpositive_matrix` (guardia defensiva) y `viscosity_range`.

El último rechaza salida infinita, no positiva o subdesbordada a cero; no sustituye
por límites artificiales. Los extremos finitos probados son estrés algebraico,
no rangos físicos. Un iterable inválido puede producir `TypeError` estándar.
No hay dependencias ni acceso a red en API o tests.

## Ejemplo público sintético

```python
from petro_methods._kernels.pvt.dilute_gas_mixture_viscosity import (
    DiluteComponent, binary_dilute_viscosity)

result = binary_dilute_viscosity(
    [DiluteComponent('A', .25, .02, 1e-5),
     DiluteComponent('B', .75, .04, 2e-5)],
    interaction_viscosity_pa_s=1.5e-5, cross_section_ratio=1,
    temperature_k=350, temperature_unit='K', molar_mass_unit='kg/mol',
    viscosity_unit='Pa*s', composition_basis='mole_fraction', regime='zero_density_limit')
assert abs(result.viscosity_pa_s / (2609/1459*1e-5) - 1) < 2e-15
```
