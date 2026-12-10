# Contrato de cobertura: pronóstico horizontal PSS en tres dominios

La capacidad comprobada consiste en obtener una resistencia geométrica,
productividad y pronóstico de balance cerrado para la **unión de tres
dominios explícitos**. Este contrato cierra la cobertura de esos dominios;
no promete todas las variantes de un artículo ni validación de campo.
No es el producto cartesiano de anisotropía, longitud y ubicación.

## Fundamento público y condiciones comunes

Fuentes primarias públicas:

1. D.K. Babu y A.S. Odeh, *Productivity of a Horizontal Well*, SPE Reservoir
   Engineering 4(4), 417–421, noviembre de 1989; DOI `10.2118/18298-PA`.
   Fig.1 y Ec.1–4 definen caja, dirección del pozo y factor geométrico;
   Ec.5–9 son el Caso 1 de entrada restringida; Ec.10–12 son el Caso 2.
2. D.K. Babu y A.S. Odeh, *Authors' Reply to Discussion of Productivity of
   a Horizontal Well*, SPE Reservoir Engineering, mayo de 1990, p.256,
   SPE 20403. Explicita el radio físico y la media de presiones extremas
   del perímetro de su formulación anisótropa, diferenciándola de un
   pozo isopotencial y de otras definiciones de radio equivalente.

Geometría común: caja sellada homogénea, dimensiones X=a, Y=b y Z=h;
pozo de radio físico rw paralelo a Y, centro X=a/2 y Z=h/2. Fluido
monofásico ligeramente compresible, viscosidad y permeabilidad constantes,
aproximación espacial PSS. La longitud del tramo es L. En el dominio
parcial, su centro longitudinal es b/2 y sus extremos son (b-L)/2 y (b+L)/2.
**Penetración parcial significa L/b, no altura perforada vertical.**

Los modelos de resistencia provienen de aproximaciones de flujo uniforme.
El pronóstico usa un cierre concentrado cuasiestático de balance; no resuelve
la PDE transitoria original a tasa constante ni calcula cuándo empieza PSS.
Los valores de presión representativa deben corresponder al dominio elegido.
Igualar numéricamente esas presiones entre dominios en una prueba sintética
no hace físicamente intercambiables sus condiciones de contorno.

## Dominios y APIs admitidas

| Dominio | Entrada pública | Longitud y permeabilidad | Presión representativa |
|---|---|---|---|
| Isótropo completo | `petro_methods._kernels.pvt.horizontal_pss.CenteredHorizontalPSS` | L=b; un k | Pwf del subcaso completo isótropo |
| Anisotropía transversal completa | `petro_methods._kernels.pvt.horizontal_anisotropic_pss.CenteredAnisotropicHorizontalPSS` | L=b; kx y kz diagonales, ejes X/Z | Media aritmética del máximo y mínimo alrededor del perímetro |
| Parcial longitudinal isótropo Caso 1 | `petro_methods._kernels.pvt.horizontal_partial_pss.CenteredPartialHorizontalPSS` | 0.5<=L/b<=1; un k; a>=0.75b | Presión representativa en el punto medio del tramo, según Ec.7 |

Contextos obligatorios, respectivamente:

```
babu_odeh_1989_centered_isotropic_full_penetration_pss
babu_odeh_1989_centered_anisotropic_full_penetration_pss_mean_extrema
babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint
```

Todos los constructores exigen `viscosity_pa_s`, `box_x_m`, `box_y_m`,
`thickness_m`, `well_length_m`, `well_radius_m`, `context`,
`permeability_unit='m2'`, `length_unit='m'`, `viscosity_unit='Pa*s'`.
Los dominios isótropos exigen además `permeability_m2`; el anisótropo exige
`permeability_x_m2` y `permeability_z_m2`, sin k isótropo ni ky implícitos.
En longitud completa el subcaso uniforme no introduce variación en Y.
No hay conversión de unidades ni selección automática de fase, tensor,
ubicación o variante. Las clases son inmutables y sus resultados geométricos
no son argumentos de entrada.

Números admitidos: int/float Python exactos de esos tipos, positivos finitos,
sin bool/subtipos, convertidos a float. Las restricciones son sobres
conservadores de implementación, no rangos de precisión empírica universal:

| Dominio | Sobre geométrico |
|---|---|
| Isótropo completo | L=b exactamente; 5<=a/h<=20; b/h>=10; 1e-6<=rw/h<=1e-3 |
| Anisótropo completo | L=b exactamente; 1<=R=kx/kz<=100; 5<=u=(a/h)/sqrt(R)<=20; con h'=h R^0.25: b/h'>=10 y 1e-6<=rw/h'<=1e-3 |
| Parcial Caso 1 | Geometría completa isótropa admisible más 0.5<=L/b<=1 y a>=0.75b; J del pozo completo de referencia representable |

La condición de pared de Ec.4 se cumple en los centros y aspectos elegidos.
Las razones de permeabilidad, penetración y condición del Caso 1 usan
Fraction de los float donde la API lo especifica; los demás cocientes se
evalúan en float. No se encajan entradas a las fronteras. J debe ser
representable finito positivo. Las reducciones exactas entre clases se
entienden **en la intersección de sus dominios**, no para toda caja admitida
por cualquiera de ellas.

## Resistencia y normalización verificadas

Para el dominio completo, u=a/h en isotropía, y u=(a/h)*sqrt(kz/kx) en
anisotropía transversal. Se conservan los coeficientes redondeados originales:

```
ln(CH) = 6.28*u/12 - 0.5*ln(u) - 1.088
D0 = ln(sqrt(a*h)/rw) + ln(CH) - 0.75
J = 2*pi*k_eff*b/(mu*D)
k_eff = k                       (isotropía)
k_eff = sqrt(kx*kz)             (anisotropía transversal)
D = D0                         (completo)
D = D0 + sR                    (parcial Caso 1)
```

La escala SI 2*pi*k_eff*b/mu es la escala de Darcy por longitud de pozo
de referencia, coherente con Ec.3. No se cambia 6.28 por 2*pi dentro del
factor geométrico ni se añade un B implícito. En el parcial, el numerador
sigue siendo **b**, porque la reducción de longitud ya está en sR.

Para el parcial centrado isótropo, p=L/b y F es la función de Ec.8–9:

```
F(x) = -x*[0.145+ln(x)-0.137*x²]              0<x<=1
F(x) = (2-x)*[0.145+ln(2-x)-0.137*(2-x)²]    1<x<2
sR = (b/L-1)*[ln(h/rw)-1.84]
     + 2*b²/(L*h)*{F(p/2)+[F(1+p/2)-F(1-p/2)]/2}
```

La implementación parcial usa una forma log1p algebraicamente equivalente
para evitar cancelación cerca de L=b. No se mezcla esta fórmula isótropa
con factores anisótropos. El radio rw es físico en las tres APIs; no se
sustituye por el radio de capacidad de una elipse isopotencial.

## Pronóstico y unidades

Todas las clases proporcionan:

```
forecast(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
         storage_m3_per_pa, pressure_unit, volume_unit, time_unit)
```

Las etiquetas deben suministrarse explícitamente como Pa, m3 y s. Se devuelve una tupla de
`PSSState` de `petro_methods._kernels.pvt.pss_material_balance`, conservando orden,
tiempos repetidos y secuencia vacía. Presiones absolutas, pi>=pwf>=0; S>0
aportado por el llamador en m³/Pa; tiempo t>=0 en s. Para cada t:

```
pbar = pwf + (pi-pwf)*exp(-J*t/S)
q = J*(pi-pwf)*exp(-J*t/S)
N = S*(pi-pwf)*[1-exp(-J*t/S)] = S*(pi-pbar)
```

J en m³/(Pa s), q en m³/s y N en m³, todos a base de volumen de yacimiento.
No son reservas económicas ni volumen de superficie. No se deriva S de
k/geometría ni se atribuye la presión media a cada punto del reservorio.
No se calculan PVT variable, cambio de fase, cronogramas o fricción de pozo.

Ejemplo sintético mínimo mediante una API existente:

```python
from petro_methods._kernels.pvt.horizontal_partial_pss import CenteredPartialHorizontalPSS
m = CenteredPartialHorizontalPSS(
    permeability_m2=1e-13, viscosity_pa_s=0.001,
    box_x_m=200, box_y_m=200, thickness_m=10,
    well_length_m=100, well_radius_m=0.005,
    context='babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
assert abs(m.productivity_m3_per_pa_s/3.717538377871317e-9-1) < 1e-13
rows = m.forecast([0,500,2000], initial_pressure_pa=3e7,
    bottomhole_pressure_pa=1e7, storage_m3_per_pa=1e-5,
    pressure_unit='Pa', volume_unit='m3', time_unit='s')
assert abs(rows[-1].cumulative_m3-1e-5*(3e7-rows[-1].average_pressure_pa)) < 1e-12
```

## Prueba cruzada portable y cobertura

`specs/cases/pvt-horizontal-coverage.json` contiene siete casos estrictamente
sintéticos SI y cinco rechazos. No contiene mediciones ni filas de tablas
primarias. El oráculo independiente en `tests/test_pvt_horizontal_coverage.py`
usa Decimal85, resistencia sin simplificar, las dos ramas de F y la solución
exponencial del balance, sin llamar a helpers privados o fórmulas simplificadas
de producción. Incluye entradas completas y resultados decimales portables.

Los siete casos distinguen:

- El completo isótropo y sus dos reducciones de identidad (kx=kz y L=b)
  producen exactamente la misma resistencia, J y pronóstico.
- Con k_eff constante, cambiar la razón transversal modifica solo el factor
  geométrico; a razón constante, duplicar k_eff duplica J sin cambiar D.
- Reducir L/b a 0.75 y 0.5 modifica sR y reduce J respecto al completo
  isótropo en la misma caja, conservando el numerador b.

Se contrastan D y J a 4e-14 relativo frente al oráculo, pbar a 1e-7 Pa,
q a 1e-13 m³/s y N a 1e-12 m³. Se verifica conservación, no mutación y
rechazo de mezclas de dominios. Son tolerancias numéricas sintéticas; no
validan error de campo ni permiten trasladar una presión medida entre
convenciones distintas.

Los errores geométricos son `HorizontalPSSError`,
`AnisotropicHorizontalPSSError` o `PartialHorizontalPSSError`, con `.code`.
Se prueban `unsupported_penetration`, `anisotropy_domain`, `case1_domain`
y `penetration_domain`; no hay fallback a otra clase. Parámetros
anisótropos adicionales en la clase parcial no pertenecen a su firma.
Los errores de tiempo, presión, S, unidades y resultados no representables
del balance se propagan como `MaterialBalanceError`.

## Qué significa el Caso 2 para este cierre

El Caso 2 está **documentado en el original**, Ec.10–12; no es una fórmula
inexistente. En isotropía su condición publicada incluye b>1.33a y a>=h,
y añade otras componentes de skin. Su implementación y cotejo serían una
**ampliación posible fuera de este contrato**, no una brecha de los tres
dominios declarados y comprobados aquí. Los coeficientes redondeados de las
condiciones del artículo no se reinterpretan como una partición automática
exhaustiva de toda caja.

Una caja alargada en Y puede admitir un pozo completo, pero su tramo parcial
no entra por ello en el Caso 1. La prueba cruzada demuestra expresamente
aceptación del completo y rechazo del parcial en esa situación. No se
requiere implementar todo el artículo para completar la capacidad acotada,
ni se puede afirmar cobertura del Caso 2 a partir de este cierre.

La cobertura queda completa **solo para la unión de los tres dominios**.
Permanecen fuera: parcial anisótropo, Caso 2 parcial, L/b<0.5, penetración
vertical, excentricidad, tensor rotado, pozo isopotencial/radio equivalente,
daño o estimulación, fronteras abiertas, transitorio inicial, multifásico,
PVT variable y escenarios de campo. No se amplían silenciosamente los
contratos existentes ni se promete paridad con otras correlaciones.
