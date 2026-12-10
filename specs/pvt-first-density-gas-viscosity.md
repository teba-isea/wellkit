# Viscosidad binaria de primera densidad y contraste CO2/N2

## Capacidad y fuente

`petro_methods._kernels.pvt.first_density_gas_viscosity.binary_first_density_viscosity`
evalúa μ=μ0+μ1·ρm con transporte externo explícito, y permite una cadena con
la densidad molar del [estado PR](pvt-gas-composition-state.md). Es un modelo
condicional de baja densidad, con una comparación posterior CO2/N2. No es la
correlación completa de Humberg ni un predictor sin parámetros externos.

Se inspeccionó la fuente primaria [Vogel, Bich y Hellmann (2023), sección 3,
ecuaciones 9–22](https://doi.org/10.1007/s10765-023-03233-y), que expresa
H=H0+ρm H1, Y=x+ρm y1 y μ=YᵀH⁻¹Y. Su expansión da:

```text
z = H0^-1 x
mu0 = x.T z
mu1 = 2*y1.T*z - z.T*H1*z
```

La fuente de coeficientes de contacto y co-volumen es [Humberg (2020), tesis,
§6.1, ecuaciones 6.4–6.23 y tablas 6.1/6.2](https://doi.org/10.13154/294-7710),
que identifica los resultados CO2/N2 con Humberg et al. (2018),
[DOI](https://doi.org/10.1016/j.jct.2018.01.015). La tesis fue leída en texto
y páginas renderizadas. El evaluador conserva solo el término lineal, sin
retener inadvertidamente términos superiores de un cociente de determinantes.

## Entradas y bases

Se requieren dos `DiluteComponent` públicos del
[contrato de densidad cero](pvt-dilute-gas-mixture-viscosity.md), η12 y A*12,
además de:

- `contact_diameters_m=(sigma_chi_1,sigma_chi_2)`, diámetros de contacto efectivos;
- `co_volumes_m3_per_mol=(b11,b22,b12)`, co-volúmenes **térmicos** externos;
- `molar_density_mol_m3`, entre 0 y 300 mol/m3 inclusive;
- temperatura común y etiquetas exactas K, kg/mol, Pa*s, `mole_fraction`,
  `density_unit='mol/m3'`, `diameter_unit='m'`, `co_volume_unit='m3/mol'`,
  `regime='first_density_expansion'`.

Los parámetros de contacto, co-volumen, viscosidades puras y del par deben
corresponder a la misma temperatura y especies. No se confunde el diámetro de
contacto con un diámetro deducido de μ0. Tampoco b térmico con el parámetro b de
PR: **no** se conectan por nombre. No se infiere transporte de k_ij o Z.

La rutina usa las matrices de las ecuaciones citadas: χ1_ij proviene de los dos
diámetros de contacto y sus momentos ponderados; y1 usa los tres co-volúmenes.
El par de diámetros cruzado es su media aritmética. NA es la constante SI exacta;
π se representa como float de biblioteca estándar. La comprobación de μ0 y de
componentes compone la API pública diluida. No se llama a REFPROP, GERG ni red.

Todos los números deben ser int/float incorporados, sin bool, finitos. Diámetros
y co-volúmenes son positivos; pares/listas deben tener las longitudes indicadas.
La validación de fracciones, masas, nombres, viscosidades, unidades y T se hereda
de la API diluida. Los componentes de fracción cero siguen siendo validados.
Los límites puros se evalúan analíticamente aunque la matriz binaria sea singular.
μ1 y la corrección pueden ser negativas, pero μ total debe ser positiva finita.

La salida inmutable `FirstDensityViscosity` registra μ, μ0, μ1 en Pa*s*m3/mol,
corrección en Pa*s, densidad molar, T y todos los parámetros de transporte.
Los productos/cocientes de las matrices usan racionales de las entradas float;
la salida se redondea a float, incluyendo μ0 ya devuelta por su API pública.
Esto evita desbordamiento/cancelación intermedios, sin hacer exactos los datos
físicos o π. Se rechazan valores finales no representables, incluido un μ1 o
corrección no nulos que subdesborden. En ρm=0 la corrección es exactamente cero.

El límite 300 mol/m3 es conservador para este perfil; no acredita cualquier
mezcla que satisfaga ese número. No hay corrección no lineal, fase automática,
gas ácido denso, transporte de CH4/H2S o extensión de los contratos de gas por
nombre. No se modifica ninguna API existente.

## Cadena de estado a presión finita

El llamador evalúa PR con composición, masas, Tc/Pc/w, k_ij, p/T, referencia y
supuestos de gas explícitos. Obtiene `rho_m=1/state.reservoir.molar_volume_m3_mol`
y suministra transporte externo a la **misma T y composición** a este evaluador.
No se pasa kg/m3 como mol/m3, ni se adjunta μ0 como si fuera μ(p).
Un rechazo de PR o del dominio de transporte impide presentar el estado conjunto.
La validez de PR sigue siendo la de su propio contrato, incluida raíz única y
condicionamiento. El supuesto de gas no sustituye un flash.

## Protocolo fijado antes del ensayo posterior

Fuente de verificación: [Khosravi et al. (2022), Fluid Phase Equilibria 560,
113519](https://doi.org/10.1016/j.fluid.2022.113519), tabla 11, muestra CN10.
[Registro público del PDF](https://nva.sikt.no/registration/0198cc76c74e-a70054f0-1ce5-492f-9b5d-1b3360906423).
No se distribuyen filas medidas ni parámetros empíricos por caso en fixtures.

Parámetros y elecciones congelados antes de calcular residuos:

1. μ0 puras, η12 y A*12: siete filas principales, sin comprobación final, de
   [tabla 1](https://link.springer.com/article/10.1007/s10765-023-03233-y/tables/1)
   y [tabla 5](https://link.springer.com/article/10.1007/s10765-023-03233-y/tables/5)
   de Vogel. Para η12 solo la primera columna de composición; nunca Average.
   Interpolación lineal por T entre nodos, sin extrapolar. Son datos procedentes
   de la campaña Humberg anterior, no de Khosravi. La publicación del reanálisis
   es posterior: no se presenta como un modelo íntegramente publicado en 2018.
2. Diámetros de contacto: polinomios b_i,k de tabla 6.2 de Humberg; evaluar en K,
   convertir nm→m y usar media aritmética cruzada. Co-volúmenes: tabla 6.1 y
   ecuación 6.19, convertir cm3/mol→m3/mol y media aritmética cruzada (6.20).
   No se usan ni se corrigen los coeficientes a_i,k de viscosidad pura o L12.
3. Es una **variante condicional**: matrices de primer orden y parámetros externos
   publicados de esas procedencias. No se afirma identidad con toda la
   correlación original de Humberg. No se ajusta ningún parámetro a Khosravi.
4. Composición y masas: CN10 declarada en tabla 4, xCO2=0.89980 y xN2=0.10020,
   dos especies conservadas; masas CO2/N2 de la elección pública ya descrita en la
   [ficha PR](pvt-gas-composition-evidence.md), convertidas a kg/mol.
   **CN10 está fuera del intervalo de mezclas no puras de Humberg (0.25–0.75).**
   No se reivindica solape empírico composicional con ese intervalo. La ley
   analítica binaria condicional incluye extremos puros; CN10 está entre CO2
   puro y la primera mezcla anterior. Se comprueba transferencia a una nueva
   composición, no una fila repetida ni una prolongación de su tabla de μ.
   Los resultados no validan un intervalo continuo de composiciones.
5. PR: constantes de componente de la ficha anterior, k_ij=0 fijo, referencia
   100 kPa/400 K y gas supuesto en ambos estados. No se calibra k_ij a densidad
   o viscosidad de verificación. Comparar por separado densidad PR y columna
   de densidad GERG de Khosravi; esta última es calculada, no medida.
6. Selección independiente del residuo: bloque **Low-pressure viscometer** de
   tabla 11, sin Reproducibility checks, T≥323 K y T≤473.30 K, p≤2 MPa y ambas
   densidades molares ≤300 mol/m3. Mantener rechazos. No tomar el equipo de
   20 MPa como permiso para aplicar la expansión a todo su rango.
7. Criterio de ingeniería fijado: |100(μ/μ_exp−1)|≤1 % en cada punto seleccionado.
   Comparar además |μ−μ_exp| con U(k=2) individual, por separado. No convertir
   U en una tolerancia de ingeniería ni asumir incertidumbre nula del modelo.
   Contrastar μ0 sola, y correcciones que superan U y 2U, sin cambiar el umbral.

Huellas de los PDF científicos consultados: Khosravi
`6495f9b29f89d35c1451281af4dceccf4fde87f1451c72095e6bc061ec91d769`;
tesis Humberg `291675bbdf6b773cb34d3785ce5fa083dbe8c222b5983ffc5104eb2873301193`.
Los selectores y huellas HTML de las tablas Vogel están también en el
[perfil previo](pvt-gas-composition-bounded-profile.md). Son referencias de
capturas externas; una versión distinta exige revisar las unidades y selectores.

Las tablas de verificación se leyeron del PDF y se cotejaron visualmente.
La cuenta de filas del bloque LPV es 23; en orden descendente de página,
los índices seleccionados (desde 1) son **11–14 y 18–23**. Se excluyen ocho por
T y cinco por densidad GERG. No hubo rechazo PR ni exclusión adicional por su
densidad. Las fuentes/filas quedan fuera del checkout y la suite no usa red.

## Resultados agregados y límites de independencia

Los diez puntos retenidos pertenecen a gas/sobrecalentado de la campaña nueva;
sus rangos marginales son T=323.14–473.15 K y p=0.100–0.996 MPa. No se afirma
una garantía en todo el rectángulo definido por esos extremos.

| Cálculo | Desviación mínima/máxima % | Media absoluta % | Fuera de U(k=2) | Dentro de ingeniería 1 % |
| --- | --- | --- | --- | --- |
| Transporte finito con densidad GERG publicada | −0.021603 / +0.052231 | 0.026162 | 0/10 | 10/10 |
| Transporte finito con densidad PR | −0.021002 / +0.052291 | 0.026148 | 0/10 | 10/10 |
| Solo μ0 | −0.569178 / −0.043339 | 0.247852 | 5/10 | 10/10 |

La densidad PR difiere de GERG entre −0.725903 % y +0.114547 %, pero el efecto
máximo de sustituirla en μ es 0.000602 % en estos puntos. No equivale a una
validación independiente de la densidad: GERG es otro modelo y también entra en
la reducción de las mediciones del viscosímetro.

La corrección finita con PR supera U en 6 puntos y 2U en 2. Los pares de mayor/
menor presión a T exactamente común dentro de cada grupo dan diferencias
medidas de 1.154 y 2.006 veces la combinación cuadrática de U. Son indicadores
descriptivos; la combinación presupone independencia y no incorpora correlación
sistemática. La campaña tiene sensibilidad para distinguir μ0 en parte del
subconjunto a escala de U, aunque **ambos** cálculos pasan el umbral de ingeniería.
No se presenta ese umbral del 1 % como evidencia de que la corrección sea necesaria.

Las mediciones son nuevas y no entraron en los ajustes Humberg, pero comparten
laboratorio RUB, instrumentos de cuerpo rotatorio y coautoría (Span). Los dos
equipos del artículo son distintos entre sí, no nuevos respecto de toda la
campaña previa. También comparten método/referencia de calibración. No se
atribuye independencia de errores sistemáticos, ni se propaga incertidumbre de
transporte, composición o densidad PR. Los conteos dentro de U no constituyen
una prueba estadística de validación o aptitud de campo.

## Verificación portable y decisión de alcance

El [fixture sintético](cases/pvt-first-density-gas-viscosity.json) usa dos
componentes hipotéticos, sin parámetros tomados del ensayo. Oráculo Decimal80
por expansión independiente del cociente de determinantes; prueba adicional
por diferencia central de cinco puntos de ese cociente en cero. Se cotejan
μ0/μ1/μ a 0,1,100,300 mol/m3, límite puro, coeficiente negativo, permutación,
escalado, no mutación, unidades, errores y representabilidad. Otra prueba recorre
la cadena pública PR→densidad molar→transporte con parámetros sintéticos.
La tolerancia algebraica 3e−14 no es precisión experimental.

El perfil resuelve la brecha de **evaluación finita condicionada** y su contraste
posterior en CN10 dentro del subdominio declarado. Permite un contrato acotado
con Z/rho/Bg/Cg calculados por PR y μ finita con transporte externo, sin exigir
un certificado de campo. No cierra gas ácido denso ni CH4/H2S, todo p/T/composición,
estabilidad o predicción automática de coeficientes. No se modifica TODO.

Errores: se reutiliza `DiluteViscosityError` de la API diluida y sus códigos;
se añaden `invalid_molar_density`, `density_outside_domain`,
`invalid_contact_diameters`, `invalid_co_volumes`, `nonpositive_viscosity`.
`viscosity_range` rechaza salidas fuera de representación. No se cambian APIs,
dependencias, permisos o CI; no se requiere REFPROP para reproducir las cadenas
con la columna GERG publicada.
