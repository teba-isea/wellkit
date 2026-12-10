# Horizontal centrado isótropo: penetración longitudinal parcial, Caso 1

`petro_methods._kernels.pvt.horizontal_partial_pss.CenteredPartialHorizontalPSS` añade
una sola variante: segmento horizontal paralelo a Y, centrado en X, Y y Z,
longitud L<=b en una caja sellada isótropa homogénea. **Penetración significa
L/b a lo largo de Y**, no altura perforada ni penetración vertical de una capa.
Sus extremos son Y1=(b-L)/2 y Y2=(b+L)/2. No se enlaza la anisotropía de #89.

## Original y correspondencia de alcance

Babu y Odeh, *Productivity of a Horizontal Well*, SPE Reservoir Engineering
(1989), pp.417–421, [DOI 10.2118/18298-PA](https://doi.org/10.2118/18298-PA),
[copia visual](https://studylib.net/doc/28408081/productivity-od-a-horizontal-well-babu-1989).
Se inspeccionaron Ec.2–9 en pp.417–418 y Ejemplo 1/Tabla 2 en p.419.
Fig.1 y la descripción física definen L entre Y1/Y2, paralelo a Y, con L<=b.
Por tanto, la penetración longitudinal menor que la caja sí está expresada
en el original; no se deduce de un nombre genérico de pozo horizontal.

La variante elegida es **Caso 1, Ec.5–9**, reducido a isotropía y centro.
Su condición original se convierte en a>=0.75*b y b>=h. No se usan las
fórmulas adicionales del Caso 2, Ec.10–12. La presión representativa de
Ec.7 se evalúa en Ymid=(Y1+Y2)/2=b/2; no se presume presión uniforme en
todo el tramo. En isotropía no se añade la convención de promedio angular
anisótropo ni radio equivalente de #89.

## Fórmulas, ramas y normalización

Sean p=L/b y r=p/2. El original define, con logaritmos naturales:

```
F(x) = -x*[0.145+ln(x)-0.137*x²]                para 0<x<=1
F(x) = (2-x)*[0.145+ln(2-x)-0.137*(2-x)²]      para 1<x<2
Pxyz = (b/L-1)*[ln(h/rw)-1.84]
Pxy' = 2*b²/(L*h)*{F(L/(2b)) + [F(1+p/2)-F(1-p/2)]/2}
sR = Pxyz + Pxy'
```

La simetría de Ec.8–9 da `F(1+r)=-F(1-r)`. Así, en este centro,
`Pxy'=2*b²/(L*h)*[F(r)-F(1-r)]`. No se usa una rama de F para todo argumento:
la reducción incorpora explícitamente ambas ramas originales.

La resistencia de longitud completa D0 se obtiene de la API pública #69,
con la misma caja y un pozo de referencia L=b:

```
D0 = ln(h/rw) + 6.28*(a/h)/12 - 1.838
D = D0 + sR
J = 2*pi*k*b/(mu*D)
```

El numerador conserva **b, no L**: la reducción por longitud ya está en sR,
como en Ec.3 del original. La normalización SI de Darcy es la misma de #69;
los coeficientes redondeados 0.145,0.137,1.84,6.28,1.088 se conservan.
No se añade un factor B implícito: q y N son volúmenes de yacimiento.
Cuando L=b exactamente, sR=0 y se devuelven exactamente D0 y J de #69.

Para evitar cancelación cerca de L=b, se calcula d=1-p y q=(1-p)/p con
Fraction de los float de entrada, y se evalúa:

```
F(r)-F(1-r) = d*[0.145+ln(0.5)-0.137*(3+d²)/4]
             + [(1+d)*log1p(d)-(1-d)*log1p(-d)]/2
Pxyz = q*[ln(h/rw)-1.84]
Pxy' = 2*(b/h)*(1+q)*[F(r)-F(1-r)]
```

Solo L=b entra en la rama exacta completa. Una longitud float menor que b
no se encaja a penetración completa por tolerancia. La propiedad de p puede
redondearse en float; la diferencia para el skin conserva la razón racional.

## API, presión y dominio

```python
from petro_methods._kernels.pvt.horizontal_partial_pss import CenteredPartialHorizontalPSS

m = CenteredPartialHorizontalPSS(
    permeability_m2=1e-13, viscosity_pa_s=0.001,
    box_x_m=100, box_y_m=100, thickness_m=10,
    well_length_m=50, well_radius_m=0.01,
    context='babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
assert abs(m.restricted_entry_skin-10.973986716627615) < 1e-13
states = m.forecast(
    [0,1000,2000], initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=1e-5, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
assert states[0].cumulative_m3 == 0
assert abs(states[-1].cumulative_m3-1e-5*(3e7-states[-1].average_pressure_pa)) < 1e-12
```

Dataclass inmutable. Contexto y etiquetas deben coincidir exactamente con
el ejemplo. No convierte md/ft/cP. Los números son int/float Python exactos
de esos tipos, positivos finitos, sin bool/subtipos, convertidos a float.
La geometría completa de referencia debe superar todos los controles de
#69: aspecto a/h en [5,20], b/h>=10, rw/h en [1e-6,1e-3] y J completo
representable positivo. Se añaden **0.5<=L/b<=1** y **a>=0.75*b**, comprobados
con Fraction de los float. El acoplamiento de estas restricciones deja a/h
al menos 7.5 si b/h=10. No hay ajuste automático a fronteras.

Son límites conservadores de implementación, no una precisión empírica
universal. La geometría centrada asegura la distancia de Ec.4 a las paredes.
Un L/b inferior a 0.5 o geometría del Caso 2 se rechaza; no se devuelve una
aproximación de otra rama por continuidad supuesta.

Propiedades derivadas: `penetration_ratio`, `restricted_entry_skin`,
`full_penetration_resistance`, `resistance` y `productivity_m3_per_pa_s`.
No se permiten como argumentos de entrada. J usa Fraction antes de redondear
para evitar desbordamientos de productos intermedios cancelables.

`forecast` compone sin modificar [pss_material_balance](pvt-pss-material-balance.md):
presiones absolutas Pa, tiempo s, S en m³/Pa, q m³/s y N m³ de yacimiento.
`bottomhole_pressure_pa` es la presión representativa al **punto medio del
tramo** de esta aproximación. No es una distribución de presión longitudinal
ni una presión uniforme impuesta al pozo. pi>=pwf>=0, S>0, suministrado por
el cliente. El cierre concentrado/cuasiestático conserva volumen, pero no
es la solución transitoria de la PDE original a tasa constante ni calcula
la entrada en régimen PSS. No estima almacenamiento, reserva de superficie
ni PVT variable a partir de esta geometría.

## Rechazos y evidencia independiente

`PartialHorizontalPSSError(ValueError)` expone `.code`. Primero valida
contexto, después propaga los códigos de la geometría completa #69 como
este tipo de error. Después valida longitud, penetración y Caso 1. Códigos
propios: `unsupported_context`, `invalid_well_length_m`, `penetration_domain`,
`case1_domain`, `skin_range`, `productivity_range`. También conserva
`unsupported_units`, `invalid_<campo>`, `aspect_domain`, `length_domain`,
`radius_domain` y `productivity_range` de #69. Los errores de forecast
se propagan como `MaterialBalanceError`. No se cambian skin, longitud,
unidades o almacenamiento para rescatar una llamada fallida.

[Fixture JSON](cases/pvt-horizontal-partial-pss.json): tres casos SI
**solo sintéticos**, L/b=0.5,0.75,1. El oráculo Decimal85 usa las Ec.5–9
sin la reducción log1p, evalúa por separado sus tres argumentos de F y
computa la resistencia no simplificada de Ec.3–4. Las pruebas repiten una
malla sintética de 15 geometrías/longitudes, incluida la frontera a=0.75b,
y el float inmediatamente inferior a L=b. Comprueban reducción exacta a
#69, numerador b, efecto de longitud, escalado, conservación y composición
con balance público. Tolerancias numéricas: 3e-14 relativo en J/skin de
fixtures, 5e-14 relativo en skin casi completo, 1e-7 Pa, 1e-13 m³/s y
1e-12 m³. No representan error físico de campo.

Referencia primaria aparte, sin archivar filas en fixture/suite: el lector
puede reproducir Ec.5–9 con los datos completos del **Ejemplo 1, p.419**.
Las componentes de skin reproducidas difieren menos de 0.02 de las cifras
publicadas redondeadas y el skin total menos de 0.3 % de su total publicado.
Se selecciona explícitamente ese ejemplo por tener todas las entradas y las
dos ramas de F. Su ubicación y anisotropía están fuera de la API: valida
coeficientes y ramas generales del Caso 1, **no** una capacidad anisótropa
o excéntrica de esta implementación. El oráculo sintético independiente
comprueba la especialización centrada/isótropa implementada. No se promete
que el error respecto a la solución exacta sea 0.3 %; es una diferencia de
reproducción de aritmética publicada y redondeada.

Tabla 2 por sí sola no aporta dimensiones b/h, radio, tasa y todos los datos
necesarios para reproducir sus presiones dimensionales. No se inventan esos
valores ni se usa la tabla como oráculo completo de J. Tampoco se adopta el
signo tipográfico inconsistente de la sustitución de ln(CH) en Ejemplo 1:
la forma general Ec.4, ya aceptada en #69, conserva su término cuadrático
positivo. La comparación primaria anterior se limita al skin.

Quedan fuera: penetración vertical, Caso 2, L/b<0.5, anisotropía #89,
excentricidad, presión uniforme/infinite-conductivity en el tramo, daño o
estimulación, fronteras abiertas, transitorio inicial, multifásico y campo.
#69/#89 siguen intactos. La casilla `Pronóstico físico para geometría
horizontal en los casos cotejados.` permanece **parcial**.
