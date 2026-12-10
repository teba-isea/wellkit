# Horizontal centrado e isótropo, penetración completa y cierre PSS rectangular

## Alcance y estado

Núcleo independiente para parte de TODO.md línea 91 de la base
`cc41248866ee58edf7c2d27dc8c4a480c64e2b4c` o descendiente:
`- [ ] Pronóstico físico para geometría horizontal en los casos cotejados.`
La casilla permanece **parcial**. Se implementa solo un pozo centrado, paralelo
a Y, que atraviesa toda la dimensión Y de una caja sellada homogénea/isótropa,
con fluido monofásico ligeramente compresible y cierre PSS. No son ecuaciones
de Joshi estacionario ni una solución transitoria de la difusión con fronteras
abiertas. No cambia otros módulos, inventario, dependencias o infraestructura.

Brecha concreta para ampliar: penetración parcial necesita un contrato y
oráculos de skin de entrada restringida; anisotropía y ubicación excéntrica
necesitan otros factores geométricos/presiones representativas; también faltan
PVT variable, cronogramas y escenarios de campo. No se estiman coeficientes de
figuras, ni se atribuye a este subcaso el alcance de una familia completa.

## Fuente primaria y reducción verificada

Referencia primaria: D.K. Babu y A.S. Odeh, *Productivity of a Horizontal Well*,
SPE Reservoir Engineering (1989), DOI
[10.2118/18298-PA](https://doi.org/10.2118/18298-PA),
[copia visible, ecuaciones 3–4 y Tabla 1](https://studylib.net/doc/28408081/productivity-od-a-horizontal-well-babu-1989).
La geometría cerrada usa una aproximación PSS con factor CH y corrección por
penetración sR. Para L=b, sR=0. No se implementan las otras correcciones.

En isotropía, centro X=a/2 y Z=h/2, la ecuación 4 se reduce a

`ln(CH) = 6.28*(a/h)/12 - 0.5*ln(a/h) - 1.088`.

Con A=a*h, la resistencia adimensional de la ecuación 3 es

`D = ln(sqrt(a*h)/rw) + ln(CH) - 0.75`.

Los números 6.28 y 1.088 se conservan como coeficientes redondeados de la
aproximación publicada: no se reemplaza 6.28 por 2*pi para aparentar mayor exactitud.
La Tabla 1 proporciona valores aproximados y exactos del factor; se contrastan
los aspectos 5,10,20. No se copian figuras ni se invierte una gráfica para obtener
parámetros. Este es el único subcaso de la referencia que se atribuye al módulo.

## Normalización SI y composición independiente

Se usa volumen en condiciones de yacimiento. Para una línea cilíndrica de longitud
b, la integral local de Darcy sobre la superficie cilíndrica da la escala de
presión `mu*q/(2*pi*k*b)`. El coeficiente geométrico D multiplica esa escala;
por dimensionalidad y esa normalización,

`J = 2*pi*k*b / (mu*D)` en m3/(Pa*s).

No se emplea un coeficiente de unidades de campo ni un factor de formación B
implícito. A partir de las dos fórmulas anteriores se cancela el semilogaritmo
del aspecto y se evalúa de forma equivalente

`D = ln(h/rw) + 6.28*(a/h)/12 - 1.838`.

Esta reducción algebraica propia se coteja en Decimal contra la forma no
simplificada. La productividad es una aproximación de resistencia espacial; no
se presenta como una identidad exacta de Darcy en toda la caja ni se sustituye
el flujo uniforme de la formulación por condiciones de pozo distintas.

`CenteredHorizontalPSS.forecast` compone exclusivamente la API pública de
[pss_material_balance](pvt-pss-material-balance.md), suministrando J y S declarada:

```
pbar(t)=pwf+(pi-pwf)*exp(-J*t/S)
q(t)=J*(pi-pwf)*exp(-J*t/S)
N(t)=S*(pi-pwf)*(1-exp(-J*t/S))
```

Es el mismo cierre concentrado/cuasiestático del balance #59: conserva volumen
frente a presión media dentro de las hipótesis constantes. No es una resolución
transitoria de la PDE ni certifica una distribución de presión uniforme a lo
largo del pozo o un resultado de campo. t=0 es el origen de ese pronóstico ya
situado en su régimen supuesto; no calcula una fase inicial hasta alcanzar PSS.
S>0 en m3/Pa es almacenamiento efectivo del volumen cerrado y fase declarados.
No se obtiene de k/geometría sin porosidad y compresibilidad. No se interpreta el
acumulado de yacimiento como volumen de superficie ni reserva económica.

## API y dominio acotado

```python
from petro_methods._kernels.pvt.horizontal_pss import CenteredHorizontalPSS

model = CenteredHorizontalPSS(
    permeability_m2=1e-13, viscosity_pa_s=0.001,
    box_x_m=100, box_y_m=1000, thickness_m=10,
    well_length_m=1000, well_radius_m=0.01,
    context='babu_odeh_1989_centered_isotropic_full_penetration_pss',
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

`CenteredHorizontalPSS` es una dataclass inmutable validada al construir. Parámetros:
k en m2, mu en Pa*s; a=box_x_m, b=box_y_m, h=thickness_m, L=well_length_m y
rw=well_radius_m en m. Todos son int/float Python positivos finitos, sin bool ni
subtipos, convertidos a float. Se exige exactamente L=b en float, sin aproximar
una penetración incompleta a completa. El centro X=a/2,Z=h/2 y la isotropía son
parte del contexto, no parámetros libres que se ignoren silenciosamente.

Dominio elegido para este porte: `5 <= a/h <= 20`, `b/h >= 10`,
`1e-6 <= rw/h <= 1e-3`. Es una restricción explícita de evaluación y aceptación,
no un nuevo límite universal de la referencia. Asegura suficiente separación
geométrica en el subcaso elegido y conserva una resistencia positiva. Se validan
los cocientes de float suministrados; no se encaja una entrada a la frontera.
No se modela skin adicional de daño/estimulación en esta API. No hay parámetros
para anisotropía, longitud parcial o posición; contextos distintos se rechazan.

Contexto obligatorio exacto:
babu_odeh_1989_centered_isotropic_full_penetration_pss.
Unidades obligatorias exactas: m2,m,Pa*s. No convierte md,ft,cP ni decide si una
etiqueta corresponde a la unidad real del número. El cliente convierte y justifica
sus datos antes de entrar. Propiedades derivadas: log_shape_factor=ln(CH),
resistance=D y productivity_m3_per_pa_s=J. No se permiten como argumentos de entrada.

`forecast(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
storage_m3_per_pa, pressure_unit, volume_unit, time_unit)` exige Pa,m3,s y devuelve
la tupla de PSSState de #59. Presión media y pwf son absolutos; pi>=pwf>=0, S>0.
Tasa m3/s y acumulado m3 se refieren a una base fija de condiciones de yacimiento.
Se conservan orden, tiempos repetidos/fraccionarios y vacío; no se mutan entradas.
Cero de gradiente produce tasa/acumulado cero. Los rechazos de tiempo, S, presión,
unidades o productos no representables se propagan del balance público.

## Aritmética y rechazos

El logaritmo del radio relativo se usa directamente; no se forma sqrt(a*h) en
la implementación, evitando desbordamientos de área innecesarios. El producto
final de J se calcula con Fraction de los float y 2*pi de math antes de redondear;
no desborda primero k*b si mu cancela ese tamaño. J no finito o positivo que se
redondea a cero se rechaza. La precisión es float y la aproximación geométrica
publicada domina muchas diferencias; no se transforma una comparación numérica
estrecha con la fórmula en una afirmación de precisión física.

`HorizontalPSSError(ValueError)` expone .code. Orden: contexto, etiquetas, números
en orden k/mu/a/b/h/L/rw, penetración, aspecto, longitud, radio y J.

| Código | Condición |
| --- | --- |
| unsupported_context | Otro régimen/geometría/contexto |
| unsupported_units | Etiquetas distintas de m2/m/Pa*s |
| invalid_permeability_m2, invalid_viscosity_pa_s | k o mu no positivo/finito o tipo inválido |
| invalid_box_x_m, invalid_box_y_m, invalid_thickness_m | Dimensión inválida |
| invalid_well_length_m, invalid_well_radius_m | Longitud o radio inválido |
| unsupported_penetration | L distinto de b |
| aspect_domain | a/h fuera de [5,20] |
| length_domain | b/h menor que 10 |
| radius_domain | rw/h fuera de [1e-6,1e-3] |
| productivity_range | J fuera de float finito positivo |

MaterialBalanceError de #59 se propaga desde forecast. No se cambian coeficientes,
S, radio, unidades o contexto para recuperar una llamada fallida.

## Oráculos y aceptación

[cases/pvt-horizontal-pss.json](cases/pvt-horizontal-pss.json) contiene un caso
nuevo sintético SI y tres filas de la Tabla 1 pública, con procedencia explícita.
La fórmula aproximada reproduce la columna ln(CH) publicada con tolerancia
absoluta 3e-4 (valores tabulados redondeados). Usando la columna exacta para
construir otra productividad, la diferencia relativa de J es menor que 5e-4 en
los tres aspectos y dimensiones probados. Es un resultado de esos tres casos,
no una cota universal sobre toda geometría, ni una prueba de penetración parcial.

Para el caso SI se usa Decimal a 80 dígitos, ln, pi matemática de referencia y
la forma no simplificada de D, sin llamar al método probado. Se comprueban J,
resistencia y el pronóstico: a tiempos S*ln(2)/J y el doble, gradiente y tasa se
reducen a mitad/cuarto; para S=1e-5 y pi-pwf=2e7 los acumulados son 100 y 150 m3.
Se comparan además ambas formas algebraicas a 70 dígitos. Tolerancias numéricas:
1e-14 para factores, 1e-14 relativo en J sintético, 1e-7 Pa, 1e-13 m3/s y
1e-12 m3. Se verifica composición pública con #59, conservación, cero, escalado
de k/mu y longitud completa, dilatación espacial, inmutabilidad/no mutación,
fronteras del dominio, rechazos y productos extremos representables.

El PR registra SHA exacto, SHA256 de wheel, suite y ejemplo con API instalada en
venv limpio usando Python -I fuera del checkout. No se verifican pozos parciales,
fuera de centro, anisótropos, fluidos variables, campo ni otras versiones/plataformas.
Sin nuevas dependencias, código/datos de proveedor o cambios a otros módulos.
