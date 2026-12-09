# Vertical centrado en rectángulo cerrado: shape factor y cierre PSS

## Alcance y contraste recuperado

Base `1e7126bc6be02ee2530120d74a40c12117b1c10f`. Amplía el caso vertical de
TODO.md L89, `Pronóstico físico para geometría vertical en los casos cotejados.`
Cubre el **rectángulo cerrado centrado** dentro del dominio de fuente lineal,
pozo pequeño, 1≤relación de lados≤4, penetración completa, medio homogéneo/isótropo,
monofásico, espesor y propiedades constantes. El caso declarado queda cubierto;
la casilla vertical general sigue parcial para otros dominios/transitorios o
restricciones recuperadas sin contrato independiente. No cambia TODO ni #63.

Se contrastó evidencia descriptiva de ofm-recovery en
`47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef`:

- [physical-pvt-recovery/README.md](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/physical-pvt-recovery/README.md)
  distingue radial rectangular asistida de otras rutas y no acredita por ello
  un contrato completo de PVT variable radial rectangular.
- [physical-scale-audit.md](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/physical-pvt-recovery/docs/physical-scale-audit.md)
  identifica X/Y como dimensiones totales de la radial rectangular.
- [pss-geometry-validation/README.md](https://github.com/teba-isea/ofm-recovery/blob/47f2893ca2483b2c1b994ec5ea7f14cf63d6c3ef/pss-geometry-validation/README.md)
  trata fractura/horizontal y su reducción PSS a área equivalente; esa invariancia
  **no** establece un shape factor de vertical rectangular centrado.

No se encontró en esas descripciones un CA de Dietz ni una ubicación centrada
que permitan afirmar paridad numérica de este nuevo modelo con el recuperado.
Se aporta una geometría publicada **independiente**, sin copiar código,
selectores, datos/resultados por caso o peculiaridades del evaluador antiguo.
El anillo finito circular de #63 no se transforma en un rectángulo cambiando su
radio; su implementación permanece intacta.

## Fuente primaria legible y convención

[Gao, Hu, Duan y Ai (2019), Energies 12(1),176](https://doi.org/10.3390/en12010176),
Apéndice A, ecuaciones A9–A12, publica CA mediante la función de influencia de un
rectángulo y sitúa el pozo en el centro al evaluarlo. La Tabla A1 da, entre otros,
los valores redondeados CA=30.88,21.84,5.38 para lado largo/corto=1,2,4
(su ky es 1/rho).
El artículo atribuye esa función a Valkó et al. (2000); no se afirma lectura
del texto completo de ese original. Aquí solo se usa esa geometría puntual: no sus optimizaciones de fracturas.

La especialización centrada se deriva a continuación, no interpola o extrapola
esa tabla. La fuente HTML es legible; no se atribuye lectura de la tabla original
completa de Dietz 1965 a partir de su abstract. Las constantes de tres casos
publicados son cotejo de redondeo, no calibración de CA a resultados de proveedor.

Se fija la convención mediante

`F = (pbar-p_wall)/(q*mu/(2*pi*k*h))`
`  = 0.5*ln[4*A/(exp(gamma_E)*CA*rw²)]`,

con gamma_E=0.57721566490153286... (Euler–Mascheroni), **no** exp(gamma_E)=1.781...
como exponente adicional. Skin s se suma a F: p_wall−pwf=(q*mu/(2*pi*k*h))*s.
El flujo q usa volumen de yacimiento; no hay factor B de superficie oculto.

## Derivación centrada y evaluación sin extrapolar CA

Sean a=lado corto, b=lado largo, rho=b/a. En coordenadas normalizadas por a, el
pozo está en (1/2,rho/2). La parte polinómica de la función de influencia en el
centro vale pi*rho/6. Solo contribuyen modos pares en la parte trigonométrica,
con factor coth(n*pi*rho). Al separar coth(x)=1+2/(exp(2x)−1) y usar
Σ cos(n*theta)/n=−ln(2*sin(theta/2)), el límite de la fuente puntual da

`ln(CA) = ln(16*pi²*rho) - gamma_E - pi*rho/3`
`         - 4*sum(n>=1) 1/[n*(exp(2*pi*rho*n)-1)]`.

Esta serie calcula CA para cada rho del dominio; no busca dos filas de una tabla
para interpolarlas, ni admite proporciones fuera de [1,4]. La implementación usa
q=exp(−2*pi*rho) y 16 términos q^n/[n*(1−q^n)], evitando exponenciales grandes.
La cola en ln(CA) es menor que
`4*q^17/[17*(1-q)^2]`, inferior a 2e−47 para rho≥1. El error numérico dominante es
float, no ese truncamiento. No se ofrece un CA ingresado por el usuario.

## Geometría, radio y promedio

Las entradas side_x_m y side_y_m son **lados completos**, no semiejes o distancias
pozo-frontera. El pozo está exactamente en su centro; no hay parámetros de offset
que se ignoren. Se permite intercambiar x/y sin cambiar el resultado.

A=side_x*side_y es el área **completa** del rectángulo en el modelo de fuente
lineal. No se resta pi*rw²: CA usa una fuente de área cero y rw es el radio de
corte logarítmico del pozo. No se afirma una solución finita exacta para una
cavidad circular de radio arbitrario, a diferencia del anillo explícito de #63.
Se exige rw/min(lados)≤1e−3; es un límite conservador de este contrato de pozo
pequeño, no una cota publicada universal de error de radio finito.

La presión pbar es la media por área de todo el rectángulo (equivale a media por
volumen con h constante y propiedades uniformes). equal_area_radius_m=sqrt(A/pi)
es solo un descriptor de área: **no** sustituye el rectángulo por una frontera
circular ni determina F con ln(re/rw)−3/4. Rectángulos de igual área y distinta
proporción conservan distinto CA, resistencia y productividad.

## PSS frente a steady y composición temporal

La geometría satisface frontera exterior **sin flujo**, no presión externa
constante. Para el perfil PSS de caída uniforme y extracción constante, escriba
p(x)=pbar−[q*mu/(2*pi*k*h)]*G(x), con media(G)=0. Entonces

`-laplaciano(G)=2*pi*(delta_pozo-1/A)`, `derivada_normal(G)=0` en el borde.

La parte regular en el centro define el radio logarítmico y F anterior. No es una
solución steady con aporte por el borde. No se determina aquí el tiempo de llegada
al régimen PSS ni se evalúa un transitorio por difusión.

La productividad SI resultante es

`J=q/(pbar-pwf)=2*pi*k*h/[mu*(F+skin)]`.

Su `forecast` compone directamente la API pública #59 con este J y almacenamiento
S **suministrado** en m3/Pa. No deduce S de geometría/k/h ni mezcla área de inventario
y de resistencia. El S del cliente debe ser coherente con la fase y el depósito
de área A que está modelando. Presión en Pa absolutos, tiempo en s, q en m3/s y
acumulado en m3 de yacimiento, nunca stock-tank implícito.

La evolución a pwf constante usa el cierre de tanque de #59: N=S*(pi−pbar),
q=J*(pbar−pwf), pbar=pwf+(pi−pwf)*exp(−Jt/S). Mantener la resistencia espacial PSS
cuando q varía es una aproximación concentrada/cuasiestática; **no** afirma que el
perfil completo sea una solución exacta de la PDE transitoria para esa pwf. No
hay acuífero, inyección, otras fases, anisotropía, penetración parcial, PVT variable,
fractura, geometría inclinada o corrección no Darciana.

## API y validación explícita

```python
from petro_methods.pvt.vertical_rectangle_pss import CenteredRectanglePSS
m = CenteredRectanglePSS(permeability_m2=1e-12, thickness_m=10,
    viscosity_pa_s=0.001, well_radius_m=0.1, side_x_m=1000, side_y_m=2000,
    skin=1, context="closed_rectangle_centered_line_source_single_phase_pss",
    permeability_unit="m2", length_unit="m", viscosity_unit="Pa*s")
rows = m.forecast([0,500,1000], initial_pressure_pa=3e7,
    bottomhole_pressure_pa=1e7, storage_m3_per_pa=1e-5,
    pressure_unit="Pa", volume_unit="m3", time_unit="s")
```

Dataclass inmutable, derivadas no suministrables: area_m2, aspect_ratio,
equal_area_radius_m, dietz_shape_factor, geometric_resistance=F,
total_resistance=F+skin y productivity_m3_per_pa_s. No altera #63 ni hereda una
aproximación circular. Contexto/etiquetas deben coincidir exactamente con el ejemplo.

Parámetros int/float Python exactos, sin bool/subtipos, finitos y convertidos a
float. k/h/mu/rw/lados deben ser positivos. Skin finito puede ser negativo como
salto efectivo declarado, pero F+skin debe ser estrictamente positivo/finito.
No hay un epsilon que recorte un total pequeño: tal caso es sensible a parámetros
y debe justificarse externamente, sin claim de identificación o plausibilidad.

Área y J se forman racionalmente a partir de los float para evitar productos
intermedios que desbordan. Ambos deben ser finitos positivos representables como
float, sin subdesbordar a cero. F se calcula con logaritmos separados de lados/rw,
sin formar A/rw². Las salidas siguen siendo float, no aritmética física exacta.
forecast conserva el contrato #59 (orden, repetidos, lista vacía, unidades y errores)
sin reintento, clipping o cambios de S/pwf.

RectanglePSSError(ValueError) expone `.code` con texto estable:
unsupported_context, unsupported_units, invalid_permeability_m2,
invalid_thickness_m, invalid_viscosity_pa_s, invalid_well_radius_m,
invalid_side_x_m, invalid_side_y_m, invalid_skin, unsupported_aspect_ratio,
well_not_small, area_range, nonpositive_resistance, productivity_range.
Los MaterialBalanceError de #59 se propagan desde forecast. No hay salida parcial.

## Oráculo independiente de Neumann y referencias tabuladas

[cases/pvt-vertical-rectangle.json](cases/pvt-vertical-rectangle.json) contiene
geometría SI sintética y resultados de cuadratura mpmath de 50 dígitos, sin usar
la serie CA implementada. La construcción del oráculo parte del núcleo de calor
Neumann en el centro de un rectángulo de lados 1,rho:

`K_L(t)=1/L * [1+2*sum(n>=1) exp(-4*pi²*n²*t/L²)]`.

Para separar la singularidad logarítmica, define

`Creg=ln(2)-gamma_E + 2*pi*integral_0^inf`
` [K_1(t)*K_rho(t) -1/rho -exp(-t)/(4*pi*t)] dt`.

El término 1/rho elimina el modo constante y fija media(G)=0; el término libre
regulariza la singularidad. Para t pequeño usa la forma equivalente por imágenes,
no la serie de coth de la implementación. CA=4*rho*exp(−gamma_E−2*Creg).
Con lados físicos a,rho*a, F=−ln(rw/a)+Creg. Esta es una solución numérica
independiente de la misma ecuación espacial PSS, no ajuste a la tabla.

El test además repite la cuadratura con biblioteca estándar en log(t), Simpson
compuesto de 8192 subintervalos, dominio t=[exp(−20),40], contribución asintótica
inferior e imágenes/autovalores. Compara CA con tolerancia 2e−8. El fixture de
alta precisión se contrasta a 4e−13 en CA, 2e−14 en F y 3e−14 relativo en J.
mpmath se usó solo para generar referencias; no es dependencia del paquete/tests.

En rho=1,1.5,2,4, CA numéricos son aproximadamente 30.88110623049673,
27.63764446212054,21.83623962612638,5.378109860083861. Los tres casos de Tabla A1
se comparan con tolerancia absoluta 0.005, consistente con su redondeo a dos
decimales, sin forzar identidad a tablas antiguas de distinta precisión.
Se prueba orientación, escala, igual área con distinta resistencia, skin, límites,
representabilidad extrema y conservación con forecast público #59. Con S=1e−5 y
pi−pwf=2e7, t=S*ln(2)/J da N=100 m3 y pbar=2e7 Pa.

## Entrega y límites pendientes

El rectángulo centrado pequeño del dominio declarado queda resuelto sin extrapolar
CA. Fuera de rho∈[1,4] o pozo pequeño se rechaza, no se copia un factor de la fila
más próxima. Otros verticales recuperados/transitorios/asistidos, posición fuera
del centro, anisotropía y pozo finito no quedan acreditados por este PR; por eso
no se afirma cierre de toda la casilla vertical ni equivalencia legacy.

El PR registra SHA exacto, hash del wheel y suite completa separada en fuente y
contra wheel instalado sin dependencias en venv nuevo. Se ejecuta Python -I fuera
del checkout con copias portables de tests/specs; comprueba importación desde
site-packages sin fuente en sys.path. No se verificaron proveedor, otras versiones
Python o sistemas operativos. Sin merge ni reintentos de CI.
