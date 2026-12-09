# Viscosidad PVT de agua: McCain 1991

## Estado y alcance

Implementado un contrato nuevo de viscosidad de salmuera líquida. Es un subconjunto
independiente de la capacidad «Correlaciones PVT de agua en los dominios cotejados»;
la casilla completa permanece pendiente. No se reproducen selectores históricos ni
se declara paridad con software ajeno.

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
para forzar un factor unitario. No se requieren condiciones estándar de volumen,
porque no se entregan Rsw, Bw ni densidad.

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

Siguen fuera de la implementación Rsw, Bw, densidad y Cw, las ramas bajo Pb y otras
correlaciones de viscosidad. No se implementan gas, petróleo, importación .PVT ni
pronósticos. El artículo original Spivey/McCain/North sugerido no fue accesible en
OnePetro en este entorno y no se extrajeron fórmulas de su resumen. No se necesita
para este subconjunto. No se incorporaron código, constantes recuperadas, datos ni
binarios del proveedor, ni dependencias de ejecución nuevas.
