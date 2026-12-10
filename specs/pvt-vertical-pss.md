# Pozo vertical centrado: productividad radial PSS finita y balance cerrado

## Alcance y trazabilidad

Implementación nueva y biblioteca estándar para un subconjunto de TODO.md línea 89
en la base `3142a6e6ee82a8bf539d99a2cd49bbc26c5f6651`:
`- [ ] Pronóstico físico para geometría vertical en los casos cotejados.`
La casilla queda **parcial**: solo pozo vertical centrado de penetración completa,
medio homogéneo/isótropo monofásico, espesor constante, disco de drenaje cerrado,
productividad PSS constante y presión de fondo constante. No hay datos o código de
proveedor ni paridad externa afirmada. No cambia TODO ni módulos existentes.

La geometría útil de flujo es el anillo rw <= r <= re, excluyendo el pozo. No es
una fractura, pozo horizontal, geometría rectangular asistida, régimen transitorio,
flujo no Darciano, gas real, PVT variable ni calibración de campo. No se predice
el tiempo de llegada al régimen PSS. No se infieren k, h, mu, radios, skin o
almacenamiento desde un histórico. Brecha concreta: otros escenarios verticales
requieren contratos y oráculos de geometría, evolución de propiedades/tiempo y
fronteras antes de extender o cerrar la casilla. No se simulan por similitud de
nombre con este cierre radial.

## Derivación independiente de Darcy y presión media

A igual espesor y almacenamiento por área, un perfil PSS con descenso uniforme
de presión reparte la tasa extraída q según el área que queda fuera de cada radio:

```
D = re²-rw²
q_in(r) = q*(re²-r²)/D
q_in(rw)=q; q_in(re)=0
```

La condición exterior es, por tanto, **sin flujo**, no presión externa constante.
La ley radial de Darcy para extracción positiva es
`dp/dr = mu*q_in(r)/(2*pi*k*h*r)`. Integrar desde la pared rw hasta r da

`p(r)-p_wall = C*[re²*ln(r/rw)-(r²-rw²)/2]/D`,
con `C=mu*q/(2*pi*k*h)`.

La presión de entrada al balance es la media por área (equivale a media de volumen
con h constante) sobre **el anillo**:

`pbar = (2/D) * integral_rw^re p(r)*r dr`.

Para comprobar el promedio sin asumir la corrección habitual:

```
integral_rw^re r*ln(r/rw) dr = re²*ln(re/rw)/2 - D/4
integral_rw^re r*(r²-rw²) dr = D²/4
F = (pbar-p_wall)/C
  = re^4*ln(re/rw)/D² - re²/(2*D) - 1/4
  = [ln(re/rw)-3/4+a-a²/4]/(1-a)², a=(rw/re)²
```

Se define el skin s como salto local adicional `p_wall-pwf = C*s`, adimensional.
Un skin negativo es un salto efectivo de estimulación suministrado, sin inferir
su mecanismo físico. Se exige F+s>0. La productividad resultante es

`J = q/(pbar-pwf) = 2*pi*k*h / [mu*(F+s)]`.

Esta fórmula finita es exacta **dentro del perfil PSS de descenso uniforme y del
promedio declarado**, no una solución transitoria exacta con pwf constante.
Cuando rw/re tiende a cero, a→0 y F se aproxima a `ln(re/rw)-3/4`; no se sustituye
esa aproximación por la expresión finita. Para un anillo estrecho,
F ~ ln(re/rw)/3. Así no se obtiene una resistencia negativa por usar -3/4 fuera
de su límite de pozo pequeño.

## Composición del pronóstico y aproximación física

`VerticalPSS.forecast` transmite este J y el almacenamiento S declarado a la
API pública de [pss_material_balance](pvt-pss-material-balance.md), sin duplicar
sus ecuaciones, validaciones o evaluación:

```
N = S*(pi-pbar), dN/dt=q, q=J*(pbar-pwf)
pbar(t)=pwf+(pi-pwf)*exp(-J*t/S)
q(t)=J*(pi-pwf)*exp(-J*t/S)
N(t)=S*(pi-pwf)*(1-exp(-J*t/S))
```

Aplicar la resistencia espacial PSS a una tasa que evoluciona es un **cierre de
modelo concentrado/cuasiestático**: no se conserva aquí toda la evolución del
perfil espacial de difusividad. No se promete que cada punto del yacimiento
satisfaga simultáneamente la PDE transitoria exacta a pwf constante. La media,
tasa y acumulado sí satisfacen el balance cerrado del núcleo #59 dentro de sus
hipótesis constantes y precisión numérica. No hay acuífero, inyección o fuente
externa que complete un volumen ausente.

S se suministra en m3/Pa y debe ser estrictamente positivo. El cliente puede
resolver S=Vref*ceff en una base consistente con el anillo y la fase, pero el
módulo no obtiene porosidad, compresibilidad ni volumen de formación. k/h/radios
no bastan para inferir S. Tanto tasa como acumulado son **volúmenes en condiciones
de yacimiento**, sin conversión oculta a superficie ni factor B asumido.

## API y unidades explícitas

```python
from petro_methods._kernels.pvt.vertical_pss import VerticalPSS

model = VerticalPSS(
    permeability_m2=1e-12, thickness_m=10, viscosity_pa_s=0.001,
    well_radius_m=1, drainage_radius_m=10, skin=1,
    context='closed_disk_centered_single_phase_pss',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
rows = model.forecast(
    [0, 100, 200], initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=1e-5, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
assert model.productivity_m3_per_pa_s > 0
assert rows[0].cumulative_m3 == 0
assert rows[0].rate_m3_per_s > rows[-1].rate_m3_per_s
assert abs(rows[-1].cumulative_m3 - 1e-5*(3e7-rows[-1].average_pressure_pa)) < 1e-10
```

`VerticalPSS(...)` es inmutable y valida al construir. k en m2, h/rw/re en m,
mu en Pa*s: todos int/float Python finitos estrictamente positivos, sin bool ni
subtipos, convertidos a float; re>rw. Skin es int/float finito con F+skin>0.
Se permite signo negativo, no se impone un máximo físico implícito. Un total
casi nulo es sensible a error de sus parámetros; el cliente debe justificarlo.
La positividad numérica no acredita plausibilidad física ni identificación.

El contexto debe ser exactamente closed_disk_centered_single_phase_pss. Etiquetas
obligatorias: m2, m, Pa*s; se rechazan md, ft y cP, sin conversión automática.
El cliente suministra los números ya convertidos a SI. Las etiquetas no detectan
una magnitud mal rotulada. No se normaliza mayúscula/espacio ni se asume un CRS.

Propiedades derivadas: geometric_resistance=F, total_resistance=F+skin,
productivity_m3_per_pa_s=J. No se pueden pasar manualmente en el constructor.
`forecast(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
storage_m3_per_pa, pressure_unit, volume_unit, time_unit)` exige Pa,m3,s y devuelve
la misma tupla de PSSState públicos que #59. Conserva orden, repetidos, tiempos
fraccionarios y entrada vacía; no muta entradas. Hereda cero de gradiente,
rechazo de almacenamiento singular, dominios de presión/tiempo y límites de
representación de J*(pi-pwf) y S*(pi-pwf). No añade acumulado histórico ni fechas.

## Estabilidad numérica

No se forman re²/rw² o re/rw cuando podrían desbordarse. Para radios próximos
se usa L=log1p((re-rw)/rw); para cociente no finito, L=log(re)-log(rw).
Sea z=1-exp(-2L), evaluado mediante -expm1(-2L). Entonces

`F = [L-z/2-z²/4]/z²`.

Cuando z<=1/2, se evita la cancelación con la serie convergente derivada de
`L=-log(1-z)/2`:

`F = sum(n=1..infinito) z^n/[2*(n+2)]`.

Se suman 80 términos con fsum; para z<=1/2 la cola es menor que
`(1/2)^81/[2*83*(1-1/2)]`, muy inferior al redondeo float de F en el punto más
exigente. La otra rama usa la expresión finita directa. Esta separación es
numérica, no un régimen físico nuevo. El anillo de radios adyacentes en float
no se sustituye por radio cero ni por una resistencia -3/4.

J se forma mediante un producto/cociente racional de los float ya validados y
2*pi de math, y se redondea una vez a float. Evita desbordamientos intermedios
de k*h que pueden cancelarse con mu. Un J no finito o positivo que redondea a
cero se rechaza. Los resultados siguen siendo float, no geometría o física exacta
arbitraria. Se heredan las precauciones de colas/acumulados pequeños de #59.

## Errores

`VerticalPSSError(ValueError)` expone .code estable. Validación: contexto, etiquetas,
parámetros positivos en orden k/h/mu/rw/re, skin, orden de radios, resistencia y J.

| Código | Condición |
| --- | --- |
| unsupported_context | Otra geometría/física/régimen |
| unsupported_units | Etiquetas distintas de m2/m/Pa*s |
| invalid_permeability_m2, invalid_thickness_m, invalid_viscosity_pa_s | Número no finito/tipo incorrecto o no positivo |
| invalid_well_radius_m, invalid_drainage_radius_m | Radio no finito/tipo incorrecto o no positivo |
| invalid_skin | Skin no finito o tipo incorrecto |
| invalid_radii | re<=rw |
| nonpositive_resistance | F+skin no positivo/finito |
| productivity_range | J fuera del dominio float finito positivo |

Los errores públicos MaterialBalanceError de #59 se propagan desde forecast sin
reintentar con otra S/unidad/contexto. No hay salida parcial ni corrección
silenciosa de radios, skin, presión o tasas negativas.

## Oráculos y aceptación

[cases/pvt-vertical-pss.json](cases/pvt-vertical-pss.json) contiene parámetros SI
nuevos sintéticos, sin atribución a un activo. Expectativas calculadas por la
fórmula finita en Decimal de 80 dígitos, ln y pi matemática de referencia, sin
llamar al módulo probado. k=1e-12 m2, h=10 m, mu=.001 Pa*s, rw=1 m, re=10 m,
skin=1. Con S=1e-5 m3/Pa y pi-pwf=2e7 Pa, los tiempos S*ln(2)/J y su doble
reducen el gradiente y la tasa a mitad y cuarto; los acumulados son 100 y 150 m3.

`tests/test_pvt_vertical_pss.py` verifica constructor y forecast instalado, igualdad
con la composición pública de #59, conservación, cero de gradiente, orden/no
mutación/inmutabilidad y errores de balance propagados. Un oráculo independiente
integra por Simpson compuesto el perfil obtenido de Darcy antes de promediar
por área, sin usar la expresión cerrada F para la expectativa. Contrasta también
con Decimal a 90 dígitos radios finitos, límite rw/re pequeño y anillo de radios
adyacentes; escala k, h, mu y skin, y ensaya cocientes de radios/productos extremos.
Tolerancias: F ordinario 1e-14 absoluto, cuadratura 1e-12, referencia decimal
2e-14 relativo, estados 1e-7 Pa, 1e-13 m3/s y 1e-12 m3. Límite -3/4 solo para
rw/re=1e-6, tolerancia absoluta 3e-11 en F; no se afirma ese error a otros radios.

El PR registra SHA exacto, SHA256 de wheel y suite instalada en venv limpio con
Python -I fuera del checkout. No se verifica pronóstico vertical completo ni
otras plataformas/versiones, escenarios excluidos, propiedades de campo o
paridad externa. Sin nuevas dependencias o cambios a los módulos compuestos.
