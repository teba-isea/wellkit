# Perfil acotado de propiedades de gas por composición

## Salidas y contratos disponibles

La revisión descriptiva de cobertura pide distinguir composición/preparación,
Z, factor volumétrico, compresibilidad y viscosidad. Densidad se deriva de masa
molar y volumen. Que otro motor enumere esas salidas no fija sus bases ni una
correlación independiente única. Este perfil no reproduce selectores, formatos
o conversiones de un archivo externo y no incorpora referencias privadas.

| Bloque disponible | Entradas físicas explícitas | Salidas | Base y alcance |
| --- | --- | --- | --- |
| [Estado PR](pvt-gas-composition-state.md) | Composición, Tc/Pc/w por componente, masas, todos los k_ij, p/T y referencia p/T, supuestos de gas en ambos estados | Z, rho, Bg, dZ/dp, Cg | Dos estados homogéneos supuestos, raíz única bien condicionada y sobre numérico PR; sin flash |
| [Transporte binario](pvt-dilute-gas-mixture-viscosity.md) | Dos fracciones molares, masas, viscosidades puras, η12 y A*12 a una T común | Viscosidad dinámica μ0 | Límite de densidad cero, sin p ni corrección de densidad |

No se añade un contenedor de «estado completo». La composición y la temperatura
pueden coincidir en ambas llamadas, pero eso no iguala el régimen. El estado PR
actual exige presión positiva y sus límites en A/B; no acepta p=0. El transporte
es μ0, no μ(p) a esa presión. Por tanto **no hay intersección de estado de presión
finita acreditada para todas las salidas simultáneas**. Una evaluación PR de baja
presión tampoco acredita por sí sola que μ0 sea una buena aproximación allí.

El perfil documenta capacidades condicionales existentes, no un certificado de
campo ni un catálogo automático. La viscosidad no se adjunta a estados densos.
No se interpreta k_ij como η12/A*12 ni se deducen estos de Z o de pseudocríticas.
El usuario aporta fuentes para cada magnitud; una etiqueta conserva procedencia
pero no autentica validez física. No se mezclan las masas g/mol de PR con kg/mol
de transporte sin conversión explícita por 1000.

## Evidencia termodinámica y su límite

La [ficha de evidencia PR](pvt-gas-composition-evidence.md) documenta ocho
comparaciones de densidad de CH4/N2, CH4/CO2 y CH4/H2S, con constantes explícitas
y k_ij=0 elegido antes de evaluar. No son una calibración universal ni autorizan
extrapolación a todas las mezclas. Se conservan sus desviaciones agregadas y
limitaciones; este PR no repite ni mejora artificialmente esas mediciones.

Los oráculos Decimal del [estado PR](pvt-gas-composition-state.md) verifican la
implementación de Z/rho/Bg/Cg. Una densidad medida y el Z deducido de ella con la
misma masa no son dos verificaciones experimentales independientes. Bg y Cg
continúan siendo propiedades calculadas de esa EOS y referencia explícitas,
no propiedades experimentalmente verificadas por aquellos ocho puntos.

## Comparación retenida de transporte CO2/N2

Se consultó la fuente primaria abierta [Vogel, Bich y Hellmann (2023),
International Journal of Thermophysics 44:129](https://doi.org/10.1007/s10765-023-03233-y),
sección 3 y tablas 1/5, en HTML del editor y PDF. La tabla 1 contiene viscosidades
puras y de mezcla extrapoladas al límite de densidad cero; la tabla 5 contiene
A*12 de un potencial no esférico y η12 deducida por composición. No son mediciones
directas a densidad cero. Los valores de η12 de una composición y el promedio
no son datos independientes de esa misma viscosidad de mezcla.

Se eligió **antes de evaluar** usar solo la columna η12 de la primera composición
para predecir las otras dos a la misma temperatura. Se excluye el promedio de
η12: incluye información de las composiciones retenidas. No se ajusta ningún
parámetro en el paquete ni se cambia por el resultado de la verificación.
Es transferencia retenida entre composiciones, no una campaña instrumental
independiente ni una prueba estadística de generalización.

Procedimiento reproducible, con archivos que el lector obtiene fuera del repo:

1. Obtener del editor [tabla 1](https://link.springer.com/article/10.1007/s10765-023-03233-y/tables/1)
   y [tabla 5](https://link.springer.com/article/10.1007/s10765-023-03233-y/tables/5).
   Comprobar título, numeración, encabezados/unidades y notas. Guardar ambas
   capturas fuera del checkout; no convertirlas en fixture ni descargar en tests.
2. Elegir todas las siete filas principales de temperatura comunes. Omitir
   únicamente la fila final marcada como medición de comprobación en la nota,
   decisión anterior a evaluar. Emparejar por la cadena decimal de T, no por
   orden de objetos HTML. La tabla 1 tiene dos paneles para esas mismas T.
3. Para cada T, tomar viscosidades puras de tabla 1 y η12 **de la primera columna
   de composición** de tabla 5, con A*12 de esa fila. No usar la columna Average,
   parámetros derivados de las otras composiciones ni inferir η12 del objetivo.
4. Retener las otras dos composiciones de tabla 1 como objetivos. Convertir
   sus fracciones con Decimal y complementar con `1-x`, sin normalización.
   Convertir viscosidades μPa*s→Pa*s por 1e−6. Fijar masas molares CO2=44.0098
   y N2=28.01348 g/mol, coherentes con la elección pública ya documentada en la
   ficha PR; no se cambian para reducir residuos. La API de transporte recibe
   kg/mol y temperatura K de la fila, `regime='zero_density_limit'`.
5. Llamar a `binary_dilute_viscosity`, conservar todo rechazo y calcular
   `100*(μ_calculada/μ_retenida-1)`. Reportar únicamente agregados; no guardar
   composiciones/T/viscosidades medidas en los fixtures o suite distribuidos.

Capturas HTML consultadas (SHA256 de bytes completos; la presentación web puede
cambiar y exigir revisión semántica antes de repetir): tabla 1
`1f2f4b4e4c369f983c9ba2c6ee7908fc4742cf7cc0b6a7593d67fa3b53573392`;
tabla 5 `6b83931aa48ec81746dec683ca71e2526bd71281d722cd689efae6ae82eaf0ec`.

Resultado de las **14 comparaciones retenidas**, sin rechazos: desviación mínima
−0.06096250 %, máxima +0.11362429 %, media absoluta 0.05045352 %. Estos agregados
incluyen redondeo de parámetros/tablas y dependencia del modelo de primer orden.
No se propagaron incertidumbres ni correlaciones de la campaña; no se afirma
acuerdo dentro de incertidumbre experimental o una cota uniforme. La exactitud
algebraica sintética de 2e−15 del evaluador no es la precisión física aquí.

El parámetro de par publicado depende de la primera composición experimental.
Las dos retenidas no se usan para seleccionarlo, pero comparten preparación,
propiedades puras, instrumento y extrapolación. Esta limitación impide presentar
las 14 comparaciones como experimentos plenamente independientes. No validan
μ a presión positiva, H2S, mezclas ternarias o un sistema multicomponente ácido.

## Prueba portable de la separación de contratos

[cases/pvt-gas-composition-bounded-profile.json](cases/pvt-gas-composition-bounded-profile.json)
es exclusivamente sintético: CO2/N2 son identidades de clase con Tc/Pc/w/masas
redondeados para comprobar API, no una caracterización real ni copias de las
tablas anteriores. k_ij=0.02 está declarado como sintético. Estado 5000 kPa/400 K,
referencia de cálculo 100 kPa/400 K y supuestos de gas explícitos.

El oráculo PR usa bisección Decimal90 de la EOS dimensional p(v) y derivada
respecto de v, sin la cúbica/derivada de producción. Se cotejan Z, volumen,
densidad, Bg y Cg. Un segundo oráculo racional resuelve el sistema lineal de
transporte de dos componentes con viscosidades/interacción hipotéticas,
independiente de la fórmula del determinante de producción. Está etiquetado
como densidad cero, aunque comparta composición/T con el ejemplo PR.

La prueba llama a ambas APIs públicas; verifica conversión g/kg y conservación
de composición, salida μ0 sin presión y estado PR sin μ, inmutabilidad,
rechazo de inyección de μ al estado, presión a transporte, régimen denso,
presión cero en PR y omisión de k_ij. No implementa un objeto con propiedades
físicas incompatibles ni ejecuta red o datos medidos durante las pruebas.

## Decisión de cobertura

Quedan documentados y comprobados **dos bloques separados**: propiedades de
estado PR con parámetros/referencia explícitos, y transporte binario diluido con
par externo, incluyendo una comparación retenida pública CO2/N2. Se puede usar
este perfil como contrato independiente acotado de propiedades calculadas.

La casilla general de gas por composición/impurezas permanece parcial si exige
Z/rho/Bg/Cg y μ en **el mismo estado**: falta una ley de viscosidad con corrección
de densidad, entradas de par fundamentadas y evidencia en dominio común. No
se finge ese solape ni se toma una tolerancia de regresión como validación física.
También siguen fuera estabilidad/flash, rangos empíricos amplios y selectores
externos. Ninguna exclusión implica que el evaluador algebraico de cada bloque
esté incompleto dentro de su contrato. No se modifican TODO, índice, módulos,
dependencias o CI.
