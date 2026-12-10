# Gas por composición: núcleo molar y mezcla de Kay sin correcciones

## Estado y alcance

Implementado `petro_methods._kernels.pvt.gas_composition.mix_kay`: valida composición,
propiedades de cada componente y una política explícita de fracciones; entrega
masa molar media y pseudocríticos molares sin corregir. Conserva la composición
utilizada y separa CO2, H2S y N2. No incluye un catálogo oculto de propiedades.

Entrega parcial de la casilla «Propiedades de gas por composición, con impurezas
en los rangos cotejados.» No permite cerrarla: faltan correcciones y dominios/casos
verificados para gas ácido y nitrógeno, Z y demás propiedades compuestas en esos
rangos. No se reutiliza ni se presenta como validada la viscosidad dulce para gas
ácido. Las API ya aceptadas quedan intactas y no se conectan automáticamente.

## Regla publicada y fuentes

```text
M = sum(y_i M_i)
Ppc = sum(y_i Pc_i)
Tpc = sum(y_i Tc_i)
```

La regla de promedios molares pseudocríticos de Kay está publicada explícitamente
en Kareem, Iwalewa y Al-Marhoun (2016), ecuación 4, p. 482 del
[PDF original](https://link.springer.com/content/pdf/10.1007/s13202-015-0209-3.pdf),
contrastada visualmente con el [HTML original](https://link.springer.com/article/10.1007/s13202-015-0209-3).
La media de masa molar está publicada en McCain (1991), SPE 18571, ecuación 27,
p. 267 del [original TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
La referencia bibliográfica de Kay (1936) es [DOI 10.1021/ie50321a008](https://doi.org/10.1021/ie50321a008);
la página ACS no daba acceso al artículo completo, por lo que no se extrajeron
fórmulas de su resumen ni de OCR ambiguo. La regla implementada es la expresión
verificable publicada en el original abierto de Kareem, no una correlación nueva.

Los pseudocríticos calculados son parámetros de mezclado, no un punto crítico
físico de la mezcla. La exactitud aritmética de una media no acredita la exactitud
de un modelo de estados correspondientes para una composición concreta.

## Entradas y unidades

```python
from petro_methods._kernels.pvt.gas_composition import GasComponent, mix_kay
# Propiedades deliberadamente sintéticas; no son datos de una base física.
rows = [
    GasComponent('HC-A', 'hydrocarbon', .8, 16, 600, 350),
    GasComponent('HC-B', 'hydrocarbon', .2, 30, 700, 550),
]
mixture = mix_kay(rows, fraction_policy='strict')
# M=18.8 g/mol; Ppc=620 psia; Tpc=390 °R.
```

`GasComponent` es una dataclass inmutable cuyos seis campos son obligatorios:

| Campo | Tipo y dominio |
|---|---|
| `name` | str no vacía, sin espacios iniciales/finales, identificador único sensible a mayúsculas |
| `species_class` | Exactamente hydrocarbon, CO2, H2S o N2 |
| `mole_fraction` | int/float finito no booleano en [0,1], adimensional |
| `molar_mass_g_mol` | Positiva finita, g/mol |
| `critical_pressure_psia` | Positiva finita, presión crítica absoluta en psia |
| `critical_temperature_rankine` | Positiva finita, temperatura crítica absoluta en °Rankine |

El llamador suministra cada propiedad y su caracterización apropiada: no se busca
un valor por nombre, no se infieren unidades, masa molar de aire, presión,
temperatura, fase ni una composición residual. No hay condiciones estándar de
volumen porque no se calculan volúmenes o Bg.

La clase de especie es explícita, no se adivina a partir de una etiqueta. Los
identificadores canónicos CO2, H2S y N2 están reservados a su clase correspondiente
para evitar una contradicción evidente. Las demás etiquetas se conservan tal cual;
no hay resolución de alias ni verificación de identidad química por propiedades.
Las clases solo sirven para informar fracciones agrupadas, no para elegir un
modelo físico ni aplicar una corrección.

Un C7+ o pseudocomponente puede participar únicamente si el llamador suministra su
fracción y todas las propiedades; el nombre no genera valores, desagregación,
peso molecular o condiciones de fase. El caso de aceptación C7+-supplied usa solo
números sintéticos y no acredita un método de caracterización de C7+.

## Suma y normalización: decisión obligatoria

`components` admite un iterable no vacío de `GasComponent`. `fraction_policy` es
obligatorio y solo por nombre; no hay política por defecto ni detección de porcentaje.

- `strict`: requiere abs(fsum(y)-1)<=1e-12. Conserva literalmente las fracciones
  convertidas a float, incluso una diferencia aceptada dentro de esa tolerancia;
  no divide por la suma, no fija una fracción residual ni fuerza el total a 1.
- `normalize`: requiere suma positiva y divide explícitamente cada fracción por la
  suma. Cada entrada sigue debiendo estar en [0,1]; valores 80 y 20 no se interpretan
  como porcentajes. La suma original se conserva en la salida para no ocultar el
  cierre de la composición de entrada.

Una suma cero siempre se rechaza. La normalización no añade componentes ausentes,
y su elección por el llamador no acredita que un análisis físico sea completo.
No se aplica una segunda corrección para forzar exactamente 1 después del redondeo
binario. Se informa la suma efectivamente utilizada.

## Salida, impurezas y determinismo

La dataclass inmutable `KayMixture` contiene:

- `used_components`: tuple de componentes y propiedades utilizados, ordenados por
  nombre; las fracciones son las de la política elegida.
- `fraction_policy`, `input_fraction_sum` y `used_fraction_sum`.
- `molar_mass_g_mol`, `pseudocritical_pressure_psia`, `pseudocritical_temperature_rankine`.
- `hydrocarbon_mole_fraction`, `co2_mole_fraction`, `h2s_mole_fraction`, `n2_mole_fraction`.

Se validan todas las propiedades, incluso en un componente de fracción cero; no se
aceptan datos inválidos mediante una rama inactiva. Los nombres duplicados se
rechazan sin combinar filas. Después de validar, las sumas usan orden canónico y
`math.fsum`, por lo que invertir la entrada no cambia el resultado. No se modifica
el iterable ni se retienen estructuras mutables del llamador.

Todos los componentes, incluidas las tres impurezas, participan por sus propiedades
suministradas en la media sin corregir. Se contabilizan CO2, H2S y N2 por separado.
Los límites molares 0 y 1 son límites algebraicos de la composición, no rangos de
validez de una corrección ácida. Una impureza nula no cambia los resultados; un
componente puro reproduce sus propiedades suministradas. No se aplican Wichert–Aziz,
una corrección de CO2/H2S a N2, viscosidad de gas dulce ni un modelo de gas ácido.

## Rechazos

`GasCompositionInputError` hereda de `ValueError`, con `code` y `field` estables.
Primero se valida la política e iterable; por fila, tipo, nombre/duplicados, clase,
contradicciones canónicas, números/finitud y dominios. Después se comprueba suma,
normalización y representabilidad de resultados. El fallo es total.

| Código | Condición |
|---|---|
| `INVALID_POLICY` | Política distinta de strict/normalize |
| `INVALID_COMPONENTS`, `EMPTY_COMPOSITION` | No iterable o composición vacía |
| `INVALID_COMPONENT` | Fila distinta de GasComponent |
| `INVALID_NAME`, `DUPLICATE_COMPONENT` | Identificador inválido o repetido |
| `UNSUPPORTED_SPECIES_CLASS`, `SPECIES_CLASS_MISMATCH` | Clase inválida o contradicción de nombre canónico |
| `INVALID_NUMBER` | Tipo incorrecto, booleano, no finito o entero no convertible a float |
| `OUTSIDE_DOMAIN` | Fracción fuera de [0,1] o propiedad no positiva |
| `ZERO_TOTAL_FRACTION`, `SUM_NOT_ONE` | Suma incompatible con la política |
| `UNREPRESENTABLE_FRACTION` | Una fracción positiva se pierde a cero al normalizar |
| `UNREPRESENTABLE_RESULT` | Media positiva no representable finita |

Los errores por fila indican su índice original y campo. Una fracción no
representable después de normalizar indica nombre y campo. Los parámetros/campos
obligatorios ausentes producen `TypeError`; no se completan con valores ocultos.

## Casos sintéticos y aceptación

La [fixture JSON](cases/pvt-gas-composition.json) incluye siete casos y cinco
rechazos. Todas las propiedades de componente son sintéticas, no un catálogo de
constantes físicas. El oráculo Decimal de 80 dígitos calcula las sumas directamente
y normaliza solo cuando lo pide la política. Tolerancia relativa 1e-12 para las
medias y absoluta 1e-15 para fracciones nulas/redondeadas.

Se prueban reducción a componente puro, mezcla seca analítica (18.8,620,390),
impurezas nulas y diferenciadas, límites 0/1, normalización explícita, tolerancia
strict sin renormalización, orden determinista, inmutabilidad, C7+ suministrado,
números no finitos/booleanos, propiedades obligatorias y pérdida numérica extrema.
La suite se ejecuta contra una wheel instalada en venv limpio, con Python -I desde
fuera del checkout y comprobación de importación. No se valida una mezcla física,
presión/temperatura de yacimiento, transporte ácido ni fases por estos casos.

## Pendiente para cerrar la capacidad

No se ha comprobado un original inspeccionable de Wichert–Aziz (1972) junto con
su dominio y casos de referencia en esta entrega. Se localizaron referencias y
reproducciones posteriores, pero no se convierten en una corrección implementada
a ciegas. Tampoco se fundamenta una corrección para N2 extrapolando la de ácidos.

Para cerrar la casilla hacen falta correcciones de impurezas con fuentes, límites
y ejemplos verificables, y las magnitudes compuestas de gas (Z/Bg/densidad,
viscosidad y Cg) a un mismo estado en esos rangos. La viscosidad dulce existente no
se presenta como válida para gas ácido. El núcleo verificable se entrega mientras
esa parte permanece explícitamente pendiente.
