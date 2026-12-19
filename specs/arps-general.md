# Arps hiperbólico y armónico: proyección con parámetros declarados

Alcance entregado: tasa instantánea e integral analítica mensual para `0<b<1`
(hiperbólico), `b=1` (armónico) y límite `b=0` (exponencial). Sin dependencias
externas ni biblioteca propietaria. No se implementa ajuste de q0, D o b,
selección de familia, preparación de observaciones, incertidumbre, reanclaje,
transición a declinación terminal ni corte económico. Por ello las casillas
amplias «Arps hiperbólico» y «Arps armónico» no se declaran completadas:
queda definir y validar el ajuste y sus límites de identificación. No se toca
TODO ni la API exponencial anterior.

## Fuentes públicas primarias y derivación

- J. J. Arps (1945), *Analysis of Decline Curves*, Transactions of the AIME
  160, 228–247, [DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G).
  [Registro y resumen público AIME/OneTunnel](https://onetunnel.org/documents/petroleum-economics-analysis-of-decline-curves-t-p-1758-petr-tech-sept-1944-).
  El texto completo de esta edición requiere acceso; no se usó como evidencia
  de lectura de las ecuaciones.
- H. Dou et al. (2009), *Analysis and Comparison of Decline Models: A Field
  Case Study for the Intercampo Oil Field, Venezuela*, SPE Reservoir Evaluation
  & Engineering 12(1), 68–78, [DOI 10.2118/106440-PA](https://doi.org/10.2118/106440-PA).
  [Texto público depositado por el autor](https://www.researchgate.net/publication/250089911_Analysis_and_Comparison_of_Decline_Models_A_Field_Case_Study_for_the_Intercampo_Oil_Field_Venezuela),
  sección «Analysis of Decline Models», ecuaciones 1, 2, 4 y 6. Se usa su
  relación tasa–tiempo con el exponente `n` renombrado `b`. La integral siguiente
  se deriva directamente de esa relación; los datos de campo del artículo no
  se copian ni se usan para validar este módulo.

Con `t` en días transcurridos desde el ancla y `D` nominal diario:

```
q(t) = q0 (1+b D t)^(-1/b)                  b > 0       [bbl/d]
q(t) = q0 exp(-D t)                        b = 0       [bbl/d]

F(t) = q0/[D(1-b)] [1-(1+b D t)^((b-1)/b)]  0<b<1      [bbl]
F(t) = q0/D log(1+D t)                     b = 1       [bbl]
F(t) = q0/D [1-exp(-D t)]                   b = 0       [bbl]
F(t) = q0 t                                D = 0       [bbl]
V(a,z) = F(z)-F(a)
```

El código integra localmente para evitar restar acumulados casi iguales. Si
`h=z-a`, `d=D/(1+b D a)`, `x=b d h`, `r=log1p(x)/x`, `y=(1-b)d h r`:

```
V(a,z) = q(a) h r [-expm1(-y)/y]
```

Cada cociente se toma como 1 exactamente en cero. Esto cubre `D=0`, `b→0`,
`b→1` y productos que subdesbordan a cero sin umbrales arbitrarios de b. Para
`b=0` se delega directamente al modelo exponencial anterior: igualdad exacta
de tasas, volúmenes y filas. La derivada de F es q y la integral es aditiva.

## Contrato público mínimo

```python
from datetime import date
from wellkit.decline import Arps, forecast

model = Arps(anchor=date(2024, 2, 1), q0_bbl_day=100,
              decline_per_day=2/29, b=0.5)
rows = forecast(model, as_of=date(2024, 1, 31), months=2)
for row in rows:
    print(row.month_end, row.volume_bbl, row.cumulative_bbl, row.rate_bbl_day)
```

`Arps` es inmutable, exige fecha `datetime.date` sin hora, q0 finito positivo,
D finito no negativo y b finito en `[0,1]`. Los parámetros deben ser números
reales finitos. Los booleanos y las cadenas se rechazan con `invalid_model`.
Al declarar una curva, cada parámetro `Decimal` se convierte a binary64.
Si la conversión pierde un valor no nulo al redondearlo a cero, desborda
o cambia un b interior a 1, se rechaza con `numeric_range`. Este control
evita cambiar la familia declarada. El [control de julio de 2024](../tests/test_dca_rejections.py)
integra desde el día 182 hasta el 213, con origen el 1 de enero, q0 = 100 bbl/d
y D = 0,001 d⁻¹. Resta los valores de N(t) = 100000(1 − exp(−t/1000))
para b = 0 y de N(t) = 100t/(1 + t/2000) para b = 0,5.
D es fracción nominal por día en el ancla, nunca porcentaje, pérdida efectiva
ni declinación mensual. Es coherente con `conventions.nominal_to_effective`
de #9 usando `interval=días, b=b, convention='secant'`. El D local cambia con
el tiempo para b>0. b fuera del dominio se rechaza, no se recorta.

`model.rate(at)` devuelve bbl/d al inicio de esa fecha. `model.volume(start,
stop)` devuelve bbl en `[start,stop)`, con duración estrictamente positiva.
Ambos rechazan fechas anteriores al ancla con `WellkitError` y código `before_anchor`.

`forecast` y `ForecastRow` se reutilizan del módulo mensual sin modificarlo:
`as_of` debe ser fin de mes y `months` entero no negativo, excluyendo bool.
La primera fila tiene volumen y acumulado cero; su tasa es la de `as_of+1 día`.
Las siguientes integran meses naturales completos. Etiqueta de cierre de
29 de febrero de 2024 = instante de 1 de marzo. El acumulado empieza en la
proyección, no incluye histórico. Se admiten anclas en cualquier día, aunque
la primera ventana proyectada debe empezar en o después del ancla. `months=0`
solo devuelve la fila inicial. No se redondean tasas ni volúmenes.

## Casos y límites

`cases/arps-general.json` declara entradas y resultados interoperables:
q0=100 bbl/d, D=2/29 por día, ancla 2024-02-01, referencia 2024-01-31.
Febrero bisiesto tiene 29 días y marzo 31. Con b=0,5 febrero integra 1450 bbl
y cierra a 25 bbl/d; con b=1 integra 1450 ln(3) bbl y cierra a 100/3 bbl/d.
Los valores del fixture proceden de antiderivadas evaluadas con Decimal a
60 dígitos y D racional exacto; las entradas/salidas JSON se redondean a float.

Las pruebas usan la entrada pública `forecast` y un oráculo Decimal independiente
para intervalos desplazados, aditividad, b interior y casi singular; cotejan el
módulo exponencial anterior exactamente y la conversión secante de #9. Cubren
D=0, D diminuto, b subnormal, b cercano a 1, año nuevo, bisiestos, meses cero,
validación y un intervalo de un día lejos del ancla que evita cancelación.

Precisión binary64: tolerancia ordinaria 3e-13 relativa/1e-12 absoluta y 3e-8
relativa para comparar límites a distancia 1e-8. No es una garantía universal.
Para b>0 el cálculo rechaza un producto D×días no representable. Un
subdesbordamiento puede devolver una tasa cero. Para b=0 se aplica el
[límite exponencial](arps-monthly.md#proyección-y-cierres). La proyección
rechaza resultados no finitos, incluido el acumulado, con `numeric_range`.
Un cierre que requiere una fecha posterior a diciembre de 9999 provoca
`calendar_domain`. Ambos son códigos de `WellkitError`.
No se estima EUR: el armónico con D>0 tiene acumulado ilimitado sin corte y
D=0 también. Ningún ensayo sintético prueba idoneidad física en un pozo real.

## Verificación reproducible

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m pip wheel --no-deps --wheel-dir /tmp/arps-general-wheel .
python -m venv /tmp/arps-general-venv
/tmp/arps-general-venv/bin/python -m pip install --no-deps /tmp/arps-general-wheel/wellkit-0.3.0-py3-none-any.whl
```

Copiar tests y specs/cases a una carpeta fuera del checkout y ejecutar desde
ella con `/tmp/arps-general-venv/bin/python -I -m unittest discover -s tests -v`.
El modo aislado evita PYTHONPATH y el checkout. Verificar que `__file__` apunta
a site-packages y que la metadata instalada no declara dependencias. Ejecutar
allí también el bloque Python anterior: es la entrada de usuario documentada.
El SHA de código, hash de wheel y resultado real se registran en el PR.
Solo se verifica Linux/Python disponible en Cloud; quedan sin verificar otros
sistemas, otras versiones de Python, datos de campo y ajuste de parámetros.
