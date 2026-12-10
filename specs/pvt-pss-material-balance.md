# Balance cerrado monofásico lineal con productividad pseudoestacionaria

## Estado y alcance

Núcleo nuevo e independiente de la capacidad de TODO.md línea 94:
`- [ ] Balance de materiales en régimen pseudoestacionario (PSS_MB).`
La casilla permanece **parcial**. Se implementa únicamente un tanque homogéneo,
cerrado y monofásico con almacenamiento efectivo constante positivo, presión de
fondo constante y productividad pseudoestacionaria constante suministrada.
No se declara equivalencia con un controlador físico completo ni se modifica TODO.

El cliente resuelve el régimen pseudoestacionario y sus coeficientes antes de
llamar. No se predice su tiempo de inicio, ni se deriva J de permeabilidad,
geometría, skin, fronteras o propiedades. Se evalúa presión media de un tanque,
no un campo espacial de presión ni una solución transitoria de difusividad.
No se incluyen acuífero, inyección, compartimentos, multifase, gas real,
propiedades variables, presión de fondo por tramos, calendario, ajuste de
parámetros, reservas económicas ni límites operativos.

Brecha concreta para ampliar la casilla: un contrato público adicional debe
especificar cómo almacenamiento y productividad dependen de presión/estado/PVT,
la definición de volumen y su conversión, evolución temporal/condiciones de
frontera y oráculos independientes de esos escenarios. No se recuperan esas
reglas por su nombre. Wd es una capacidad distinta y no interviene aquí.

## Derivación física independiente

Se define N(t) como volumen extraído desde el origen, q(t) su tasa de extracción,
p(t) presión media y pwf la presión de fondo constante. Todos los volúmenes se
expresan en una **misma base de condiciones de yacimiento declarada y fija**.
No se pasa implícitamente de volumen de tanque a volumen de superficie.

Conservación en un sistema cerrado sin fuentes:

`dN/dt = q`, `N(0)=0`.

El almacenamiento lineal efectivo se **define** por
`N = S*(pi-p)`, S>0 constante, de donde `S*dp/dt = -q`.
Si el cliente define un volumen de referencia Vref y compresibilidad efectiva
ceff compatibles, puede suministrar S=Vref*ceff. Es una aproximación de
almacenamiento lineal constante, no la integración de una ley PVT variable ni
una inferencia automática de ceff. S tiene unidades volumen/presión.

La ley de productividad impuesta es `q = J*(p-pwf)`, J>=0 constante. Con
H=pi-pwf>=0 y λ=J/S:

```
p(t) = pwf + H*exp(-λ*t)
q(t) = J*H*exp(-λ*t)
N(t) = S*H*(1-exp(-λ*t))
```

Sustituir en las tres ecuaciones verifica sus derivadas y condiciones iniciales.
El volumen final del modelo es S*H y la tasa decae a cero; p tiende a pwf. No se
extiende la extracción por debajo de pwf ni se usa max(q,0) para ocultar un modelo
con gradiente invertido. Para J=0 el pozo no comunica: p=pi y q=N=0. Para H=0 no
hay gradiente y q=N=0. S=0 es singular y se rechaza antes de dividir.
Son balances y una ley constitutiva explícitos, no constantes ajustadas a otro
producto. El régimen espacial y la validez física de parámetros los aporta el
cliente; la solución no acredita por sí sola estado monofásico en todo el rango.

## API y unidades

```python
from math import log
from petro_methods._kernels.pvt.pss_material_balance import pss_material_balance

rows = pss_material_balance(
    [0, log(2), log(4)],
    initial_pressure_pa=300, bottomhole_pressure_pa=100,
    storage_m3_per_pa=2, productivity_m3_per_pa_s=2,
    pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
assert rows[0].rate_m3_per_s == 400
assert abs(rows[1].average_pressure_pa - 200) < 1e-12
assert abs(rows[1].cumulative_m3 - 200) < 1e-12
assert abs(rows[2].rate_m3_per_s - 100) < 1e-12
```

`pss_material_balance(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
storage_m3_per_pa, productivity_m3_per_pa_s, pressure_unit, volume_unit, time_unit)`
exige todos los parámetros y etiquetas, sin unidades implícitas:

| Magnitud | Unidad y dominio |
| --- | --- |
| initial_pressure_pa, bottomhole_pressure_pa | Pa absolutos, 0 <= pwf <= pi |
| storage_m3_per_pa | m3/Pa, estrictamente positivo |
| productivity_m3_per_pa_s | m3/(Pa*s), no negativo; cero cierra la comunicación |
| times_s | Segundos transcurridos desde el origen, finitos y no negativos |
| PSSState.average_pressure_pa | Pa absolutos, presión media |
| PSSState.rate_m3_per_s | m3/s, extracción positiva |
| PSSState.cumulative_m3 | m3 extraídos desde t=0, sin acumulado histórico añadido |

Las etiquetas obligatorias deben ser exactamente Pa, m3, s respectivamente. Se
rechazan psi, STB, días y variantes sin conversión. Los sufijos SI de parámetros
y salidas refuerzan el contrato; las etiquetas no detectan números que el cliente
haya rotulado incorrectamente. m3 es volumen en condiciones de yacimiento, en la
base fija declarada del modelo; no se asume factor de volumen de formación ni
se presenta como stock-tank m3. El cliente debe hacer cualquier conversión
explícita antes de entrar. No se añaden dependencias de PVT ni conversiones.

Números: estrictamente int/float Python finitos, excluidos bool y subtipos; se
convierten a float. No se aceptan None, NaN, infinitos o cadenas numéricas.
Un tiempo no es una fecha ni un índice de fila. Se admiten tiempos fraccionarios,
repetidos, sin ordenar y un iterable vacío. La salida es una tupla de PSSState
inmutables que conserva el orden; no se crean muestras ni se mutan entradas.
Cada consulta es desde el mismo origen y puede evaluarse sola o dentro de un lote.

## Precisión y límites numéricos

Se exige que J*H y S*H sean representables como float finito; un producto exacto
no nulo que redondea a cero también rechaza el modelo. Esta restricción evita
aprobar parámetros cuyo estado inicial o volumen final no puede representarse.
Con H=0 ambos productos son cero válidos, y no se divide por un gradiente nulo.

λ*t se forma como producto/cociente racional de los float suministrados antes de
convertirlo a float. No se desborda primero J/S ni se pierde el tiempo por una
división subnormal intermedia. Un exponente demasiado grande se evalúa en el
límite asintótico representable: p=pwf, q=0 y N=S*H.

El acumulado usa -expm1(-λ*t) para conservar incrementos pequeños. Para λ*t<1e-16
se usa su término lineal, multiplicando racionalmente por S*H antes de convertir:
la corrección relativa del término omitido es menor que 5e-17. Así, un exponente
que por sí solo redondearía a cero no borra un acumulado representable de un
almacenamiento grande. No se agrega ese incremento pequeño a una presión grande
para intentar recuperar dígitos que float no conserva.

La tasa y el gradiente decaído evitan perder un producto representable por
subdesbordamiento del factor exp aislado: para exponente >=700 se calcula la
magnitud mediante exp(log(amplitud)-exponente). El umbral es una decisión de
aritmética float, no una transición física. Los estados iniciales y casos cero
se devuelven directamente, sin log(0). Se admiten subnormales y redondeo final.
Una cola físicamente positiva puede redondear a cero; una presión puede redondear
a pwf antes de que la tasa lo haga. No se interpreta ese redondeo como un nuevo
cierre operativo ni se inventa un tiempo de corte.

Las identidades de conservación se mantienen hasta precisión float, no como
igualdad bit a bit de restas canceladas. En tiempos muy pequeños, p puede redondear
a pi mientras N es positivo representable. Las pruebas usan la solución decimal
y tolerancias absolutas explícitas; no se certifica precisión física de campo.

## Errores y orden de validación

`MaterialBalanceError(ValueError)` expone .code estable:

| Código | Condición |
| --- | --- |
| unsupported_units | Etiquetas distintas de Pa/m3/s |
| invalid_pressure | Tipo/finitud o dominio 0 <= pwf <= pi incumplido |
| invalid_storage | Tipo/finitud o S <= 0 |
| invalid_productivity | Tipo/finitud o J < 0 |
| model_range | J*H o S*H no finito/no nulo que redondea a cero |
| invalid_time | Tiempo de consulta inválido, no finito o negativo |

Se valida unidad, presiones, S, J y productos del modelo antes de consumir los
tiempos; luego cada tiempo en orden. Aun con iterable vacío el modelo se valida.
Omitir argumentos o usar un iterable roto conserva la excepción Python. Un
fallo no devuelve resultados parciales ni sustituye inválidos por cero.

## Oráculos sintéticos y aceptación

[cases/pvt-pss-material-balance.json](cases/pvt-pss-material-balance.json) contiene
solo casos nuevos. Con pi=300, pwf=100 Pa, S=2 m3/Pa y J=2 m3/(Pa*s), λ=1/s:
a t=0 se obtiene (p,q,N)=(300,400,0); a ln(2) s, (200,200,200); a ln(4) s,
(150,100,300). Son potencias de dos y conservación calculadas analíticamente,
no expectativas generadas por el método probado. Se añaden J=0 y H=0.

`tests/test_pvt_pss_material_balance.py` consume el fixture y contrasta otros
estados con exp de Decimal a 70 dígitos; comprueba N=S*(pi-p), q=J*(p-pwf),
monotonía y la integral numérica independiente de q por punto medio compuesto.
Tolerancias: 1e-12 absoluto para estados/identidades en los casos ordinarios;
2e-5 m3 para la cuadratura independiente con 2000 subintervalos. Se verifica
invariancia al duplicar S y tiempos, orden/repetidos/no mutación/inmutabilidad,
entrada vacía, unidades, parámetros singulares, fechas rechazadas y extremos.
Casos extremos incluyen t=1e-20, exponente no representable, acumulado
representable con exponente subnormal y tasa representable cuando exp(-800)
aisladamente redondearía a cero. Para este último se usa 1e-11 relativo.

El PR registra SHA exacto, SHA256 de wheel y suite completa mediante API instalada
en venv limpio y Python -I fuera del checkout. No se verifica PSS_MB completo,
parámetros inferidos, PVT variable, otras plataformas o paridad externa. El núcleo
lineal es útil dentro de sus hipótesis, pero no cierra la brecha física declarada.
