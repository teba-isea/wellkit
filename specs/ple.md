# Pronóstico PLE (exponencial de ley de potencia)

Completa «Pronóstico PLE (exponencial de ley de potencia).» en el dominio de
parámetros y evaluación declarado aquí: tasa e integral mensual, sin ajuste ni
selección automática. No implementa EUR, corte económico o transición por tramos.
No modifica Arps, Duong, SEPD, TODO ni archivos comunes. Biblioteca estándar,
sin código/datos legacy o de proveedor ni nuevas dependencias.

## Fuente primaria y convención de parámetros

D. Ilk, J. A. Rushing, A. D. Perego y T. A. Blasingame (2008), *Exponential vs.
Hyperbolic Decline in Tight Gas Sands — Understanding the Origin and Implications
for Reserve Estimates Using Arps' Decline Curves*, SPE 116731,
[DOI 10.2118/116731-MS](https://doi.org/10.2118/116731-MS),
[registro editorial](https://onepetro.org/SPEATCE/proceedings-abstract/08ATCE/08ATCE/SPE-116731-MS/145104),
[texto público del artículo original y presentación](https://www.scribd.com/document/499650594/SPE-116731-Ilk-Exp-vs-Hyp-in-Gas-Wells-WPres),
ecuaciones 8–10 y diapositiva 9. Se usan las ecuaciones, no sus datos de campo,
figuras, calibración ni reservas publicadas.

La ecuación 8 modela la declinación instantánea y su integral conduce a la 9:

```
D(t) = -d ln(q)/dt = D_inf + D1 t^(n-1)
q(t) = q0 exp[-D_inf t - (D1/n) t^n]
C = D_hat_i = D1/n
```

La API usa `d_hat_per_day_n=C`, coeficiente del término t^n, **no** la
declinación inicial ni D_i del Arps anterior. Con t en días, C y D1 tienen
unidades día^(-n), D_inf día^(-1), n adimensional y q0 bbl/d. Se interpreta la
etiqueta del artículo de «intercepto a un día» conforme a la ecuación 8:
`D(1 día)=D_inf+n*C*(1 día)^(n-1)`. No se identifica D1 con el total de D a un
día cuando D_inf es positivo. Las fórmulas de unidades, límites e integración
siguientes se derivan de la relación original.

## Origen, fórmula y límites de familia

`anchor` es el **origen t=0**, al inicio de esa fecha. q0 es la tasa instantánea
en ese origen, no un volumen mensual, promedio ni necesariamente la tasa máxima
medida. No se reancla una curva histórica simplemente cambiando anchor.

```
q(t) = q0 exp[-D_inf t-C t^n]                         [bbl/d]
V(a,z) = integral_a^z q(t) dt                        [bbl]
D(t) = D_inf+n*C*t^(n-1)                             [1/d], t>0
```

Dominio: q0>0, C>=0, D_inf>=0 y 0<n<=1 finitos; edades t>=0. Tasas no crecientes.
Para C>0 y n<1, q(0)=q0 es finita y la integral existe, aunque D(t) y la
derivada sean singulares al acercarse a cero. No se evalúa D(0) ni se inventa
una declinación inicial finita. n=0 se rechaza: ese límite no es uniforme en
el origen. Las entradas n>1 no forman parte de este contrato.

- D_inf=0, C>0: exactamente SEPD con `tau_days=C^(-1/n)`; la conversión debe
  ser representable para construir un Model SEPD. PLE no necesita convertir tau.
- n=1: exponencial con declinación **D_inf+C**. En este borde D_inf por sí solo
  no es el límite de D(t); para 0<n<1 sí lo es.
- C=0: exponencial con D=D_inf, para cualquier n admitido; si ambos son cero,
  tasa constante. Estos son límites algebraicos, no selección automática.
- Con ambos positivos y 0<n<1, el término instantáneo n*C*t^(n-1) tiende a cero;
  la declinación instantánea tiende a D_inf. No se reemplaza la curva por una
  exponencial a una fecha elegida ni se elimina su término t^n.

## API y calendario

```python
from datetime import date
from petro_methods._kernels.decline.ple import Model, forecast

model = Model(anchor=date(2024, 2, 1), q0_bbl_day=120,
              d_hat_per_day_n=0.13, d_infinity_per_day=0.004, n=0.5)
rows = forecast(model, as_of=date(2024, 1, 31), months=2)
print(rows[-1])
```

Model inmutable; parámetros int/float Python, sin bool/cadenas. Fechas date sin
hora. `rate(at)` retorna bbl/d al inicio de la fecha y `volume(start,stop)` bbl
en [start,stop), stop>start. No se aceptan fechas anteriores al origen.

ForecastRow y forecast se reutilizan del módulo mensual sin modificarlo.
as_of debe ser fin de mes y months entero no negativo, excluido bool. Fila
inicial con volumen/acumulado cero y tasa de as_of+1 día; luego integrales de
meses completos con días reales, bisiestos y cambios de año. Etiqueta de cierre
de 29-02-2024 significa inicio de 01-03-2024. El acumulado empieza en el
forecast, sin histórico. months=0 solo devuelve la referencia. Cada intervalo
proyectado debe empezar en o después del origen.

## Evaluación estable y límites numéricos

Se evalúa log(q)=log(q0)-E(t), E=D_inf*t+C*t^n; q0 se conserva exactamente en
cero. Para evitar desbordar C*t^n se calcula en logaritmos. Si ese término
supera 2000, se trata como infinito: ni con q0 máximo binary64 queda una tasa
representable. Esto no constituye una tasa mínima o corte económico.

Las ramas exponenciales son analíticas, con expm1 para evitar cancelación y
una forma que conserva el límite constante para D diminuto. Si D*h desborda,
la integral unitaria usa 1/D. Un coeficiente exponencial no finito se rechaza.

En el caso genuinamente mixto, C>0 y n<1, el volumen exige **n>=2e-6 y
E(stop)<=700**. Son cotas del evaluador numérico, no físicas. Fuera de ellas
se rechaza la ventana con ValueError y prefijo numeric_range. La tasa admite
el dominio matemático completo declarado, aunque la integral pueda rechazarlo.

Para a>0 se integra la tasa normalizada por q(a) en x∈[0,1], usando el cambio
local estable `D_inf*h*x+C*a^n*expm1(n*log1p(h*x/a))`. Para a=0 se cambia
`t=h*x^k`, k=2/n. El integrando normalizado proviene de:

```
k*x^(k-1)*exp(-A*x^k-B*x²), A=D_inf*h, B=C*h^n
```

Se divide en el máximo interior cuando existe: raíz única de
`k*A*x^k+2*B*x²=k-1`, refinada con 60 bisecciones; si no, el máximo está en 1.
Se escala por su altura para resolver picos sin perderlos entre nodos. La
integración propia usa Simpson adaptativo y corrección de Richardson (factor
15), presupuesto 1e-12 de la primera estimación normalizada por segmento,
profundidad 40 y rechazo si tras 100000 intervalos queda una subdivisión sin
resolver. No se importan helpers privados de SEPD ni se modifica ese código.

El error estimado de Simpson no es una cota rigurosa universal. Si no converge,
ValueError con prefijo integration_limit; si malla/volumen exceden rango,
numeric_range; entradas inválidas, ValueError. Binary64 puede subdesbordar a
cero o perder contribuciones pequeñas; no se garantiza precisión para todo
float finito extremo. Calendario/acumulado reutilizados pueden lanzar
OverflowError/ValueError al salir de años 1–9999 o desbordar el acumulado.

## Oráculos sintéticos y validación

`cases/ple.json`: q0=120 bbl/d, C=0,13 día^(-0,5), D_inf=0,004/d, n=0,5,
origen 2024-02-01. Referencia 2024-01-31, dos meses. El oráculo integra en
Decimal a 80 dígitos, con Gauss–Legendre de 16 nodos y 8 paneles, tras t=u²:
`2*q0*u*exp(-D_inf*u²-C*u)`. Las raíces de Legendre se obtienen por Newton
en Decimal y los pesos por `2/[(1-x²)P16'(x)²]`. Al duplicar a 16 paneles el
resultado cambia menos de 1e-60 bbl. Es independiente del Simpson de producción.
Febrero integra 2101,075377288013 bbl y cierra a 53,059839183075646 bbl/d;
marzo integra 1324,0483715987175 bbl y cierra a 34,48471121984864 bbl/d.

Las pruebas entran por forecast, cotejan n=1 y C=0 con el exponencial existente,
D_inf=0 con SEPD para varios exponentes, ambos positivos con el fixture y con
una doble serie integrada independiente a un día:
`q0*sum[(-D_inf)^j*(-C)^k/(j!*k!*(j+n*k+1))]`. También prueban n→1,
singularidad inicial, aditividad, constante, fechas y rechazos de rango.
Tolerancias ordinarias 2e-10 relativa/1e-10 absoluta, y 2e-9 para n→1 a
separación 1e-10; son evidencias de esos casos, no garantías universales.

## Verificación reproducible

Desde el checkout, `PYTHONPATH=src python -m unittest discover -s tests -v`.
Construir wheel con `python -m pip wheel --no-deps`, instalar con --no-deps en
venv limpio sin system-site-packages, copiar tests/specs/cases fuera del repo y
ejecutar allí `python -I -m unittest discover -s tests -v`. Ejecutar también
el ejemplo anterior con -I; confirmar import de site-packages, hash fuente igual
al instalado y Requires-Dist vacío. SHA exacto, hash de wheel y resultados se
registran en el PR. No se verifican otros sistemas/versiones de Python ni datos
de campo; no se afirma idoneidad física de una proyección real.
