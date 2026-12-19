# Respuesta radial: cobertura independiente de acumulado Wd y presión pD

## Contrato funcional acotado

La biblioteca calcula **Wd acumulado ante presión interior fija** en dos
contratos explícitos: exterior infinito y anillo exterior sellado. Sus respuestas
complementarias a **caudal interior fijo** son presión pD, no Wd ni volumen.
Este alcance funcional independiente queda implementado y comprobado dentro de
los dominios de las fichas siguientes. No constituye un catálogo general de
casos ni paridad con cifras impresas.

| Entrega y ficha | Condición interior | Exterior | Salida | Dominio público actual |
| --- | --- | --- | --- | --- |
| [#99: presión impuesta](wd-infinite-pressure.md) | caída unitaria fija | infinito, perturbación nula lejos | `WdResponse.wd`, acumulado Wd | t_D=0 o [1e-8,1e6]; controles de malla explícitos |
| [#106: caudal impuesto](pvt-aquifer-rate-pressure.md) | extracción total unitaria fija | infinito | float pD en radio interior | t_D=0 o [1e-4,1e3] |
| [#109: revisión cruzada](pvt-aquifer-infinite-crosscheck.md) | contrasta los dos escalones anteriores sin combinarlos en un mismo problema | infinito | evidencia de consistencia por convolución, no una API nueva | tiempos de revisión .37/3.7/37; conserva los dominios de #99/#106 |
| [#110: presión impuesta](pvt-aquifer-finite-sealed.md) | caída unitaria fija, `pressure_step` | sellado, R finito | `cumulative_influx_D`, acumulado Wd | 1.5<=R<=3; t_D=0 o [.001,100] |
| [#110: caudal impuesto](pvt-aquifer-finite-sealed.md) | extracción total unitaria fija, `constant_rate` | sellado | `pressure_drop_D`, presión pD en radio interior | el mismo dominio finito |

Las ventanas son contratos numéricos verificados, no rangos empíricos de un
fluido ni garantías de convergencia con cualquier presupuesto. Las fichas
mantienen sus rechazos y diagnósticos. No se modifica ningún núcleo o validación
en esta revisión; en particular, R=5 y t_D=300 siguen fuera de la API de #110.

## Normalización, frontera y conservación

Fuente científica: A.F. van Everdingen y W. Hurst (1949), *The Application of
the Laplace Transformation to Flow Problems in Reservoirs*,
[DOI 10.2118/949305-G](https://doi.org/10.2118/949305-G),
[publicación primaria legible](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_19C/P620_19C_Reading_Portfolio_%28Refs%29/12_SPE_949305-G_%28van_Everdingen_Hurst%29.pdf),
secciones II/IV/VI/VII. La sección VII impone flujo exterior nulo; su solución
se escribe para un R>1 general. Ese dominio matemático no amplía automáticamente
el dominio numérico de una implementación.

Radio interior a, r=radio/a, R=radio_exterior/a y
`t_D=k*T/(phi*mu*c_t*a²)`, con unidades coherentes y propiedades constantes.
Se resuelve difusión radial lineal `(r*u_r)_r/r=u_t`. No aparece un factor 4
adicional en el tiempo ni se infieren propiedades físicas desde los resultados.

| Modo | Normalización de la caída u | Resultado físico a condiciones de yacimiento |
| --- | --- | --- |
| Presión interior fija | u=(p_initial-p)/Delta_p; u(1,t)=1 | W=2*pi*phi*c_t*h*a²*Delta_p*Wd |
| Caudal interior fijo | u=2*pi*k*h*(p_initial-p)/(q*mu); u_r(1,t)=-1 | caída en el borde=q*mu*pD/(2*pi*k*h) |

q es total positivo hacia el pozo. La circunferencia ya está incluida en 2*pi;
no se vuelve a multiplicar por caras. No se convierte a volumen de superficie.
La presión media adimensional del anillo se interpreta en la escala de su modo:
Wd/C en presión impuesta y t_D/C en caudal impuesto, C=(R²-1)/2.

En el anillo sellado, `Wd=integral_1^R r*u dr`, 0<=Wd<=C y Wd→C; el caudal
impuesto conserva `integral_1^R r*u dr=t_D` y su presión tardía tiene pendiente
1/C. En exterior infinito no existe esa capacidad finita: no se aplica C con
un radio de truncación computacional. Tampoco se aplica el crecimiento lineal
tardío del anillo al problema infinito.

La relación exacta de #109 es una convolución de las respuestas infinitas, no
Wd(t)=pD(t), Wd(t)=1/pD(t) ni una igualdad puntual de productos. Su revisión
numérica registra diagnósticos de ambos kernels; no es un encerramiento riguroso
del error de los solvers y no verifica por sí sola otro borde exterior.

## Evidencia portable existente

| Comprobación | Prueba de la biblioteca |
| --- | --- |
| Wd infinito, integral inicial, oráculos espectral/Laplace y rechazos | [Pruebas #99](../tests/test_pvt_wd_infinite_pressure.py): `test_synthetic_spectral_oracles_including_initial_window`, `test_laplace_independent_crosscheck`, `test_initial_singular_rate_is_integrated_not_sampled_or_discarded` |
| pD infinito, oráculos y PDE independiente | [Pruebas #106](../tests/test_pvt_aquifer_rate_pressure.py): `test_public_response_against_independent_laplace_oracles`, `test_finite_volume_balance_converges_toward_public_response` |
| Convolución, normalizaciones y dominios distintos | [Pruebas #109](../tests/test_pvt_aquifer_infinite_crosscheck.py): `test_vi31_monotone_stieltjes_enclosures_and_physical_balance`, `test_distinct_normalizations_and_early_limits`, `test_separate_domain_endpoints_and_rejections` |
| Anillo: oráculos, capacidad, pendiente/intercepto, conservación y falta de convergencia | [Pruebas #110](../tests/test_pvt_aquifer_finite_sealed.py): `test_independent_laplace_references_through_public_batch_api`, `test_capacity_late_slope_and_independently_integrated_intercept`, `test_direct_time_domain_mass_conservation`, `test_mesh_refinement_tolerance_and_budget_rejection` |

Todos los fixtures de esas pruebas son sintéticos. Las discrepancias tabulares
que declaran las fichas #99/#110 permanecen abiertas; no se repite el cotejo ni
se utiliza para mover escalas, coeficientes o tolerancias. Esta revisión no
incorpora filas impresas o medidas y no declara resuelta su causa.

## Investigación acotada R=5: evidencia y límite del presupuesto

Se investigó R=5 sin cambiar el árbol de código: copia temporal en memoria de
#110 con únicamente las guardas de R y tiempo ampliadas para el experimento.
Se conservaron el algoritmo, normalización, atol=3e-5, rtol=1e-5,
max_cells=1024 y max_modes=128. Los resultados de este apartado **no son
respuestas admitidas por la API**: el paquete continúa rechazando R=5 con
`radius_window` y R<=3,t_D=300 con `time_window`.

Oráculo sintético independiente: las transformadas de la PDE con exterior
sellado, usando I/K de Bessel y z=sqrt(s):

```
N=K1(R*z)*I0(z)+I1(R*z)*K0(z)
D=I1(R*z)*K1(z)-K1(R*z)*I1(z)
Laplace[pD]=N/(s*z*D)
Laplace[Wd]=D/(s*z*N)
```

Se invirtieron en t_D=.001/.01/.1/1/10/100/300, para los dos modos, con
aritmética de referencia externa: 50 dígitos solicitados, Talbot de grados
24 y 36. No se importó el solver para generar esos 14 valores. El cambio
máximo entre grados fue <3.1e-15; eso es concordancia observada de inversión,
no exactitud física ni prueba de error certificado. Las herramientas de
referencia ya disponibles no se añaden como dependencias de paquete o tests.

| Consulta experimental con el presupuesto por defecto | Resultado |
| --- | --- |
| Lote .001/.1/1/10/100/300, ambos modos | `spectral_not_converged`; no se entrega aproximación parcial |
| Lote .01/.1/1/10/100/300, presión fija | `mesh_not_converged` |
| Lote .01/.1/1/10/100/300, caudal fijo | converge, 1024 celdas y 46 modos; no basta para acreditar ambos modos a ese mínimo |
| Lote .1/1/10/100/300, presión fija | converge, 1024 celdas/16 modos; cambio de malla 1.01290e-5 y cola discreta 6.18927e-7 |
| Lote .1/1/10/100/300, caudal fijo | converge, 512 celdas/14 modos; cambio de malla 2.39070e-5 y cola discreta 9.07086e-7 |

Contra el oráculo independiente, el máximo error absoluto de los dos últimos
lotes fue 3.37595e-6 (Wd) y 7.97165e-6 (pD); máximos relativos 8.34931e-6 y
2.53685e-5, respectivamente. Estos cinco puntos no acreditan un intervalo
continuo nuevo ni convierten un lote fallido más temprano en convergente.
No se adopta una corrección asintótica, extrapolación de malla o aumento de
presupuesto para presentar una ampliación de API en esta revisión.

### Controles temprano, tardío y de conservación en R=5

El oráculo temprano en .001 difiere del término principal 2*sqrt(t_D/pi) en
1.39309% (Wd) y 1.37676% (pD). El límite temprano es compatible con los dos
problemas, pero no sustituye el solver cuando este agota su presupuesto.

La capacidad derivada es C=12 y la pendiente tardía de pD es 1/12. El intercepto
es el de la solución sellada, derivado de media espacial nula:

```
A=R²-1
I(R)=R^4*log(R)/A²-(3*R²-1)/(4*A)
I(5)=0.975518568179362...
pD(t_D) ~ t_D/12+I(5)
```

En el oráculo t_D=300, la distancia de Wd a 12 es aproximadamente 4.58e-10;
el incremento de pD entre 100 y 300 tiene pendiente 1/12 a la precisión de la
inversión. Son controles de los modelos matemáticos, no filas de una tabla.

Otra integración temporal independiente usó volúmenes finitos y BDF con
jacobiano disperso, rtol=1e-9 y atol=1e-11. Se integró también el flujo interior
para presión impuesta; se comparó con el inventario sum(m_i*u_i). En caudal
impuesto se contrastó ese inventario con t_D. Para 200/400/800 celdas y los
siete tiempos anteriores:

| Modo | Error máximo frente a Laplace, mallas 200/400/800 | Máximo residual absoluto de conservación |
| --- | --- | --- |
| Presión fija, acumulado Wd | 9.31114e-4 / 2.25158e-4 / 5.58811e-5 | <5.5e-10 |
| Caudal fijo, presión pD | 8.55915e-4 / 2.11642e-4 / 5.27761e-5 | <1.2e-8 |

La conservación del segundo modo se mide en inventario, no en pD. Los errores
de respuesta se reducen aproximadamente por cuatro con cada refinamiento;
la malla de 800 celdas no se presenta como oráculo de muchos dígitos. No se
ajusta una tasa, factor geométrico o condición de borde para obtener esa reducción.

## Cierre y brecha real

La capacidad funcional independiente de **Wd acumulado** está cubierta en los
dos dominios públicos declarados, con complementos de presión pD correctamente
separados. El cierre se limita a escalones unitarios, propiedades constantes y
las fronteras indicadas. No requiere reproducir tablas para utilizar las APIs.

R=5 hasta 300 no queda incorporado: hay oráculos reproducibles y casos tardíos
convergentes, pero el presupuesto actual falla en los intervalos tempranos
indicados y el dominio público no los admite. Esa es una brecha numérica y de
aceptación concreta para una ampliación futura; no se oculta llamando Wd a pD.
Tampoco se acreditan historias variables, otras fronteras, un catálogo general
de casos, no linealidad o campo.

Verificar la wheel instalada --no-deps en un venv limpio, con Python -I desde
fuera del checkout, permite reproducir las pruebas y los rechazos del contrato
actual. El PR registra SHA, digest y resultados. Esta ficha no cambia módulos,
fixtures, pruebas, TODO, índice o dependencias, y no amplía las garantías de
convergencia de las APIs enlazadas.
