# PSS monofásico conservativo con almacenamiento y productividad tabulados

## Alcance y PSS_MB

Base `e90e81b5dd68dc3cc2e3c72ab5290b9d7c0f666d`. Amplía la casilla L94 de TODO.md,
`Balance de materiales en régimen pseudoestacionario (PSS_MB).`, con un modelo
independiente de conservación y evolución temporal coherentes en el dominio
probado: **tanque cerrado monofásico, presión de fondo constante, S(p)>0 y J(p)>0
continuos lineales por tramos, presión y tiempo acotados como se declara abajo**.
Este contrato end-to-end queda cubierto. No se reclama un balance general de
fluidos/PVT, correlaciones, fases o restricciones legacy.

Solo añade pvt/pss_variable.py, esta ficha, su test y fixture. No modifica otros
módulos, TODO, infraestructura o dependencias. Reutiliza la API pública ya
fusionada y probada de #59 exclusivamente cuando todas las S y J tabuladas son
constantes; no cambia esa API. El caso constante también se coteja contra #65.
No usa datos/código de proveedor ni depende de un PR pendiente.

## Base volumétrica, referencia e inventario

La unidad única es **Pa absolutos, m3 de yacimiento y s**. `volume_basis="reservoir"`
es una afirmación obligatoria del cliente: S y J están expresados en la **misma
base volumétrica efectiva de yacimiento**, fija para esta contabilidad. No son
unos valores en volumen de tanque y otros de superficie. No acepta stock-tank,
stb, psi, otra unidad temporal o conversión implícita.

El inventario de contabilidad se define por una presión de referencia suministrada:

`I(p) = integral desde p_ref hasta p de S(u) du`, con `I(p_ref)=0`.

Es volumen-equivalente almacenado en esa base efectiva, **no** volumen geométrico
restante, masa absoluta de fluido o resultado de una EOS. Puede ser negativo si
p<p_ref: su cero es un gauge contable, no ausencia de fluido. El producido neto
respecto al estado inicial es

`N(p)=integral desde p hasta p_initial de S(u)du = I(p_initial)-I(p)`.

Por tanto `I(p)+N(p)=I(p_initial)` y `dN/dt=q` en el modelo. El cliente proporciona
S=dI/dp y J ya consistentes con la misma base de q. Cualquier corrección de
volumen/densidad requerida por su interpretación física debe estar incorporada
en **ambos coeficientes efectivos** antes de llamar; no se infiere una correlación
PVT o factor volumétrico. La presión de referencia de I solo fija su cero y no
convierte condiciones de superficie a yacimiento.

## API y tablas explícitas

```python
from petro_methods._kernels.pvt.pss_variable import ConstitutivePoint, variable_pss
r = variable_pss([0,1,2], table=[ConstitutivePoint(0,1,0.5),
    ConstitutivePoint(2,3,1.5), ConstitutivePoint(4,5,2.5)],
    initial_pressure_pa=4, bottomhole_pressure_pa=0,
    inventory_reference_pressure_pa=0, volume_basis="reservoir",
    pressure_unit="Pa", volume_unit="m3", time_unit="s",
    time_atol_s=1e-10, time_rtol=1e-11, pressure_atol_pa=1e-8,
    pressure_rtol=1e-11, max_evaluations=30000, max_depth=20, max_iter=100)
assert r.converged and r.states is not None
```

`ConstitutivePoint(pressure_pa, storage_m3_per_pa, productivity_m3_per_pa_s)` exige
p≥0, S>0 y J>0. La tabla debe tener al menos dos nodos en presión estrictamente
creciente; rechaza duplicados, incluso con S/J diferentes, e inversiones. Interpola
S y J **linealmente** entre cada par. Positividad nodal garantiza positividad de
ambas leyes en cada segmento. No suaviza, deduplica, rellena o extrapola. S y J
pueden aumentar o disminuir con p; no se exige una tendencia constitutiva no dada.

Todas las entradas numéricas son int/float Python exactos, sin bool/subtipos,
finitos y representables en float; se normalizan a binary64 como la API constante
#59. No acepta None, NaN, infinito, cadenas o enteros fuera de rango. No promete
conservar diferencias enteras que se pierdan al normalizar a float. Cero de
presión absoluta/tiempo es válido; S o J cero se rechazan. No hay valores faltantes.

Presión inicial y referencia deben estar dentro de la tabla. `bottomhole_pressure_pa`
es constante, no negativa y ≤p_initial; puede quedar bajo el mínimo de tabla,
pero el estado jamás se propaga por debajo de ese mínimo. No admite inyección,
cronogramas de pwf variable, cambios de fase, compresibilidad/PVT inferidos o
coeficientes dependientes explícitamente del tiempo. Esos problemas quedan fuera,
no se sustituyen por constantes ni por los cronogramas de otro módulo.

`times_s` contiene tiempos transcurridos no negativos desde la presión inicial;
se conserva orden y repeticiones. Cada consulta depende del mismo estado inicial,
no de la consulta anterior. La tabla/iterables no se mutan. Queries repetidas se
resuelven una vez. Lista vacía valida el contrato y devuelve states=().

## Evolución temporal y régimen monótono

El modelo es

`dp/dt = -J(p)*(p-pwf)/S(p)`, `q=J(p)*(p-pwf)`.

Para p_initial>pwf y coeficientes positivos, p disminuye, N aumenta y q≥0 mientras
el estado permanece en la tabla. La tasa **no** tiene por qué ser monótona para
una J(p) arbitraria; no se impone esa condición. Si p_initial=pwf, presión e
inventario permanecen constantes y q=N=0 para todo tiempo solicitado.

La presión media es lumped de tanque homogéneo. No se resuelve difusión espacial,
geometría general, influjo de acuífero, almacenamiento de pozo, multifase o mezcla
de fluidos. J es productividad/movilidad efectiva proporcionada, sin inferirla de
skin, k, viscosidad o una geometría. La tabla define el modelo; su validez física
para un fluido/reservorio la resuelve el cliente, sin claim de EOS universal.

Para evitar la singularidad directa del tiempo en p=pwf, usa
`y=ln((p_initial-pwf)/(p-pwf))`, `p(y)=pwf+(p_initial-pwf)exp(-y)`. Entonces

`t(y)=integral desde 0 hasta y de S(p(v))/J(p(v)) dv`.

Este integrando es positivo y finito en la tabla. Se integra en y mediante Simpson
adaptativo con Decimal de 80 dígitos, dividiendo además exactamente en los cruces
con nodos constitutivos. La cuadratura solo determina tiempo; **N e I se integran
analíticamente** por trapecios de la ley lineal S(p), sin integrar tasas muestreadas
ni multiplicar S actual por una caída de presión finita.

La razón de dos leyes afines positivas tiene derivada de signo fijo dentro de
cada tramo; su mínimo global está en un nodo. Por ello min_nodos(S/J)>0 da una
cota inferior de dt/dy para encerrar la raíz temporal. Se inicia el intervalo en
0≤y≤min(60, t/min(S/J), y_tabla), con y_tabla=ln((p_initial-pwf)/(p_min-pwf)) si
p_min>pwf. Para p_min≤pwf no hay salida por el mínimo de tabla antes de alcanzar
el límite numérico y=60. Nunca se extiende una ley para construir un bracket.

La inversión usa bisección y la cota positiva de dt/dy para reducir el intervalo
conservando el signo temporal cuando el error estimado permite distinguirlo.
Si la incertidumbre de cuadratura impide reducir el bracket, aprieta su tolerancia
por cuatro. La corrección Simpson `abs((S_izq+S_der-S_total)/15)` es una estimación
numérica del error, **no un certificado matemático universal**; se contrasta con
oráculos independientes. No es ajuste de parámetros ni confianza estadística.

## Tolerancias, convergencia y presupuesto

`time_atol_s` y `pressure_atol_pa` deben ser positivos; `time_rtol` y `pressure_rtol`
no negativos, todos finitos y explícitos. Para t>0 en la ruta variable:

- T_tol=time_atol_s+time_rtol*|t|.
- P_tol=pressure_atol_pa+pressure_rtol*|p_initial| (referencia fija declarada).
- Converge solo si `abs(t_calculado-t)+error_estimado <= T_tol` y el intervalo
  restante de presión tiene ancho ≤P_tol.
- La cuadratura inicial recibe T_tol/8 repartida proporcionalmente en sus tramos;
  su tolerancia puede apretarse si el bracket queda ambiguo.

No se promete precisión más allá del contexto: si T_tol<t*1e−30 o
P_tol<|p_initial|*1e−30, devuelve `unattainable_tolerance`. Si la representación
Decimal pierde una caída positiva o el estado alcanza pwf por redondeo a tiempo
finito, devuelve `precision_limit` en vez de inventar presión/tasa estacionaria.
El límite fijo y≤60 es un dominio numérico conservador explícito, no un corte
físico o una saturación de tabla.

`max_evaluations` limita evaluaciones nuevas del integrando S/J para toda la
llamada; hay caché compartida entre cuadraturas/queries. `max_depth` es profundidad
máxima de subdivisión por tramo, entero entre 1 y 40. `max_iter` limita inversiones
temporales por query único, entero positivo. No hay reintentos implícitos fuera de
esos presupuestos ni sustitución por una fórmula de coeficiente congelado.

Devuelve `VariablePSSResult(status, states, method, evaluations, iterations,
inventory_reference_pressure_pa)`. Con `status="converged"`, states es tupla de
VariablePSSState y converged=True. Ante cualquiera de los siguientes estados,
**states=None y converged=False para la llamada completa**, aunque queries previas
hayan convergido:

- evaluation_limit, quadrature_limit, root_limit: presupuesto correspondiente.
- outside_table: el tiempo solicitado requiere salir del mínimo de presión.
- time_domain_limit: requiere y>60.
- domain_boundary_ambiguous: el error temporal estimado no permite decidir un
  query en el borde; no se acepta por clipping/tolerancia hacia fuera.
- precision_limit, unattainable_tolerance: precisión insuficiente como se define arriba.

Estos fallos son diagnósticos, no estados físicos parciales. Las entradas inválidas
producen ValueError. Un estado convergido contiene time_s, pressure_pa,
rate_m3_per_s, cumulative_m3, inventory_m3 y estimated_time_error_s como floats.
El último es la discrepancia temporal más error de cuadratura estimado, no un IC.
La contabilidad de volumen conserva I+N al nivel de redondeo final; presión,
inventario y N exportados pueden redondear independientemente.

## Reducción constante y composición verificada

Si todos los nodos tienen S y J idénticos, `method="constant_public_api"` delega
presión/tasa/acumulado a `pss_material_balance` de #59 con unidades SI verificadas.
Se afirman previamente S/J estrictamente positivos, régimen p_initial≥pwf y tabla
válida. Se verifica el dominio de presión también **en log-diferencial**, antes
de aceptar un float de presión redondeado: una caída fuera de tabla no queda
oculta porque ese float redondee al mínimo. Mantiene y≤60; presión final fuera de
tabla o tasa positiva que subdesborde a cero no se acepta.

Así la reducción constante es exactamente la API existente en sus tres valores
físicos, dentro del dominio común. La referencia de inventario sigue el nuevo
contrato I(p_ref)=0. estimated_time_error_s=0 indica que no hubo inversión temporal
numérica, no precisión real infinita del donor float. Las tolerancias de inversión
se aplican a la ruta variable; la constante usa precisión analítica binary64 del
método verificado. El caso equilibrio no requiere inversión en ninguna ruta.

El test coteja también contra #65 en un tramo constante de presión de fondo. La
implementación no depende de #65 ni modifica ninguno de esos módulos. No convierte
reservoir/stock-tank ni introduce una correlación PVT para componerlos.

## Representabilidad, errores y límites

Operaciones variables en un contexto Decimal local de 80 dígitos y exponente amplio;
la tabla se normaliza a floats antes de ese cálculo. Todo valor físico expuesto
debe caber en float finito; un valor no cero que se subdesborde a cero falla con
`result_out_of_range`. El error temporal estimado se exporta con redondeo float,
no como una cota exacta de alta precisión. No se promete precisión relativa en
cancelaciones arbitrarias ni equivalencia bitwise con otro solver.

Errores ValueError propios: `invalid_number`, `invalid_constitutive_point`,
`unsupported_units_or_basis`, `invalid_pressure_regime`, `invalid_tolerance`,
`invalid_budget`, `constitutive_point_required`, `unordered_or_duplicate_pressure`,
`insufficient_table`, `pressure_outside_table`, `invalid_time`, `result_out_of_range`.
La ruta constante conserva además errores ValueError del modelo público #59
(p. ej. model_range). Las dataclasses de resultado son contenedores inmutables;
ConstitutivePoint valida su entrada. Iterables rotos conservan errores Python.
No se devuelve un estado final tras agotamiento ni resultados parciales ante error.

Este modelo es utilizable end-to-end dentro de sus tablas y dominio, sin exigir
una EOS completa. Quedan fuera presión de fondo variable con S/J variables,
inyección, múltiples fases, temperatura variable, acuíferos, toda geometría,
correlaciones PVT o conversión volumétrica inferida. No se presentan como capacidades
migradas ni se extiende el claim a otros contratos PSS_MB sin sus coeficientes.

## Casos y oráculos independientes

[cases/pvt-pss-variable.json](cases/pvt-pss-variable.json) es sintético. Incluye un
oráculo independiente mpmath de 70 dígitos, versión registrada, que integra
**directamente en presión** S(p)/(J(p)*(p−pwf)) con su cuadratura y busca presión
con bracket, en vez de la variable logarítmica/Simpson de la implementación.
Integra S(p) para volumen por una ruta independiente. Se generaron constantes de
referencia usando mpmath ya disponible solo como herramienta; el paquete y sus
tests no lo importan ni lo añaden como dependencia.

Caso manufacturado exacto: S(p)=1+p, J(p)=(1+p)/2, p_initial=4, pwf=0. Entonces
p(t)=4 exp(−t/2), I(p)=p+p²/2 para p_ref=0 y N=12−I(p). **Ambos** coeficientes
varían, aunque su razón es constante. Otro caso con J=1 y S=1+p verifica
`t=4−p+ln(4/p)` y prueba que no basta congelar S. El fixture general tiene razón
S/J variable y atraviesa un nodo de movilidad, con estado a t=15:
p≈163.03781206013753 Pa, N≈6.665555471330789 m3.

Las pruebas cotejan cada estado, monotonicidad, signo, referencia contable, escala
grande de presión con coeficientes explícitos, exacta reducción #59, cotejo #65,
fronteras sin extensión, tablas degeneradas y fallos de los tres presupuestos.
Para la referencia general se toleran 5e−8 Pa, 2e−9 m3/s y 5e−9 m3, además de
verificar la tolerancia temporal pedida. No se generan expectativas con el módulo
probado ni se usan datos de proveedor.

El PR registra SHA exacto y suite completa desde fuente y contra wheel sin
dependencias instalado en venv nuevo. La suite instalada usa Python -I fuera del
checkout con tests/specs portables; verifica importación desde site-packages sin
fuente en sys.path. No verificado con software proveedor, otras versiones Python
o sistemas operativos. Sin merge de PR ni reintentos de CI.
