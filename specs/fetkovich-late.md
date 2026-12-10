# Fetkovich: rama tardía de declinación declarada BDF

## Estado y fuente primaria

Entrega **parcial** de «Fetkovich en régimen tardío». Implementa evaluación,
integración, escalado por punto de cotejo y ajuste de tasas con **b fijado**.
No completa selección/estimación libre de familia, identificación física de
escalas o el procedimiento gráfico completo. TODO.md no se modifica.

M.J. Fetkovich, *Decline Curve Analysis Using Type Curves*, SPE 4629, JPT,
junio de 1980, pp. 1065–1077. Se descargó el
[original completo alojado en TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P648_17A/P648_17A_Lectures/20170412_P648_17A_Lec_18_SPE_004629_PA_%5BPDF%5D.pdf).
Se inspeccionaron visualmente pp. 1066–1068 y 1071 (PDF pp. 2–4 y 7), además
del texto y nomenclatura. No se digitalizaron curvas ni se copiaron casos de
campo, figuras, código o datos ajenos. El fixture es sintético e independiente.

Ecuaciones 1–5 y Fig. 1: familia Arps, `0 <= b <= 1`, con
`q_Dd=q/q_i`, `t_Dd=D_i*t`. Ecuaciones 9–22, Fig. 3 y discusión de Fig. 4:
el modelo finito monofásico ligeramente compresible a presión de fondo constante
converge a la rama exponencial de agotamiento. No se deduce que toda rama con
b>0 sea una solución monofásica de esa geometría. La API distingue dos bases:

- `single_phase_constant_pwf`: rama exponencial, exige b=0. El cliente afirma
  el régimen BDF y la adecuación de productividad/almacenamiento constantes.
- `empirical_arps_bdf`: familia tardía empírica b en [0,1], declarada por el
  cliente. No infiere mecanismo, gas disuelto ni exponente de contrapresión.

Las curvas transitorias radiales de Figs. 2–4 **no se implementan ni conectan**.
No se estima `r_e/r_w`, tiempo de transición o régimen a partir de los datos.
`bdf_since` es una afirmación del llamador, nunca un resultado del ajuste.

## Escalas, origen y dominio

Las entradas públicas son `petro_methods.decline.late_from_match` y
`petro_methods.decline.fit_late` con `RateTimeFixedB`.

`LateBDF(origin, bdf_since, rate_scale_bbl_day, decline_scale_per_day, b, basis)`:

- Fechas exactamente `datetime.date`, sin datetime ni conversión implícita.
- `origin` es el origen matemático de la curva de declinación; no es un origen
  radial `t_D`, el inicio inferido de producción ni necesariamente el comienzo
  de BDF. `bdf_since >= origin`; se prohíbe evaluar/integrar antes de esa fecha.
- `rate_scale_bbl_day = q_i > 0`: tasa instantánea de petróleo de superficie
  en bbl/day extrapolada matemáticamente al origen declarado.
- `decline_scale_per_day = D_i > 0`: declinación nominal inicial por día;
  no efectiva, porcentaje, constante de tiempo ni declinación local posterior.
- b es adimensional en [0,1], sin selección automática. `basis` es obligatorio.
- Números: int/float exactos Python finitos; no bool, subclases, None o textos.

Con `elapsed=(at-origin).days`, la familia es

```text
t_Dd = D_i * elapsed
q_Dd = exp(-t_Dd)                         b=0
q_Dd = (1 + b*t_Dd)^(-1/b)               0<b<=1
q(at) = q_i * q_Dd
```

`dimensionless(at)` devuelve `(t_Dd,q_Dd)`. Se usa log1p y el límite continuo
en cero. `rate(at)` y `volume(start,stop)` delegan en la API pública
`Arps`, sin reimplementar su integración de calendario.
La integral cubre [start,stop) y devuelve bbl; stop debe ser posterior a start.
No se ajusta un volumen mensual como si fuese una tasa instantánea.
El contrato rechaza escalas no representables y producción positiva que
subdesborde a cero; no interpreta esos fallos como un corte físico.

### Punto de cotejo explícito

`petro_methods.decline.late_from_match` exige origin, bdf_since, at, rate_bbl_day, t_dd, q_dd, b y basis.
El punto debe estar en BDF y después del origen, con tasa, t_dd y q_dd positivos.
Comprueba q_dd contra la familia elegida (tolerancia relativa 1e-10, absoluta 0).
No elige un punto ni estima b. Devuelve las dos escalas:

```text
q_i = rate_bbl_day / q_dd
D_i = t_dd / (at-origin).days
```

Una sola coincidencia aporta escalas **condicionadas** a b y a los orígenes
declarados; no identifica la familia ni demuestra que el histórico esté en BDF.
La tolerancia admite redondeo numérico, no una lectura gráfica arbitraria.

### Diferencia con parámetros físicos y variables radiales

En el original, `q_D` de Eq. 6 y `t_D` de Eq. 7 incluyen k, h, mu, B, phi,
c_t, r_w y presiones. Las Eqs. 20–22 relacionan esas variables radiales con
q_Dd/t_Dd usando `r_e/r_w`. No son intercambiables: estas API no reciben q_D/t_D.
No incluyen radios, permeabilidad, porosidad ni propiedades PVT ocultas.

Para el ejemplo monofásico, el cliente aporta S (bbl/psi), J (bbl/day/psi),
p_i y p_wf absolutos (psia). De almacenamiento lineal y productividad constante:

```text
S * dp/dt = -J * (p-p_wf)
q_i = J * (p_i-p_wf),  D_i = J/S
q(t) = J*(p_i-p_wf)*exp(-J*t/S)
```

Esto corresponde a las Eqs. 9–16 con `N_pi=S*p_i` y
`(q_i)_max=J*p_i`. `N_pi` en el artículo es la producción acumulada idealizada
hasta presión cero, no una estimación universal de reservas recuperables.
`q_i/D_i=S*(p_i-p_wf)` depende de esos supuestos y no se entrega como reservas.
El ejemplo **suministra** S/J/p_i/p_wf: no los deduce de las escalas ajustadas.
Inferir k o volumen de drenaje exigiría geometría, propiedades y presión
independientes, además de un contrato y validación propios. Esa inversión queda
fuera del módulo. Tampoco se extrapola este tanque a gas/PVT variables o multifase.

## Ajuste tardío de b fijado

El núcleo `petro_methods._kernels.pvt.fetkovich_late` recibe
`fit_late(observations, *, origin, bdf_since, b, basis,
reference_rate_bbl_day, rate_bounds_bbl_day, decline_bounds_per_day)` consume
pares `(date, tasa instantánea positiva en bbl/day)`. Exige al menos tres fechas
distintas dentro de BDF, ordena sin mutar y rechaza duplicados, ausencias y cero.
No selecciona silenciosamente una ventana ni filtra datos transitorios.

Reutiliza **sin modificar** `decline.classic_rate_time.fit_rate_time`:

- b=0: mínimos cuadrados de `ln(q/qref)`.
- b fijo en [1e-6,1]: mínimos cuadrados de `(q/qref)^(-b)`.
- qref positivo explícito; límites q_i positivos finitos y D_i no negativos
  finitos obligatorios, cada par cerrado y ordenado; parámetros fijados permitidos.
- El solver público resuelve las restricciones en el objetivo transformado.
  Los objetivos de distintas b no se comparan para seleccionar familia.
- Un resultado D_i=0 se rechaza: no define una escala temporal de declinación.
  Una curva constante puede requerir otro contrato; no se inventa D_i.

`LateFit` conserva modelo, `RateTimeFit` original (SSE transformada, restricciones
activas y conteos), SSE adicional en tasa original en `(bbl/day)^2` y diagnósticos
de b/origen/BDF declarados. La SSE de tasa original es informativa, **no** el
objetivo minimizado. No hay confianza estadística o prueba de identificación.
Para evaluación se acepta todo b en [0,1]; para ajuste se conserva el dominio
del solver público, sin extender su comportamiento a `0<b<1e-6`.

El ajuste numérico es una decisión de este contrato nuevo; no se atribuye al
artículo un algoritmo de regresión automática. Fetkovich advierte en p. 1066
que las familias son difíciles de distinguir en el tramo t_Dd pequeño (Fig. 1),
y el ejemplo de p. 1072 muestra interpretaciones no únicas. Fijar b evita
presentar una escala condicional como identificación libre de la familia.

## Ejemplo BDF sintético reproducible

```python
from datetime import date
from math import exp
from petro_methods.decline import RatePoint, RateTimeFixedB, fit_late, late_from_match

# Entradas físicas declaradas, no resultados del ajuste:
pi, pwf = 3000.0, 1000.0       # psia absolutas
J, S = 2.0, 200.0             # bbl/day/psi y bbl/psi
origin, since = date(2024, 2, 1), date(2024, 2, 11)
model = late_from_match(origin=origin, bdf_since=since,
    at=date(2024, 5, 11), rate_bbl_day=J*(pi-pwf)*exp(-1),
    t_dd=1, q_dd=exp(-1), b=0, basis="single_phase_constant_pwf")
assert abs(model.rate_scale_bbl_day-4000) < 1e-9
assert abs(model.decline_scale_per_day-.01) < 1e-14
observations = [RatePoint(day, model.rate(day)) for day in
    [since, date(2024, 3, 12), date(2024, 4, 11), date(2024, 5, 11)]]
settings = RateTimeFixedB(
    b=0, reference_rate_bbl_day=4000, rate_bounds_bbl_day=(1000, 10000),
    decline_bounds_per_day=(0, .1),
)
result = fit_late(observations, settings, origin=origin, bdf_since=since,
                  bdf_until=date(2024, 5, 11), basis="single_phase_constant_pwf")
print(result.model.rate_scale_bbl_day, result.model.decline_scale_per_day)
print(result.model.rate(date(2024, 5, 11)))
print(result.model.volume(since, date(2024, 5, 11)))
```

## Rechazos y evidencia

`FetkovichError(ValueError).code` es uno de: `invalid_number`,
`positive_required`, `date_required`, `bdf_before_origin`, `invalid_b`,
`invalid_basis`, `single_phase_requires_exponential`, `outside_declared_bdf`,
`numeric_range`, `invalid_interval`, `positive_match_elapsed_required`,
`inconsistent_match`, `unsupported_fit_b`, `insufficient_points`,
`duplicate_date`, `zero_decline_no_time_scale`. Argumentos obligatorios ausentes
y pares mal formados conservan errores Python; validación de límites y errores
numéricos del ajustador público conservan sus `ValueError` documentados.

[Fixture JSON](cases/fetkovich-late.json): exponencial, hiperbólica b=1/2 y
armónica con tasas/integrales calculadas por antiderivadas Decimal de 80 dígitos,
más el tanque exponencial con S/J/presiones explícitos. Incluye febrero bisiesto
y fechas irregulares. El fixture no reproduce mediciones del artículo.
Pruebas adicionales: ajuste ruidoso contra regresión Decimal independiente,
restricciones activas, cotejo público Arps, aditividad, límites b→0, dominio
BDF, punto de cotejo inconsistente, datos constantes y rangos de float.

Entrega: wheel sin dependencias de ejecución nuevas, venv limpio fuera del
checkout, tests/fixtures copiados sin fuentes, Python -I, imports en
site-packages, suite completa y ejemplo público. SHA, versiones, wheel/hash,
comandos, resultados y artefactos de validación en el PR de entrega, sin una
ruta de workspace requerida.
No se verifican campo, transitorios radiales, transición, inversión física,
selección libre de b o paridad con otro evaluador. La casilla amplia queda parcial.
