# Z explícito de Kareem, Iwalewa y Al-Marhoun

## Estado y alcance

Implementado `petro_methods._kernels.pvt.gas_z.z_kareem`, contrato independiente de Z en
coordenadas pseudorreducidas. Avanza parcialmente «Propiedades de gas a partir de
gravedad específica»: permite una composición explícita de las API existentes de
pseudocríticos, Z y Bg en sus dominios comunes. La casilla amplia permanece abierta:
no implementa viscosidad ni compresibilidad de gas, correcciones de impurezas,
composición o todas las familias históricas. No es recuperación de selectores,
DAK ni Hall–Yarborough exactos, ni promete aptitud de campo.

## Fuente y verificación de la versión

Kareem, L.A., Iwalewa, T.M. y Al-Marhoun, M., *New explicit correlation for the
compressibility factor of natural gas: linearized z-factor isotherms*, Journal of
Petroleum Exploration and Production Technology 6, 481–492 (2016), publicación
electrónica 2015, [DOI y HTML original](https://link.springer.com/article/10.1007/s13202-015-0209-3),
[PDF original](https://link.springer.com/content/pdf/10.1007/s13202-015-0209-3.pdf).
Se inspeccionaron visualmente pp. 486–487 y 490–491 y se contrastaron con las
ecuaciones HTML y la [tabla 3 HTML](https://link.springer.com/article/10.1007/s13202-015-0209-3/tables/3).
El original es de acceso abierto bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Esta es una implementación matemática nueva: añade validación de dominio y gas,
sin copiar código o datos de un proveedor de software.

Se fijan las ecuaciones 14–15 y exclusivamente la tabla 3. No se mezclan con
redondeos distintos de la tabla 4, ecuaciones simplificadas 16–17 ni ecuaciones
implícitas citadas en el artículo.

## Fórmula autónoma

Para P=Ppr, T=Tpr y t=1/T, los coeficientes a1…a19 son:

```text
(0.317842, 0.382216, -7.768354, 14.290531, 0.000002,
 -0.004693, 0.096254, 0.166720, 0.966910, 0.063069,
 -1.966847, 21.0581, -27.0246, 16.23, 207.783,
 -488.161, 176.29, 1.88453, 3.05921)

A = a1 t exp(a2 (1-t)²) P
B = a3 t + a4 t² + a5 t⁶ P⁶
C = a9 + a8 tP + a7 t²P² + a6 t³P³
D = a10 t exp(a11 (1-t)²)
E = a12 t + a13 t² + a14 t³
F = a15 t + a16 t² + a17 t³
G = a18 + a19 t
seed = (1+A²)/C - A²B/C³
y = DP/seed
Z = DP (1+y+y²-y³) / ((DP+Ey²-Fy^G) (1-y)³)
```

Es una expresión explícita de varias etapas; no hay búsqueda ni selección de
raíces de una ecuación implícita. `seed` es solo un intermedio, no la salida. No
se repite la corrección hasta converger. Se comprueban C>0, seed>0, 0<y<1,
denominador>0 y Z positivo finito; no se sustituye un resultado inválido por otro
modelo ni se recortan valores.

## API, dominio y unidades

```python
from petro_methods._kernels.pvt.gas_z import z_kareem
z = z_kareem(pressure_reduced=3, temperature_reduced=1.6,
             dry_hydrocarbon_gas=True)
```

Tres argumentos obligatorios, solo por nombre. Ppr debe estar en [0.2,15], Tpr en
[1.15,3], ambos inclusive, adimensionales. El 1.05 citado al principio del artículo
describe el problema general; no es el límite de esta correlación nueva. No se
extrapola por debajo de 1.15, ni a presión nula o condiciones estándar fuera del
rango. No hay tolerancia para aceptar entradas exteriores al dominio.

Ppr=p/Ppc exige presiones absolutas en la misma unidad; Tpr=T/Tpc exige temperaturas
absolutas en la misma escala. La API recibe los cocientes; no convierte psig ni °F,
ni infiere Ppc/Tpc o composición. La salida es un `float` Z adimensional sin redondeo.

`dry_hydrocarbon_gas` debe ser exactamente `True`: el llamador afirma una fase gas
natural hidrocarbura seca apropiada para el modelo de estados correspondientes,
sin impurezas que requieran corrección. La gravedad sola no establece composición,
sequedad ni fase; el contrato no calcula separación de fases o correcciones para
CO2/H2S/N2/agua. El artículo no proporciona una matriz de límites de impurezas para
esta fórmula, por lo que no se inventan porcentajes admisibles.

## Composición explícita con las API aceptadas

```python
from petro_methods._kernels.pvt.gas_gravity import pseudoreduced_mccain, bg_from_z
state = pseudoreduced_mccain(gas_specific_gravity_air=0.75,
    pressure_psia=2500, temperature_rankine=640, dry_hydrocarbon_gas=True)
z = z_kareem(pressure_reduced=state.pressure_reduced,
    temperature_reduced=state.temperature_reduced, dry_hydrocarbon_gas=True)
bg = bg_from_z(pressure_psia=2500, temperature_rankine=640, z_factor=z,
    standard_pressure_psia=14.65, standard_temperature_rankine=519.67,
    standard_z_factor=0.99, dry_hydrocarbon_gas=True)
```

El llamador valida ambos dominios y pasa cada resultado explícitamente. Se conserva
el coeficiente 131.0 de los pseudocríticos McCain aceptados; no se cambia a 131.07
del ejemplo de Kareem. Bg recibe su referencia y Zsc obligatorios. La referencia
del ejemplo está fuera del dominio Ppr de Kareem, por lo que no se evalúa allí ni
se supone Zsc=1. No se conecta automáticamente con Cw del agua.

## Rechazos y determinismo

`GasZInputError` hereda de `ValueError`, con atributos estables `code` y `field`.
Primero se validan tipo/finitud de Ppr,Tpr, después sus dominios en ese orden y
finalmente la afirmación de gas. Se aceptan `int`/`float` finitos excepto booleanos.
No hay estado global y el fallo es total.

| Código | Condición |
|---|---|
| `INVALID_NUMBER` | Tipo incorrecto, booleano, no finito o entero no convertible a float |
| `OUTSIDE_DOMAIN` | Ppr o Tpr fuera de los intervalos inclusivos |
| `UNSUPPORTED_GAS` | Afirmación de gas distinta de True |
| `CORRELATION_UNDEFINED` | Intermedio inválido; field indica c, seed, reduced_density, denominator o z_factor |

Argumentos ausentes o desconocidos producen `TypeError`. No se observaron intermedios
inválidos en la malla sintética ensayada; eso no demuestra formalmente ausencia de
singularidades en todos los números reales del rectángulo.

## Casos, discrepancia del ejemplo publicado y aceptación

La [fixture sintética portable](cases/pvt-gas-explicit-z.json) contiene siete estados
propios y cinco rechazos, más un caso compuesto con las API anteriores. El oráculo
independiente usa Decimal de 80 dígitos, Horner, una forma de denominador común para
y y exp(G ln(y)) para la potencia no entera. Tolerancia relativa 1e-11. No sustituye
validación experimental ni reproduce una base de datos del proveedor.

El ejemplo numérico del original tiene una discrepancia que se conserva como
limitación, no se corrige mediante coeficientes inventados. A Ppr=3.0153 y
Tpr=1.6155, tabla 3 y ecuaciones 14–15 producen Z=0.8255204644828577; la p. 491
imprime 0.8242. Sus E,F,G impresos (6.56232,-17.08860,3.80547) tampoco se reproducen:
se obtienen aproximadamente 6.52959,-16.61537,3.77819. El texto además etiqueta la
presión de ejemplo como psig y forma su cociente sin corrección atmosférica.
Por ello el cotejo usa exclusivamente las coordenadas reducidas impresas y no
reproduce esa conversión física. No se acredita coincidencia a cuatro decimales.

Sí se contrasta la lectura gráfica publicada Z≈0.83 (figura 10) con tolerancia
absoluta 0.005. Se cotejan dos lecturas aproximadas de la figura 4 con tolerancia
0.02, distinta de la precisión aritmética de la fixture. La tabla 5 del artículo
informa error porcentual máximo 5.9976 para la ecuación 14; no es una tolerancia
numérica de nuestra implementación ni una garantía por estado.

Las pruebas cubren ambas esquinas y extremos, floats inmediatamente exteriores,
tipos/no finitos, composición explícita con unidades y Zsc impuesto, y una malla
representativa de 2850 estados positivos finitos. Se exige instalación de wheel en
venv limpio fuera del checkout, Python -I, comprobación de ruta de importación y
suite completa. No se alteran los módulos ni fixtures aceptados en #25/#32.
