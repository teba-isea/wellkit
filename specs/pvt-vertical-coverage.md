# Cobertura vertical: contratos centrados independientes

## Decisión de alcance

La capacidad «Pronóstico físico para geometría vertical en los casos cotejados»
es **cerrable dentro de dos contratos independientes acotados**:

1. [VerticalPSS](pvt-vertical-pss.md): anillo circular cerrado con pozo vertical
   centrado, radio finito, resistencia derivada de Darcy y promedio de presión.
2. [CenteredRectanglePSS](pvt-vertical-rectangle.md): rectángulo cerrado centrado,
   fuente lineal vertical pequeña, razón de lados entre 1 y 4, resistencia
   contrastada con el problema de Neumann y factores de forma publicados.

Ambos son homogéneos, isótropos, monofásicos, de penetración completa y propiedades
constantes. Cada uno compone el [balance público](pvt-pss-material-balance.md)
con S suministrada y presión de fondo constante. Esta ficha no cambia sus APIs,
implementaciones, dominios o exactitud declarada. No cambia TODO.

El cierre tiene este significado matemático explícito; **no** acredita todas las
ramas de un motor físico, paridad con un producto externo, transitorios de
presión, anisotropía, fallas, PVT variable ni geometría arbitraria. La resistencia
PSS espacial se mantiene como cierre concentrado al variar la tasa; no se afirma
una solución exacta de la PDE transitoria a presión de fondo constante.

## ¿Es necesaria una posición libre del pozo?

En la revisión descriptiva de alcance no se estableció una entrada radial de
posición libre ni un conjunto de casos verticales desplazados que deba quedar
cubierto. Las dimensiones totales X/Y de un rectángulo no especifican una
posición del pozo. Un campo de posición vertical de otra geometría tampoco
establece un contrato de desplazamiento horizontal de un pozo vertical.
La ausencia de esa especificación no demuestra que todo motor externo sea
centrado: simplemente no permite imponer desplazamiento como criterio de cierre
para estos dos contratos independientes.

La fuente pública [Gao et al. (2019), Apéndice A, A9–A12](https://doi.org/10.3390/en12010176)
expone una función de influencia con coordenadas de fuente y observación. Su
texto de A9 declara una ubicación centrada al evaluar el factor de forma.
Disponer de coordenadas en una fórmula general no acredita por sí mismo un
pronóstico desplazado validado. Las ecuaciones completas son legibles; no se
presenta su acceso como un bloqueo técnico ni se necesita extenderlas para
respaldar el contrato centrado existente.

Por tanto no se añade posición libre, ni se ignora una posición proporcionada.
Los constructores actuales no aceptan parámetros `well_x_m`/`well_y_m` y los
rechazan con `TypeError`. Eso es un límite visible de API, no una aproximación
silenciosa al centro. Una ampliación futura sería un contrato separado con
coordenadas, distancia a paredes y radio de corte definidos, convención de
presión media y regularización, y oráculo desplazado publicado o de PDE con
convergencia comprobada. Esa ampliación queda **excluida**, no supuestamente
validada por los casos centrados ni por el nombre de una función de influencia.

## Diferencias físicas que se conservan

| Contrato | Área/promedio espacial | Radio y resistencia | Exclusiones específicas |
| --- | --- | --- | --- |
| Circular | Área de roca del anillo π(re²−rw²) para el promedio de presión | Cavidad finita en el perfil PSS radial; corrección finita explícita | Pozo excéntrico, borde rectangular, transitorio |
| Rectangular | Área completa X·Y; fuente de área cero | Radio como corte logarítmico; rw/min(X,Y)≤1e−3 | Cavidad finita exacta, desplazamiento, razón de lados>4 |

En el circular, la resistencia no se sustituye por ln(re/rw)−3/4 sin su límite de
radio pequeño. En el rectangular, el radio equivalente sqrt(A/π) es un descriptor
de área; no convierte el borde en círculo. Igual área no significa igual
resistencia, J o constante de tiempo. Tampoco basta para deducir S: el llamador
la suministra según su almacenamiento físico.

Las unidades de ambos constructores son m2, m y Pa*s, con etiquetas exactas;
las de forecast son Pa absolutos, m3 de referencia en yacimiento y segundos
transcurridos. No hay factor B ni volumen de superficie implícito. Skin es un
salto efectivo declarado y la resistencia total debe ser positiva. Se mantienen
los límites de representabilidad de los contratos originales.

## Evidencia portable cruzada

[cases/pvt-vertical-coverage.json](cases/pvt-vertical-coverage.json) contiene solo
geometrías y resultados **sintéticos**: k=1e−12 m2, h=10 m, μ=0.001 Pa*s,
rw=0.1 m y skin=1. Se eligen tres áreas iguales de 1e6 m2:

- anillo circular con re=sqrt(1e6/π+rw²), de modo que su área de roca sea 1e6;
- cuadrado 1000×1000 m;
- rectángulo 500×2000 m.

La referencia circular se calculó con Decimal80 a partir de la expresión de
promedio finito derivada del balance radial. Las referencias rectangulares usan
las partes regulares independientes del oráculo de Neumann ya documentado en
la ficha rectangular: −1.3105329259115095 para el cuadrado y
0.25651803600817313 para razón 4, normalizando por el lado corto. No se genera
ninguna referencia llamando a las implementaciones.

Se computaron J y estados analíticos con Decimal80 en t=0,1000,2000 s. La prueba
cruzada llama a los **dos puntos de entrada públicos** y compara resistencias,
J y estados contra esas constantes. Para los tres casos se declara el mismo
S=1e−5 m3/Pa, pi=3e7 Pa, pwf=1e7 Pa; no se infiere S de áreas iguales.
Cada J produce un tiempo de caída distinto, mientras que en su propio tiempo
S·ln(2)/J cada modelo tiene pmedia=2e7 Pa y N=100 m3. La capacidad asintótica
común es SH=200 m3 por elección de S/H, no por una equivalencia geométrica.
Se comprueba N=S(pi−pmedia), preservación de entradas y diferencia de J a igual
área. Intercambiar ejes conserva el rectángulo; razón>4 y radio no pequeño se
rechazan. Los intentos de suministrar una posición no admitida fallan.

Estos dos tests nuevos complementan las verificaciones espaciales independientes
de las fichas originales; no sustituyen el oráculo de Neumann por un balance de
tanque ni convierten el ensayo de dos geometrías en prueba de todas las posiciones.
La suite instalada y el PR registran SHA, digest de wheel y omisiones verificadas.
No se incluyen mediciones, material privado, referencias privadas o código de
otros motores. No se modifican los modelos ni se añaden dependencias.
