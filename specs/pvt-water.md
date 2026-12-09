# PVT de agua: viscosidad, Bw, densidad, Rsw y Cw

## Estado y alcance

Implementados contratos de viscosidad, Bw/densidad saturadas, Rsw y Cw con propiedades externas explícitas bajo Pb. Es un subconjunto
independiente de la capacidad «Correlaciones PVT de agua en los dominios cotejados»;
la casilla completa permanece pendiente. No se reproducen selectores históricos ni
se declara paridad con software ajeno.

El módulo separado [water_equilibrium](pvt-water-equilibrium.md) añade ahora una
rama Bw/densidad subsaturada **derivada por integración de Osif** y compuesta con
Rsw, en 200–250 °F y su dominio declarado. No altera las API de esta ficha ni
completa el estado conjunto con viscosidad: sus dominios térmicos no coinciden.

La delimitación previa consultó solo el [README](https://github.com/teba-isea/ofm-recovery/blob/main/pvt-oil-water/README.md)
(blob `0859f71b6599d834479edaed02b9e6a1815b584b`) y el
[contrato de API](https://github.com/teba-isea/ofm-recovery/blob/main/pvt-oil-water/docs/imported-oil-water-api.md)
(blob `5328f596050c0ee22afddc90ba2bdfc5a0fc6c2c`). Identifican Rsw, Bw, densidad,
viscosidad y Cw, sin atribuir los selectores a publicaciones. Esta API adopta una
referencia pública independiente por autorización explícita del nuevo alcance.

## Fuente y ecuaciones

W.D. McCain Jr., *Reservoir-Fluid Property Correlations—State of the Art*, SPE 18571,
SPE Reservoir Engineering, mayo 1991, pp. 266–272, [DOI](https://doi.org/10.2118/18571-PA).
Se leyó el [manuscrito completo alojado en TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf),
en particular p. 270 (PDF p. 5), ecuaciones 62–65, y nomenclatura p. 271.

Con T en °F, p en psia y S en porcentaje másico de sólidos disueltos:

```text
A = 109.574 - 8.40564 S + 0.313314 S² + 0.00872213 S³
B = 1.12166 - 0.0263951 S + 0.000679461 S²
    + 0.0000547119 S³ - 0.00000155586 S⁴
mu_atm = A T^(-B)
mu = mu_atm (0.994 + 0.000040295 p + 0.0000000031062 p²)
```

Las ecuaciones 62–64 ajustan una correlación gráfica entre 100–400 °F y hasta 26 wt%.
La corrección 65 se coteja con datos entre 86–167 °F: error de ajuste informado de
4% bajo 10000 psia y 7% entre 10000–15000 psia. Estos son errores de correlación,
no tolerancias de nuestra aritmética. La implementación usa la intersección más
conservadora 100–167 °F y presión hasta 10000 psia, incluidos extremos como decisión
del contrato. No extrapola al resto del rango térmico de la ecuación atmosférica.

## API, entradas y salidas

```python
from petro_methods.pvt.water import viscosity_mccain
mu_cp = viscosity_mccain(
    temperature_f=140, pressure_psia=3000,
    salinity_weight_percent=5, bubble_point_psia=1000,
)
```

Todos los argumentos son obligatorios y solo por nombre; aceptan `int` o `float`
finitos, excepto booleanos. No se admiten unidades alternativas ni conversiones
implícitas. `salinity_weight_percent` es gramos de sólidos por 100 gramos de
salmuera: 5 significa 5%, no 0.05, ppm ni mg/L. Dominio 0–26 inclusive.

`pressure_psia` y `bubble_point_psia` son presiones absolutas entre
14.6959487755 y 10000 psia inclusive. El límite inferior fija 1 atm por contrato;
no es una nueva condición estándar volumétrica. La temperatura debe estar entre
100 y 167 °F inclusive. El llamador debe proporcionar un estado líquido y su Pb,
con p >= Pb. Se acepta p = Pb por continuidad desde el lado líquido. No se calcula
Pb, separación de fases ni gas disuelto. No se infiere Pb a partir del petróleo.

La salida es un `float` positivo en centipoise (cP), sin redondeo añadido. Se aplica
el factor de presión publicado tal cual, también cerca de 1 atm: no se normaliza
para forzar un factor unitario. La API de viscosidad no requiere condiciones estándar de volumen;
el contrato separado de Bw/densidad se define más adelante.

## Rechazos y determinismo

`WaterInputError` hereda de `ValueError`, con atributos estables `code` y `field`.
Se comprueba primero el tipo y finitud de todos los campos, en el orden temperatura,
presión, salinidad, Pb; después sus dominios en el mismo orden y finalmente p >= Pb.

| Código | Condición |
|---|---|
| `INVALID_NUMBER` | Tipo no admitido, booleano, no finito o entero no convertible a float |
| `OUTSIDE_DOMAIN` | Campo fuera del intervalo inclusivo documentado |
| `BELOW_BUBBLE_POINT` | Presión inferior al Pb suministrado |

Un argumento ausente o desconocido produce `TypeError` de Python. El fallo es total,
sin resultado parcial, estado global ni datos ocultos.

## Casos sintéticos y aceptación

La [fixture JSON](cases/pvt-water.json) contiene seis estados propios: agua sin sal,
salmuera intermedia, extremos de temperatura/presión/salinidad y p = Pb. Sus valores
esperados se calcularon separadamente con Decimal de 60 dígitos, polinomios en forma
de Horner y exp(-B ln(T)); el código de producción usa potencias y coma flotante.
Los valores decimales se guardan como cadenas para conservar precisión entre lectores.
La comparación admite error relativo 1e-12. Es verificación de transcripción y
aritmética, no nueva validación experimental ni reproducción de datos del proveedor.

`tests/test_pvt_water.py` ejercita la API pública, la fixture, rechazos por campo,
no finitos, booleanos, unidades erróneas y frontera de Pb. También verifica la razón
de corrección de presión con factores calculados separadamente. El procedimiento
es instalar el paquete en un venv limpio y ejecutar la suite con Python -I desde
fuera del checkout, confirmando la ruta de importación.

## Pendientes y límites

Siguen fuera de este módulo Bw/densidad de salmuera subsaturada y otras
correlaciones de viscosidad. No se implementan gas, petróleo, importación .PVT ni
pronósticos. El artículo original Spivey/McCain/North sugerido no fue accesible en
OnePetro en este entorno y no se extrajeron fórmulas de su resumen. No se necesita
para este subconjunto. No se incorporaron código, constantes recuperadas, datos ni
binarios del proveedor, ni dependencias de ejecución nuevas.

## Bw y densidad: contrato de salmuera saturada

`volumetrics_mccain` añade las ecuaciones 49–52, p. 269 del mismo artículo.
Se leyó además McCain, *The Properties of Petroleum Fluids*, 2.ª edición (1990),
capítulo 16, pp. 446–449, [original accesible](https://ro.scribd.com/document/346492896/Properties-of-Water-Mccain-1990).
La narración del procedimiento volumétrico y el ejemplo de densidad fijan
60 °F y 14.65 psia; las figuras redondean la presión a 14.7 psia. Se adopta la
convención numérica explícita de la narración, sin convertir ni reajustar
coeficientes. No se toma la condición estándar del ejemplo de otro software.

```text
dT = -0.010001 + 0.000133391 T + 0.000000550654 T²
dp = -1.95301e-9 pT - 1.72834e-13 p²T - 3.58922e-7 p - 2.25341e-10 p²
Bw = (1 + dp)(1 + dT)
rho_st = 62.368 + 0.438603 S + 0.00160074 S²
rho = rho_st / Bw
```

El artículo informa alcance hasta 260 °F y 5000 psia, con coincidencia del 2%
respecto de datos publicados limitados para Bw. El libro describe la correlación
volumétrica para salmueras saturadas de gas y la compensación aproximada del efecto
de sólidos. El contrato usa solo 100–260 °F, 1000–5000 psia y 0–26 wt% inclusive,
un subconjunto conservador; no afirma un nuevo límite científico inferior ni
extiende esta correlación a estados subsaturados. El porcentaje tiene la misma
base másica de sólidos que la viscosidad. Aunque Bw no depende numéricamente de S,
se exige S y se valida para no ocultar el dominio de la aproximación.

```python
from petro_methods.pvt.water import volumetrics_mccain
result = volumetrics_mccain(
    temperature_f=150, pressure_psia=2500,
    salinity_weight_percent=5, gas_saturated=True,
)
# result.bw_rb_stb: barriles a T,p por barril a 60 °F / 14.65 psia
# result.density_lbm_ft3: densidad a T,p
# result.stock_tank_density_lbm_ft3: densidad de referencia
```

La salida `WaterVolumetrics` es una dataclass inmutable con esos tres `float` y
`standard_temperature_f=60.0`, `standard_pressure_psia=14.65`. No se fuerza Bw=1
en la referencia ni se acepta evaluar fuera del rango para obtenerlo. Se conserva
la regresión publicada, sin normalización ni redondeos añadidos.

Los tres argumentos numéricos son obligatorios, solo por nombre y con las mismas
reglas de tipo/finitud de la viscosidad. Se comprueban todos antes de sus rangos,
en orden T,p,S. Después se exige `gas_saturated is True`; cualquier otro valor,
incluido 1, produce `UNSUPPORTED_PHASE` en `gas_saturated`. Los códigos numéricos
existentes conservan su significado. El llamador establece el equilibrio y la fase;
no se calcula saturación, Pb, composición de gas ni liberación de gas. No se ofrece
un modelo para soluciones de CO2/H2S, precipitación, vapor o mezclas multifásicas.
La API es un contrato de cálculo reproducible, sin promesa de aptitud de campo.

La sección `volumetrics` de la fixture conserva las seis pruebas de viscosidad y
agrega seis estados sintéticos: combinaciones de extremos y dos interiores. El
oráculo calcula con Decimal de 60 dígitos la expansión `1+dT+dp+dT*dp`, polinomios
Horner y división para densidad. Se compara con tolerancia relativa 1e-12. Las
pruebas rechazan además el float inmediatamente exterior a cada extremo mediante
`nextafter`; verifican estado de gas obligatorio, no finitos, incremento de densidad
con salinidad y la relación de masa rho*Bw=rho_st. Estas pruebas acreditan aritmética
y transcripción dentro del contrato, no una validación experimental de cada límite.

Los contratos adicionales de Rsw y Cw se definen a continuación; ninguna de sus
propiedades externas se infiere de la afirmación `gas_saturated=True`.

## Rsw: ecuaciones 53–57

Se leyeron las ecuaciones y su dominio en la p. 269 del original TAMU; las unidades
Rsw=scf/STB, S=wt% y T=°F están en la nomenclatura de p. 271. El contrato conserva
la convención de volumen estándar de 60 °F / 14.65 psia explícita en las ecuaciones
de gas del mismo artículo y la referencia de barril de agua ya documentada. No
admite cambiarla por parámetros ni combina scf referidos a otras condiciones.

```text
A = 8.15839 - 0.0612265 T + 0.000191663 T² - 2.1654e-7 T³
B = 0.0101021 - 7.44241e-5 T + 3.05553e-7 T² - 2.94883e-10 T³
C = -1e-7 (9.02505 - 0.130237 T + 8.53425e-4 T²
           - 2.34122e-6 T³ + 2.37049e-9 T⁴)
F = 10^(-0.0840655 S T^(-0.285854))
Rsw = (A + B pe + C pe²) F; pe = min(p, Pb)
```

`solution_gas_mccain(temperature_f=..., pressure_psia=...,
salinity_weight_percent=..., bubble_point_psia=...)` devuelve `float` en scf/STB.
Todos los argumentos son obligatorios y solo por nombre. T=100–250 °F, p y
Pb=1000–10000 psia, S=0–30 wt%, inclusive. Es la intersección del dominio del
polinomio y de la corrección salina, también para S=0; no se activa otro rango
silenciosamente para agua dulce. La fuente informa ajuste gráfico del 5% para el
polinomio y del 3% para la corrección, sin una estimación combinada nueva.

Bajo Pb se evalúa la capacidad de solución saturada a p; en Pb se evalúa a Pb;
sobre Pb el contrato conserva el contenido disuelto al valor en Pb. Se supone un
estado líquido en equilibrio con el gas correspondiente, sin gas atrapado o
sobresaturación cinética. Pb lo suministra el llamador, no procede de una API de
petróleo. No se modelan CO2/H2S, composición de gas o variaciones de composición
por agotamiento. La salida es contenido disuelto, no un balance de gas producido.

## Cw sobre/en Pb: ecuación 59 (Osif, reproducida por McCain)

```text
Cw = 1 / (7.033 p + 0.5415 SmgL - 537 T + 403300)
```

`compressibility_above_bubble_point_osif(temperature_f=..., pressure_psia=...,
salinity_mg_l=..., bubble_point_psia=...)` devuelve `float` en psi^-1. Se leyó la
fórmula impresa en McCain p. 270, no el artículo original de Osif; la atribución
indica esa procedencia. T=200–270 °F, p y Pb=1000–20000 psia,
SmgL=0–200000 mg/L, inclusive. Solo admite p>=Pb; la igualdad representa el límite
desde la rama líquida. La fuente no proporciona una estimación de precisión para
esta correlación. Los límites inclusivos son la decisión numérica del contrato.

`salinity_mg_l` significa masa de sólidos por litro de salmuera en la base de
concentración de referencia de la tabla 1, no por litro a condiciones de yacimiento.
No equivale a ppm ni a wt%. No se convierte automáticamente usando una densidad
implícita: la API exige el dato en mg/L. El denominador es positivo en todo este
rectángulo de entrada, con mínimo 265343, por lo que no hay polo interior.

## Cw bajo Pb: ensamblaje explícito de ecuaciones 60–61

```text
dRsw/dp = (B + 2 C p) F
Cw = Cl + (Bg / Bw) (dRsw/dp)
```

```python
from petro_methods.pvt.water import compressibility_below_bubble_point_mccain
cw = compressibility_below_bubble_point_mccain(
    temperature_f=220, pressure_psia=3000, salinity_weight_percent=10,
    bubble_point_psia=5000, bw_rb_stb=1.04, bg_rb_scf=0.001,
    liquid_compressibility_per_psi=3.5e-6,
)
```

T,p,S,Pb tienen el dominio y unidades de Rsw, pero se exige p<Pb. Los tres campos
externos son obligatorios, finitos y estrictamente positivos: Bw en RB/STB, Bg en
RB/scf y Cl en psi^-1. Cl representa el primer término líquido de la ecuación 60;
no es ya la compresibilidad saturada total. Deben corresponder al mismo T,p y
salmuera y compartir las condiciones estándar de Rsw. El llamador asegura su
consistencia física; la API comprueba tipos, dominios y relación de presiones, no
la procedencia de esos valores. No se asignan valores de Bg, gravedad de gas o
conversión entre salinidades por defecto. No se usa Rsw(Pb) para la derivada bajo Pb.

La fuente propone aproximar Cl con la ecuación 59 y estimar Bg mediante un gas de
gravedad 0.63; aquí ambos son externos. La API es un ensamblaje verificable de la
ecuación, no una preparación autónoma completa del fluido. El artículo describe
la precisión bajo Pb como desconocida, de orden de magnitud. No se promete
continuidad de Cw en Pb: cada función tiene una rama explícita, sin suavizado.

## Validación y rechazos de Rsw/Cw

Se mantienen las reglas previas de números y excepciones. Rsw valida tipo/finitud
de T,p,S,Pb, después sus dominios en ese orden. Cw sobre Pb hace lo mismo con
T,p,SmgL,Pb y finalmente exige p>=Pb (`BELOW_BUBBLE_POINT`). Cw bajo Pb valida
primero el estado Rsw, después tipos/finitud y positividad de Bw,Bg,Cl en ese orden,
y finalmente exige p<Pb (`NOT_BELOW_BUBBLE_POINT`). No finitos y booleanos producen
`INVALID_NUMBER`, dominios inválidos `OUTSIDE_DOMAIN`. Un resultado desbordado por
propiedades externas extremas produce `NONFINITE_RESULT` en
`compressibility_per_psi`. Argumentos ausentes o desconocidos producen `TypeError`.

La fixture agrega secciones sin cambiar los casos aceptados: seis de Rsw, cuatro de
Cw sobre Pb y tres bajo Pb. Son estados sintéticos con oráculo Decimal de 70 dígitos,
polinomios Horner y exp/log; la derivada del oráculo bajo Pb se obtiene mediante
diferencia simétrica del polinomio cuadrático, no mediante la expresión analítica
de producción. Tolerancia relativa 1e-12. Las pruebas ejercitan la entrada pública,
congelamiento/continuidad de Rsw en Pb, ramas separadas de Cw, tipos y no finitos,
valores inmediatamente exteriores a los límites, propiedades externas ausentes,
diferencia numérica de Rsw y desbordamiento. Se verifica transcripción y aritmética,
no exactitud experimental ni aplicabilidad de campo.

La casilla amplia permanece abierta: no se reproducen todas las correlaciones ni
selectores históricos. El módulo separado enlazado aporta un subconjunto subsaturado
derivado de Osif; aquí sigue fuera la preparación autónoma de
Cw bajo Pb con gas y concentración reconciliados. Tampoco se amplían los rangos de
viscosidad previamente aceptados ni se implementa un pronóstico de agua.
