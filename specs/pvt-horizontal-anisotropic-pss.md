# Horizontal centrado, penetración completa y anisotropía X/Z

Ampliación independiente de [#69](pvt-horizontal-pss.md), sin modificarlo:
`CenteredAnisotropicHorizontalPSS` en
`petro_methods._kernels.pvt.horizontal_anisotropic_pss`. Solo añade anisotropía diagonal
X/Z a la geometría centrada, paralela a Y, L=b, caja sellada homogénea y cierre
PSS monofásico ligeramente compresible. No añade penetración parcial ni
posición excéntrica. La casilla `Pronóstico físico para geometría horizontal
en los casos cotejados.` continúa **parcial**.

## Fuente, geometría y presión representativa

D.K. Babu y A.S. Odeh, *Productivity of a Horizontal Well*, SPE Reservoir
Engineering (1989), pp.417–421, [DOI 10.2118/18298-PA](https://doi.org/10.2118/18298-PA),
[copia visual del original y discusiones](https://studylib.net/doc/28408081/productivity-od-a-horizontal-well-babu-1989).
Se inspeccionaron visualmente las páginas 417–418 (PDF 1–2): ecuaciones 2–4,
geometría Fig.1, restricciones de Ec.4 y Tabla 1. La nomenclatura p.421 define
A=a*h. Para L=b, sR=0. La permeabilidad Y no interviene en este subcaso de
flujo uniforme a lo largo de toda Y; no se suministra ni se infiere ky.

Se verificó además la respuesta de los propios autores a Brigham,
*Authors' Reply to Discussion of Productivity of a Horizontal Well*, SPE
20403, mayo de 1990, p.256 (PDF 11 de la misma copia). Allí explicitan la
convención utilizada: radio físico rw y presión representativa igual a la
media aritmética del máximo y mínimo alrededor del perímetro. Se adopta
**esa convención de Babu–Odeh**. No se sustituye rw por un radio de capacidad
de elipse ni se afirma presión uniforme/isopotencial sobre el pozo.
Las discusiones muestran que son condiciones de contorno distintas, no
correcciones intercambiables de la misma API.

La fórmula espacial de flujo uniforme se usa como resistencia cuasiestática
PSS. Componerla con balance concentrado no convierte el pronóstico en la
solución transitoria de la PDE original a tasa constante, ni valida las
condiciones reales de un pozo.

## Fórmula y normalización

Para x0=a/2 y z0=h/2, defínanse R=kx/kz y u=(a/h)*sqrt(kz/kx). Ec.4 queda:

```
ln(CH) = 6.28*u/12 - 0.5*ln(u) - 1.088
D = ln(sqrt(a*h)/rw) + ln(CH) - 0.75
  = ln(h/rw) + 0.25*ln(R) + 6.28*u/12 - 1.838
J = 2*pi*sqrt(kx*kz)*b/(mu*D)
```

Los coeficientes publicados 6.28 y 1.088 se mantienen; 6.28 no se cambia
por 2*pi. La escala SI de Darcy se obtiene de la transformación diagonal
con determinante uno: x'=x/R**0.25 y z'=z*R**0.25, cuyo operador transversal
es sqrt(kx*kz) por el laplaciano escalado. La integral de flujo por unidad de
longitud da la escala 2*pi*sqrt(kx*kz)*b/mu. Esta es la misma normalización
SI de #69 y la dependencia en sqrt(kx*kz)*b de Ec.3; no usa el coeficiente redondeado de
unidades de campo ni un B implícito. q y N son volúmenes de yacimiento.

La implementación evalúa h'=h*R**0.25 y
`D=-ln(rw/h')+6.28*u/12-1.838`. Esa reducción es algebraica; no cambia el
radio físico ni promete una solución isopotencial equivalente. Al hacer
R=1, se recuperan exactamente la resistencia, J y forecast de #69.

## API y sobre de aceptación

```python
from petro_methods._kernels.pvt.horizontal_anisotropic_pss import CenteredAnisotropicHorizontalPSS

model = CenteredAnisotropicHorizontalPSS(
    permeability_x_m2=4e-13, permeability_z_m2=1e-13,
    viscosity_pa_s=0.001, box_x_m=200, box_y_m=1000,
    thickness_m=10, well_length_m=1000, well_radius_m=0.01,
    context='babu_odeh_1989_centered_anisotropic_full_penetration_pss_mean_extrema',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
assert abs(model.productivity_m3_per_pa_s/1.1799783293874435e-7-1) < 1e-14
states = model.forecast(
    [0,100,200], initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=1e-5, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
assert states[0].cumulative_m3 == 0
assert abs(states[-1].cumulative_m3 - 1e-5*(3e7-states[-1].average_pressure_pa)) < 1e-12
```

Dataclass inmutable. Todos los números deben ser int/float Python exactos de
esos tipos, positivos finitos, sin bool/subtipos; se convierten a float.
Se exigen etiquetas exactas `m2`, `m`, `Pa*s` y el contexto mostrado, que
incluye la convención de presión representativa. No convierte unidades.
Centro y dirección Y son parte del contrato, sin coordenadas ignoradas.
L=b se exige exactamente en float, sin aproximar una penetración parcial.

Sobre conservador elegido para esta implementación:

- `1 <= kx/kz <= 100`, comprobado con Fraction de los float de entrada.
- `5 <= u <= 20`, evaluado con los cocientes float suministrados.
- `b/h' >= 10` y `1e-6 <= rw/h' <= 1e-3`.

No son límites experimentales universales del artículo. Las restricciones
originales de Ec.4, a>=0.75*h*sqrt(R) y
min(x0,a-x0)>=0.75*h*sqrt(R), se satisfacen en este centro porque u>=5.
El sobre no incluye kz>kx, tensor rotado ni permeabilidades fuera de ejes.
La evaluación de longitud escalada conserva el float h' calculado, sin
encajar entradas a la frontera.

Propiedades derivadas: `anisotropy_ratio`, `scaled_aspect`,
`effective_permeability_m2`, `log_shape_factor`, `resistance` y
`productivity_m3_per_pa_s`. No son parámetros de entrada. Se calcula sqrt(kx)
por sqrt(kz) para evitar el producto kx*kz intermedio; J usa Fraction de los
float (incluido 2*pi de math) antes del redondeo final. Se rechaza J no
representable finito positivo.

`forecast` tiene los mismos argumentos y devuelve los mismos `PSSState` de
[pss_material_balance](pvt-pss-material-balance.md). `bottomhole_pressure_pa`
es **la presión representativa del perímetro definida arriba**, no una
presión local cualquiera. pi y pwf absolutos, pi>=pwf>=0; S>0 en m³/Pa
aportado explícitamente. Presiones Pa, tiempos s, q m³/s, N m³ de yacimiento.
No se deriva almacenamiento de geometría sin otros datos ni se calcula
el tiempo necesario para entrar en PSS.

## Rechazos

`AnisotropicHorizontalPSSError(ValueError)` expone `.code`: contexto,
unidades, números en orden kx/kz/mu/a/b/h/L/rw, penetración, R, u, longitud,
radio y rango de J. Códigos `unsupported_context`, `unsupported_units`,
`invalid_<nombre_del_campo>`, `unsupported_penetration`, `anisotropy_domain`,
`scaled_aspect_domain`, `scaled_length_domain`, `scaled_radius_domain`,
`productivity_range`. Los errores de forecast se propagan como
`MaterialBalanceError` de la API pública de balance. No se cambian unidades,
radios, skin o almacenamiento para rescatar una llamada rechazada.

## Oráculos, fixtures y exclusiones

[Fixture JSON](cases/pvt-horizontal-anisotropic-pss.json): tres casos **solo
sintéticos** SI, R=1,4,100. No contiene filas de tablas ni ejemplos numéricos
primarios. Un generador independiente Decimal80 evalúa Ec.3+4 sin simplificar
`ln(sqrt(a*h)/rw)` y usa sqrt(kx*kz), pi de alta precisión y exponencial para
el pronóstico. Las pruebas reproducen esa forma en una malla de 12 estados,
comprueban isotropía contra la API #69 intacta, reducción algebraica escalada,
composición con balance público, conservación, media vida, escala k/b,
inmutabilidad, etiquetas, penetración y valores extremos representables.
Tolerancias numéricas: 3e-14 relativo en J/factores sintéticos, 1e-7 Pa,
1e-13 m³/s y 1e-12 m³. No se atribuyen a precisión física.

Referencia primaria aparte: el lector puede cotejar ln(CH) con la columna
Ec.4 de Tabla 1, p.418, para aspectos escalados u=5,10,20, usando la fórmula
anterior; la diferencia absoluta máxima por redondeo es <3e-4. No se archivan
esas filas en fixtures o pruebas nuevas. La tabla verifica el factor de
aspecto, no certifica una precisión de presión o productividad para cualquier
anisotropía. La convención de presión/radio se coteja por separado con la
respuesta primaria p.256. No se infiere un error de campo de estas pruebas.

Quedan fuera: penetración parcial (requiere sR, sus ramas y otra presión
representativa longitudinal), pozo excéntrico, tensor no diagonal, presión
uniforme en el perímetro, radio equivalente de Brigham, daño/estimulación,
fronteras abiertas, fase inicial transitoria, PVT variable, multifásico y
aplicaciones de campo. No se implementa sR a partir de un nombre compartido
ni se modifica #69. No se cierra la casilla amplia de geometría horizontal.
