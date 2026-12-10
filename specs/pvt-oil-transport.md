# pvt-oil-transport

## Estado y alcance verificable

Contrato `pvt-oil-transport/v1`: estado de petróleo negro con viscosidad de aceite muerto, viscosidad live y co, acoplado sin cambiar [#68, equilibrio Pb/Rs/Bo](pvt-oil-equilibrium.md). Completa matemáticamente las propiedades básicas en un **estado condicionado** al modelo y, bajo Pb, a Bg suministrado. No se declara cerrada la capacidad empírica general: faltan rangos primarios de calibración de algunas ramas y persisten las limitaciones de base estándar/calibración documentadas en #68.

Base `1803755a7e9ed71a0f9d18398554455c3637fd1b`. Amplía parcialmente esta línea exacta, conservada sin editar:

```text
TODO.md:85: - [ ] Correlaciones PVT de petróleo en los dominios cotejados.
```

Solo módulo, test, ficha y fixture nuevos; no modifica otros PVT, exportaciones, TODO, infraestructura o dependencias. Datos sintéticos propios, sin material histórico incorporado o ejecutado.

## Fuente revisada visualmente

W. D. McCain Jr. (1991), *Reservoir-Fluid Property Correlations—State of the Art*, SPE 18571, [PDF TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf). PDF SHA256: `eef2e2e679e3cf56b9c73d656164d659def29559a282bbae347fe06ecc6582dd`. Se volvieron a inspeccionar las imágenes renderizadas de p.267 (ecuaciones 9–19, coeficientes y rangos) y p.271 (nomenclatura y referencias 6,7,10,11), además de la lectura visual registrada en #68. No se usa OCR como única evidencia ni se añaden PDF/imágenes al repo.

Ecuación 14 atribuida a Ng–Egbogah; 15–17 a Beggs–Robinson; 11 y 18–19 a Vazquez–Beggs; identidad 10 a Martin. La fuente da 5..58 °API y 60..175 °F para 14, y topes de datos de 295 °F/5250 psig para 15–17. Para 11 y 18–19 menciona presiones hasta 9500 psig, **sin rango de temperatura informado**. No se suplanta ese dato ausente por un rango supuestamente publicado.

## Dominio, unidades y condiciones

El fluido y las unidades de entrada son exactamente los de #68: black_oil declarado; T en °F, presión absoluta psia, API de tanque, gravedad de gas aire=1 y Rsb scf/STB que incluye gas de tanque; referencia contractual 14.65 psia y 60 °F. No se hacen conversiones ni se infiere fase. Esta convención estándar y la ausencia de verificación completa de la base original de Standing conservan la salvedad explícita anterior.

La ventana conjunta de este módulo es más estrecha: **100<=T<=175 °F**, **130<=p<=5000 psia** y Pb correlacionado también <=5000 psia. El resto hereda API16.5..<45, gravedad .59...95, Rsb20..1425 y Pb>=130 de #68. T=175 respeta el techo explícito de la ecuación de aceite muerto; el piso T=100 y los topes de presión son políticas operativas conservadoras propias, no rangos de calibración inferidos para todas las correlaciones. 5000 psia está por debajo de los máximos de datos gauge citados; **las fórmulas se evalúan con p absoluto** según nomenclatura, sin insertar psig en ellas.

Bajo Pb se exige Bg al mismo p/T y con la misma base estándar, en **RB/scf**, explícitamente declarado mediante `gas_fvf_unit`. No se confunden ft³/scf con RB/scf; no se deriva Bg de la gravedad de gas separador ni se elige un EOS. Ventana numérica propia `0<Bg<=1 RB/scf`. El llamador debe aportar un valor físicamente apropiado: el núcleo comprueba unidades y consistencia de signo, no su procedencia experimental/EOS.

No se admiten petróleo volátil, gas de otro estrato, correcciones composicionales o extrapolación de la viscosidad de aceite muerto por encima de 175 °F. La viscosidad empírica no tiene una identidad termodinámica equivalente a la de volumen; verificar sus ecuaciones no acredita exactitud de laboratorio.

## Viscosidad dead/live: ecuaciones nombradas

T se usa en **°F** en estas ecuaciones. `log10` es decimal; `ln`/exp son naturales.

Ng–Egbogah, ecuación 14:

```text
L = 1.8653 - 0.025086*API - 0.5644*log10(T)
mu_dead = 10^(10^L) - 1      [cP]
```

Se evalúa la resta con `expm1(ln(10)*10^L)`. Es aceite sin gas disuelto a temperatura de yacimiento y presión de **una atmósfera**, no viscosidad de tanque a 60 °F ni una propiedad del estado vivo a presión actual. Es una referencia hipotética de la correlación, distinta de las condiciones estándar de volumen.

Beggs–Robinson, ecuaciones 15–17, usando Rs actual bajo Pb o Rsb al llegar a Pb:

```text
A = 10.715*(Rs+100)^(-0.515)
B = 5.44*(Rs+150)^(-0.338)
mu_live = A*mu_dead^B
```

No se fuerza una identidad mu_live=mu_dead en Rs=0 que estas expresiones empíricas no garantizan; este contrato no evalúa una muestra live de Rs cero. `mu_bubblepoint` usa exactamente el Rsb suministrado.

Vazquez–Beggs, ecuaciones 18–19, para p>=Pb:

```text
E(p)=2.6*p^1.187*exp(-11.513 - 8.98e-5*p)
mu_live(p)=mu_bubblepoint*(p/Pb)^E(p)
```

Se evalúa mediante `exp(E*log1p((p-Pb)/Pb))`. En Pb el factor vale uno; no se trasladan presiones por tolerancia. La rama superior se usa en la ventana propia documentada; la falta de rango térmico primario sigue abierta, sin ajustar coeficientes para aparentar paridad.

## Co bajo Pb: identidad acoplada, no fórmula independiente incompatible

Se usa Martin, ecuación 10:

```text
co = [Bg*dRs/dp - dBo/dp] / Bo
```

Se conserva exactamente Rs/Bo de Standing de #68. Sus derivadas analíticas se obtienen de las mismas expresiones:

```text
dRs/dp = Rs / [0.83*(p+18.2*1.4)]
r = sqrt(gas_gravity/oil_gravity)
C = Rs*r + 1.25*T
dBo/dRs = 0.000144*C^0.2*r
dBo/dp = (dBo/dRs)*(dRs/dp)
co = (Bg-dBo/dRs)*(dRs/dp)/Bo
```

Esto respeta el término de liberación de gas en el balance. **No** es `-dlog(Bo)/dp` bajo Pb: Bo puede crecer al subir presión, y omitir Bg daría un signo incorrecto para co. No se mezcla una correlación empírica independiente de co bajo Pb con derivadas de otro modelo ni se reclama que todas satisfagan a la vez el balance. Las ecuaciones 12–13 del artículo no se implementan en este estado acoplado.

Si el Bg aportado produce co<=0, se rechaza `NON_POSITIVE_COMPRESSIBILITY`; no se toma valor absoluto ni se ajusta Bg. Se devuelve una propiedad local bajo Pb, sin integrar esa co como si el contenido de gas disuelto fuera constante.

## Co y Bo arriba de Pb: integración explícita

Vazquez–Beggs, ecuación 11, con T en °F y Rs=Rsb constante:

```text
K=(-1433 + 5*Rsb + 17.2*T - 1180*gas_gravity + 12.61*API)/100000
co(p)=K/p
```

Se exige K>0. Una combinación de entradas aceptadas por otras correlaciones que produzca K<=0 queda fuera de esta rama; no se cambia ningún coeficiente para repararla.

La identidad isotérmica de la ecuación 9b, `co=-dlog(Bo)/dp`, se integra a temperatura/composición constantes:

```text
integral_Pb^p co(s) ds = K*log(p/Pb)
Bo(p)=Bob*exp(-K*log(p/Pb))=Bob*(Pb/p)^K
```

Bob procede de #68 en Pb. El módulo nuevo **no** llama a su rama superior con `co(p)` como supuesto coeficiente constante y no altera su API de co constante suministrado. En general `exp(-co(p)*(p-Pb))` es otra función y no es la integral; la aceptación demuestra numéricamente la diferencia.

En Pb, la API usa y etiqueta **el límite derecho undersaturated** para co. El límite por debajo incluye liberación de gas y puede diferir; no se fuerza continuidad de co ni de derivadas entre fases. Los valores de Bo, Rs y mu_live sí se comprueban continuos. Un estado exacto de Pb no requiere Bg; consultar el lado saturado debe hacerse con p<Pb y su Bg.

## API y salida

```python
from petro_methods._kernels.pvt.oil_transport import oil_transport
from petro_methods._kernels.pvt.oil_equilibrium import bubblepoint_pressure

# fluid es el diccionario explícito de #68, dentro de T100..175.
below = oil_transport(fluid, pressure_psia=1000, phase="saturated_oil_with_free_gas",
                      gas_formation_volume_factor_rb_scf=0.002, gas_fvf_unit="RB/scf")
pb = bubblepoint_pressure(fluid)
at = oil_transport(fluid, pressure_psia=pb, phase="bubblepoint")
above = oil_transport(fluid, pressure_psia=4000, phase="undersaturated_oil")
```

Bajo Pb: Bg y unidad obligatorios. En/arriba de Pb: ambos deben omitirse; un dato que no participaría produce `UNUSED_GAS_FVF`. La fase se declara respecto del Pb correlacionado, con comparaciones exactas de binary64 y sin tolerancia. No se infieren fases físicas de una muestra real.

Salida: Pb, p, T, fase; `solution_gor_scf_stb`, `formation_volume_factor_rb_stb`, `dead_oil_viscosity_cp`, `bubblepoint_viscosity_cp`, `live_oil_viscosity_cp`, `compressibility_per_psi`; etiquetas `compressibility_branch`, `formation_volume_factor_model`, `viscosity_model`; Bg suministrado o None; `standard_conditions` y `units` (añade viscosity cP y gas_fvf RB/scf). Diccionarios nuevos; entradas y APIs previas sin mutación. Las etiquetas identifican la identidad de Martin o la correlación local/límite derecho de Vazquez–Beggs, y si Bo es Standing o la integral K/p.

## Validación y errores

Orden: fluido completo con #68; p/Bg y finitud; ventana propia T/p/Bg; Pb y tope propio; fase; Bg obligatorio/unidad o dato no utilizado; mu_dead/mu_bubblepoint; rama de estado; co positivo y salidas positivas finitas. Todo dato suministrado se valida incluso si la rama no lo usaría. Sin salida parcial.

Se reutiliza `OilEquilibriumError(ValueError)` con `code` y `field`. Códigos previos para estructura, fluido, unidades, números, estándar, dominio, fase y salida no finita. Nuevos: `MISSING_GAS_FVF`, `UNUSED_GAS_FVF`, `NON_POSITIVE_COMPRESSIBILITY`. Unidades incompatibles de Bg usan `UNIT_MISMATCH`. No hay extrapolación, valores nulos que oculten un error o reparación de signo.

## Aceptación, cierre condicionado y pendientes

[Fixture](cases/pvt-oil-transport.json): 12 casos sintéticos, referencias Decimal a 100 dígitos para las ecuaciones nombradas y para la integral, sin invocar la implementación como oráculo. Incluye estado saturado, límite inferior de presión, superior integrado y tope 5000, T100/T175, Bg faltante/unidad incorrecta/no utilizado, co negativo, T>175 y K negativo.

Pruebas públicas adicionales: balance de Martin contra derivadas numéricas independientes de #68; derivada numérica de log(Bo) arriba igual a -K/p; aditividad de la integral entre estados; demostración contra la sustitución errónea co(p)*delta_p; continuidad de Bo/Rs/mu por un ULP en Pb; co derecho etiquetado y discontinuidad permitida; mu mínima en Pb en el caso sintético, mu_dead distinta; fase, unidades, rangos, finitud y no mutación. Tolerancia relativa 3e-12 para referencias; 2e-8 para diferencias finitas.

Wheel instalada en venv limpio, importación `Python -I` desde fuera del checkout y suite completa; SHA y hash wheel registrados en PR. El **estado matemático queda cerrado condicionalmente** a los inputs explícitos, K/co positivos y estas ventanas. La casilla general de petróleo **permanece parcial**: el artículo no informa rango térmico de calibración para 11/18–19, no hay datos reales o punto publicado de aceptación, no se resolvió toda la evidencia estándar/original de #68, y Bg bajo Pb es un input, no un EOS integrado. La ventana conservadora no convierte esas lagunas en afirmaciones de validez empírica.
