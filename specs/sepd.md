# Pronóstico SEPD (exponencial estirada)

Completa «Pronóstico SEPD (exponencial estirada).» en el dominio declarado:
parámetros explícitos, tasa e integración por meses naturales. No hay ajuste,
selección de familia, cortes económicos ni cálculo de EUR. Solo biblioteca
estándar; no modifica Arps, TODO ni archivos comunes.

## Fuentes primarias públicas y fórmula

P. P. Valkó y W. J. Lee (2010), *A Better Way To Forecast Production From
Unconventional Gas Wells*, SPE 134231,
[DOI 10.2118/134231-MS](https://doi.org/10.2118/134231-MS),
[texto público del artículo, tabla 1](https://www.scribd.com/document/265114550/SPE-134231-MS).
La relación también se cotejó visualmente en B. Can (2011), *Probabilistic
Performance Forecasting for Unconventional Reservoirs With Stretched-Exponential
Model*, tesis Texas A&M dirigida por P. Valkó, tabla 3.1, ecuaciones 3.1–3.2,
página impresa 14 (PDF 27),
[repositorio institucional y PDF público](https://oaktrust.library.tamu.edu/items/292a17ae-4065-4911-a5cc-bc90b471ff55).
Se usa la relación matemática, sin copiar datos, figuras ni código de esos trabajos.

La edad t son días naturales desde el inicio de anchor. q0 es la tasa en esa
fecha (t=0), tau es un tiempo característico en días y n es adimensional:

```
q(t) = q0 exp[-(t/tau)^n]                            [bbl/d]
V(a,z) = integral_a^z q(t) dt                       [bbl]
D(t) = n/tau^n * t^(n-1)                            [1/d], t>0
```

Con tau>0 y 0<n<=1, q(0)=q0 es finita. Para n<1 la derivada y D(t) son
singulares al acercarse a t=0; no se calculan derivadas en esta API. No se
desplaza el origen a un ficticio día uno. n=0, n>1 o edades negativas se
rechazan. n=1 es el exponencial con D=1/tau; se integra analíticamente:
`V=q(a)*tau*(-expm1(-(z-a)/tau))`. No se altera el exponencial anterior.

## Integración y dominio numérico

Para n distinto de 1 se integra directamente la tasa, sin restar acumulados ni
implementar funciones gamma incompletas. En una ventana con a>0 se normaliza
por q(a), usando `exp(-E(a)*expm1(n*log1p(h*x/a)))`, E(t)=(t/tau)^n, 0<=x<=1.
En una ventana que empieza en cero se cambia t=h*x^(2/n); el integrando es
`(2/n)*x^(2/n-1)*exp(-E(h)*x²)`, multiplicado por q0*h. Se divide en su máximo
analítico interior, si lo tiene, y se normaliza por esa altura. Así se trata
la singularidad de derivada del origen sin omitir un pico estrecho entre nodos.

Se usa Simpson adaptativo, comparando cada intervalo con sus dos mitades y
corrección de Richardson (factor 15). Presupuesto de error 1e-12 de la primera
estimación normalizada por segmento, repartido al subdividir; profundidad máxima
40 y rechazo si a partir de 100000 evaluaciones de intervalos queda una
subdivisión sin resolver. Es una estimación de error numérica, no una cota
rigurosa universal. Si no converge, ValueError con prefijo integration_limit.

El cálculo de volumen para n!=1 exige **n>=2e-6 y E(stop)<=700**; fuera devuelve
ValueError con prefijo numeric_range. Son límites del evaluador, no restricciones
físicas universales. Model acepta 0<n<=1 para evaluar tasas, aunque volume puede
rechazar una ventana fuera de esos límites. Las tasas se evalúan en logaritmos;
exposiciones mayores de 2000 se tratan como infinito porque ni con el mayor q0
binary64 queda una tasa representable. Subdesbordamientos de tasa/integral o de
productos intermedios pueden perder contribuciones y devolver cero. Valores
finitos extremos no tienen garantía de precisión; volúmenes no finitos se rechazan.

## API y calendario

```python
from datetime import date
from petro_methods._kernels.decline.sepd import Model, forecast

model = Model(anchor=date(2024, 2, 1), q0_bbl_day=100, tau_days=29, n=0.5)
rows = forecast(model, as_of=date(2024, 1, 31), months=2)
print(rows[-1])
```

Model inmutable; anchor datetime.date sin hora, parámetros int/float finitos
positivos, excluidos bool/cadenas, con n<=1. `rate(at)` devuelve bbl/d al inicio
de la fecha y `volume(start,stop)` bbl en [start,stop), stop>start. No se admiten
fechas anteriores al ancla. Valores medidos, ajuste e identificación no forman
parte de este contrato. Otras entradas inválidas producen ValueError.

ForecastRow y forecast se reutilizan del módulo mensual existente sin modificarlo:
as_of fin de mes, months entero no negativo, sin bool. Primera fila de volumen
y acumulado cero, tasa al inicio del día siguiente a as_of; luego meses completos
con días naturales reales. La etiqueta de cierre de febrero representa el inicio
de marzo. El acumulado parte del forecast, sin histórico. months=0 solo devuelve
la referencia; un forecast anterior al origen falla. Desbordamientos de acumulado
o fechas fuera de date (años 1–9999) pueden lanzar OverflowError/ValueError.

## Evidencia sintética independiente

`cases/sepd.json`: q0=100, tau=29 días, origen 2024-02-01, n=0,5 y n=1. El
oráculo independiente Decimal a 70 dígitos usa, para n=0,5, la primitiva
`F(t)=2*q0*tau*[1-(1+sqrt(t/tau))*exp(-sqrt(t/tau))]`; para n=1 usa la primitiva
exponencial. No llama al integrador de producción. Febrero bisiesto con n=0,5
integra 1532,598482411269 bbl y cierra a 36,787944117144235 bbl/d; marzo integra
911,2130032237106 bbl. Con n=1 febrero integra 1833,1496206028173 bbl.

Las pruebas de API verifican los fixtures mediante forecast, n=1 contra el
módulo exponencial existente, n→1, aditividad e inicio singular. Para n=0,1,
0,25, 0,6, 0,9 y 0,99 se coteja el volumen hasta t=tau con la serie independiente
`q0*tau*sum((-1)^k/[k!*(n*k+1)])`, 40 términos. Se prueban validación y límites
numéricos. Tolerancia 2e-10 relativa/1e-10 absoluta en casos ordinarios; no es
una garantía de precisión para todas las entradas aceptadas.

## Reproducción

Ejecutar `PYTHONPATH=src python -m unittest discover -s tests -v`. Construir wheel
sin deps nuevas, instalar con --no-deps en venv limpio y copiar tests/fixtures
fuera del checkout. Desde allí ejecutar `python -I -m unittest discover -s tests
-v` y el bloque Python anterior con -I. Verificar import de site-packages y
Requires-Dist vacío. El PR registra SHA exacto, hash de wheel y resultado. No se
verifican otros sistemas/versiones de Python ni datos de campo; no se ofrece
validación física de una extrapolación real.
