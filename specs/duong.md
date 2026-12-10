# Pronóstico Duong con parámetros explícitos

Completa «Pronóstico Duong.» en el alcance declarado: modelo base de Duong,
término aditivo q∞=0, tasa e integral analítica y proyección mensual. No hay
ajuste, selección automática de familia, correlación a–m, corte económico,
EUR ni extensión con tasa aditiva. No se modifica TODO ni Arps. Biblioteca
estándar, sin código, datos o dependencias de proveedor.

## Fuente primaria pública y fórmula

A. N. Duong (2011), *Rate-Decline Analysis for Fracture-Dominated Shale
Reservoirs*, SPE Reservoir Evaluation & Engineering 14(3), 377–387,
[DOI 10.2118/137748-PA](https://doi.org/10.2118/137748-PA),
[texto público del artículo](https://www.academia.edu/120530863/Rate_Decline_Analysis_for_Fracture_Dominated_Shale_Reservoirs),
ecuación 5 y apéndice A (A-9). Se usa su relación tasa–tiempo base, sin copiar
casos de campo. La ecuación 10 con q∞ distinto de cero no está implementada.
La normalización al ancla y la integral local siguientes se derivan aquí.

Sea u=edad/(1 día), uA=edad del ancla/(1 día). a y m son adimensionales bajo
esta convención fija diaria; no se pueden trasladar parámetros definidos con
meses a esta API sin conversión. El origen define edad cero y el ancla declara
una tasa instantánea qA en bbl/d, no un volumen ni la tasa del día uno:

```
q(u) = qA (u/uA)^(-m) exp[a/(1-m) (u^(1-m)-uA^(1-m))]
G(u) = qA uA^m / a * exp[a/(1-m) (u^(1-m)-uA^(1-m))] * (1 día)
V(start,stop) = G(u_stop)-G(u_start)                    [bbl]
```

G es una primitiva con una constante arbitraria; no se devuelve como histórico.
En la forma de día uno del artículo q1 sustituye qA y uA=1. El dominio
implementado es a>0, m>1 y edad>=edad del ancla>0. La expresión es singular en
u=0 y la parametrización original divide por 1-m: se rechazan origen/ancla
coincidentes y m<=1. No se evalúan sus extensiones de límite en u=0 o m=1.
Para m próximo a 1 se usa una evaluación continua estable. Antes del máximo
la curva puede crecer: no se fuerza monotonía ni se infiere dónde empieza el
régimen de declinación. El llamador selecciona origen, ancla y parámetros.

Para no restar primitivas próximas, en un intervalo de h días desde edad u:

```
L = log1p(h/u)
z = (1-m) L
R(x) = expm1(x)/x, R(0)=1
H = a u^(1-m) L R(z)
V = q(start) u L R(z) R(H) * (1 día)
```

La tasa también usa el cambio de exponente desde el ancla y log1p. Se conserva
qA exactamente en el ancla. La integral es aditiva; el acumulado del forecast
solo representa producción futura desde la referencia.

## API, fechas y unidades

```python
from datetime import date
from petro_methods._kernels.decline.duong import Model, forecast

model = Model(origin=date(2024, 1, 2), anchor=date(2024, 2, 1),
              q_anchor_bbl_day=100, a=60, m=2)
rows = forecast(model, as_of=date(2024, 1, 31), months=2)
print(rows[-1])
```

Model es inmutable. Fechas datetime.date sin hora; parámetros numéricos int/float
finitos, sin bool/cadenas; qA>0, a>0 y m>1. `rate(at)` devuelve bbl/d al inicio
de la fecha, `volume(start,stop)` devuelve bbl en el intervalo semiabierto con
stop>start. Ambos rechazan fechas anteriores al ancla. La elección de origen
es independiente del ancla: mover el ancla conservando la edad y normalizando
qA conserva la curva, pero esta API no estima ni elige el origen.

`forecast` y ForecastRow se reutilizan sin modificar el módulo mensual anterior.
Referencia as_of de fin de mes, months entero no negativo excluido bool. La fila
inicial tiene volumen/acumulado cero y tasa de as_of+1 día. Las siguientes
integran meses completos con duraciones reales, bisiestos y cambio de año. El
cierre de 29-02-2024 representa el instante de 01-03-2024. months=0 devuelve
solo la fila inicial. Cada mes debe empezar en o después del ancla.

## Evidencia y límites

`cases/duong.json`: origen 2024-01-02, ancla 2024-02-01 (edad 30 días),
qA=100 bbl/d, a=60, m=2. Un oráculo Decimal de 70 dígitos usa directamente la
primitiva independiente `1500 exp(2) exp(-60/u)`, sin llamar al modelo.
Febrero bisiesto integra 2508,8962560611885 bbl y cierra a 69,09904491918165
bbl/d; marzo integra 1681,6055859635778 bbl. Las pruebas entran por forecast,
verifican también ancla, aditividad, normalización a otra ancla, cuadratura de
puntos medios independiente, a diminuto y m→1, fechas y errores.

Tolerancia ordinaria 2e-12 relativa/1e-10 absoluta; cuadratura independiente
2e-8 relativa y límite m→1 a distancia 1e-10 con tolerancia 1e-9. Son evidencias
de esos casos, no garantía universal binary64. Crecimiento o parámetros extremos
pueden desbordar exponentes, tasas o volúmenes; ValueError con prefijo
numeric_range lo declara. Validaciones también son ValueError. Subdesbordamientos
pueden dar cero y perder contribuciones pequeñas. No se cubre todo float finito.
El acumulado y el calendario reutilizados pueden lanzar OverflowError/ValueError
si desbordan; los años soportados por date son 1–9999.

## Reproducción

Ejecutar `PYTHONPATH=src python -m unittest discover -s tests -v`. Construir wheel
con `python -m pip wheel --no-deps`, instalarla con --no-deps en venv limpio,
copiar tests y specs/cases fuera del checkout y ejecutar allí `python -I -m
unittest discover -s tests -v`. Ejecutar allí también el bloque Python anterior
con -I; comprobar import de site-packages y ausencia de Requires-Dist. SHA exacto
y hash de wheel quedan en el PR. No verificados otros sistemas/Python, datos
reales, identificación de parámetros ni idoneidad física del modelo en un pozo.
