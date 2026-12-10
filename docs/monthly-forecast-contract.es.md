# Contrato de pronóstico mensual de petróleo para clientes Python

[English](monthly-forecast-contract.md) · **Borrador para revisión**

Un cliente puede pedir volúmenes mensuales de petróleo a partir de un histórico medido o de una curva suministrada. Esta propuesta especifica tres llamadas Python y sus resultados. Hoy existen los núcleos enlazados. Los identificadores, fechas y mediciones de los ejemplos son sintéticos. Las filas numéricas se redondean aquí para su lectura.

## Quién aporta la evidencia

El adaptador selecciona un pozo y una corriente, resuelve identidades, permisos, revisiones y conversiones, y fija una versión inmutable de los datos. Entrega registros tipados, una referencia de origen y la fecha hasta la que se conocían los insumos. La biblioteca valida las declaraciones, ajusta o evalúa la familia solicitada y devuelve entradas utilizadas, diagnósticos y filas. Para la biblioteca, la referencia de origen es opaca. El adaptador conserva la auditoría de lo disponible al cierre, incluidos hora de publicación y huso horario. Una fecha de conocimiento en estos ejemplos representa el cierre del día en ese calendario declarado.

**Base de volumen.** En este ejemplo sintético, un mes completo de 31 días contiene 2000 bbl de petróleo y 20 días operados. La tasa media por día operado es 100 bbl/d. El ajuste mensual recibe los 2000 bbl informados. Si se pide la media calendario, es 2000/31 bbl/d. Rechazar una entrada que solo tenga una tasa media para este ajuste. Multiplicar 100 por 31 fabricaría 3100 bbl. Un reporte completo puede incluir días parados. Ausencia, cero medido y reporte parcial son estados distintos. Exigir la misma base de volumen de petróleo declarada en entradas y salidas.

## Solicitudes y respuestas

El módulo propuesto es `wellkit.decline.monthly`. Define las llamadas mensuales y sus registros de entrada inmutables. La curva SEPD usa un tipo existente de Wellkit. El contexto compartido identifica corriente y unidad. Las fechas son `datetime.date` (aquí con alias `d`). Los meses empiezan el día uno. La ventana de ajuste incluye el inicio y excluye el fin. Las filas llevan el cierre de mes calendario. La fila cero contiene volumen futuro cero y la tasa al inicio del día siguiente. Las filas posteriores integran días reales, incluidos los bisiestos. El acumulado comienza en el cierre de referencia. Los meses relativos requieren un origen calendario explícito antes de entrar en esta interfaz.

### 1 Ajustar un modelo reutilizable a volúmenes medidos

```python
from datetime import date as d

oil = OilSeries(well_id="well-a", volume_unit="bbl", volume_basis="stock_tank_oil")
close = d(2024, 5, 31)
fitted = fit_monthly_oil(
    series=oil, source=Snapshot("history-v1", known_at=close),
    observations=(
        MonthVolume(d(2024, 2, 1), 2677.6419958899164, complete=True),
        MonthVolume(d(2024, 4, 1), 653.2356053642561, complete=True),
        MonthVolume(d(2024, 5, 1), 326.08803467783173, complete=True),
    ),
    options=ExponentialArpsFit(max_decline_per_day=0.1),
    choices_known_at=close,
    fit_start=d(2024, 2, 1), fit_stop=d(2024, 6, 1), as_of=close,
)
```

Esta opción fija b=0 y el ancla temporal en fit_start. Estima q0>0 y D en [0, max_decline_per_day] minimizando el error cuadrático sin pesos de volumen mensual. Un ajuste en el límite superior o no identificable puede fallar. La cota 0,1/día es una elección explícita del ejemplo. Esta opción no permite fijar arbitrariamente q0 o D. Se requieren al menos tres meses completos positivos en la ventana. Rechazar duplicados, parciales, negativos y valores no finitos. Conservar meses ausentes como huecos y fallar ante un cero medido dentro de la ventana. Seleccionar solo observaciones de la ventana y exigir que su último día sea ≤ as_of.

Para validación temporal, devolver también `choices_known_at`: fecha en que se fijaron familia, controles y ventana. La fecha efectiva de conocimiento del ajuste es la posterior entre esa fecha y la del snapshot. La ejecución retrospectiva puede ocurrir después; el adaptador acredita que ambas decisiones estaban disponibles al cierre.

**Respuesta del ajuste.** Devolver un resultado inmutable con el modelo ajustado, el diagnóstico y su evidencia. Registrar corriente, corte de datos (as_of), snapshot, ventana y opciones resueltas. Registrar familia, operación, versión instalada de la distribución, revisión del contrato y referencia de compilación cuando la aporte el cliente. Conservar parámetros a precisión completa, unidades, condición fija/libre y ancla. Aquí q0≈128 bbl/d y D≈0,0239016269158602/día. Se usaron febrero, abril y mayo, con marzo ausente. SSE≈0 bbl², frontera inferior falsa, cota superior 0,1/día. Conservar el diagnóstico del núcleo (perfil numérico acotado sin intervalo de confianza ni garantía de unicidad).

### 2 Proyectar el modelo Arps ajustado y una curva SEPD suministrada

```python
from wellkit.decline import SEPD

a = project_monthly_oil(series=oil, model=fitted, as_of=close, months=2)
s = project_monthly_oil(
    series=oil, source=ParameterSet("scenario-v1", known_at=d(2024, 5, 15)),
    model=SEPD(anchor=d(2024, 2, 1), q0_bbl_day=100, tau_days=29, n=0.5),
    as_of=close, months=2,
)
```

**Respuesta de proyección.** Ambas proyecciones devuelven corriente, cierre de proyección, horizonte, versión del modelo y filas mensuales. Para Arps se pasa el resultado completo del ajuste. Si el cliente lo persiste, al cargarlo debe reconstruir juntos el modelo a precisión completa y su evidencia, incluidos snapshot original, corte del ajuste, fechas de elección, fecha efectiva de conocimiento y diagnóstico. La proyección hereda esa evidencia y rechaza una corriente incompatible o una fuente de reemplazo. Cambiar los meses reutiliza el mismo ajuste. Para SEPD el cliente entrega la curva y la fuente de parámetros con fecha de conocimiento. Devolver los cuatro campos del modelo. El ancla define la edad de la curva. Cada proyección registra su familia y operación=project. Estas son sus filas.

| family | month_end | volume_bbl | cumulative_bbl | rate_bbl_day |
| --- | --- | ---: | ---: | ---: |
| Arps | 2024-05-31 | 0 | 0 | 7.098854 |
| Arps | 2024-06-30 | 152.008832 | 152.008832 | 3.465596 |
| Arps | 2024-07-31 | 75.881138 | 227.889971 | 1.651913 |
| SEPD | 2024-05-31 | 0 | 0 | 12.968476 |
| SEPD | 2024-06-30 | 345.257115 | 345.257115 | 10.209388 |
| SEPD | 2024-07-31 | 283.151831 | 628.408946 | 8.166195 |

### 3 Comparar proyecciones en los mismos meses

```python
diff = compare_monthly_oil(left=a, right=s, mode=ScenarioDifference())
score = compare_monthly_oil(
    left=a, right=s,
    mode=HeldOutVolumes(
        series=oil, source=Snapshot("actuals-v2", known_at=d(2024, 8, 15)),
        observations=(MonthVolume(d(2024, 6, 1), 150, complete=True),),
        missing="report_coverage",
    ),
)
```

Exigir la misma corriente, unidad, base de volumen, cierre y meses ordenados de proyección. Excluir la fila cero. Devolver referencias de trazabilidad de ambas entradas y la definición de la métrica. ScenarioDifference devuelve derecha menos izquierda en bbl por mes: junio +193,248283, julio +207,270693. No requiere observaciones ni calcula exactitud. Se permiten parámetros posteriores en un escenario retrospectivo y se deben etiquetar así.

Para un modelo ajustado, HeldOutVolumes rechaza evidencia ausente o un cierre de proyección anterior al corte original del ajuste o a su fecha efectiva de conocimiento. Recargar el ajuste o cambiar el horizonte conserva ambas fechas. HeldOutVolumes exige que ambas proyecciones y la elección de parámetros usen solo evidencia disponible al cierre. La aplicación reconstruye esa versión, fija las revisiones de entrada y por separado fija la revisión de las mediciones usada para evaluar. Las mediciones deben corresponder a meses completos posteriores y estar disponibles en el snapshot de evaluación. Devolver junio observado=150 bbl, errores con signo (proyectado−observado) +2,008832 y +195,257115 bbl. Julio observado=None y ambos errores=None. Cada error absoluto medio es el error absoluto de junio. Cada suma con signo coincide con su error de junio y describe únicamente los meses cubiertos. Cobertura=1/2 con julio listado como ausente. Un cero cuenta como medido. Con cobertura cero, devolver métricas indefinidas y conteos. Admitir también missing="raise". Rechazar ventanas distintas y conservar ausencias.

## Capacidades y controles actuales por familia

| Familia y evidencia | Operación y entrada verificadas | Controles y límites |
| --- | --- | --- |
| [Arps mensual](../specs/arps-monthly.md) | Ajuste a bbl de meses completos, evaluación de tasa e integral y proyección calendario. | Exponencial fija b=0. [b fijo](../specs/arps-general-fit.md) admite 0<b≤1. [b libre](../specs/arps-free-b.md) tiene sus propias cotas b/D y controles de identificación. La primera opción propuesta de ajuste expone solo el exponencial. |
| [Arps instantáneo](../specs/decline-rate-time-refinement.md) | Ajuste a pares tiempo/tasa y evaluación de tasas. Unidad común de tiempo, D por unidad de tiempo, tasas observada y de referencia en la misma unidad. | Ancla, cotas q0/D/b, política de ausentes y presupuesto de refinamiento explícitos. [b fijo](../specs/decline-classic-rate-time.md) usa su propio criterio. No se adaptan medias por día operado. |
| [SEPD](../specs/sepd.md) | Evaluar tasa, integrar bbl y proyectar meses con ancla, q0 en bbl/d, tau en días y n adimensional. | q0,tau>0, 0<n≤1. La integral tiene límites de dominio y convergencia. No hay ajuste a histórico. |
| [Duong](../specs/duong.md) | Evaluar tasa, integrar bbl y proyectar con origen, ancla posterior, tasa al ancla en bbl/d y a,m en convención diaria. | a>0, m>1, tasa aditiva cero. Sin ajuste histórico ni origen inferido. |
| [PLE](../specs/ple.md) | Evaluar tasa, integrar bbl y proyectar con ancla, q0 en bbl/d, C en día⁻ⁿ, D∞ en día⁻¹ y n. | C,D∞≥0, q0>0, 0<n≤1. Coeficientes distintos y límites de integración. Sin ajuste histórico. |

## Configuración y errores

El cliente elige operación y opciones tipadas. La aplicación puede precargar una configuración de estudio identificada y versionada. Los campos explícitos prevalecen sobre esa configuración antes de la llamada. La biblioteca valida y devuelve la combinación resuelta; los controles de ingeniería ausentes producen error. Una convención fija de familia (b=0 exponencial) no puede sobrescribirse. La precisión visual y las etiquetas traducidas corresponden a la aplicación. Conservar la precisión numérica y la base de los datos originales. La biblioteca no elige familia, convierte tasas medias a instantáneas ni reconstruye revisiones.

Los errores propuestos contienen código, ruta de campo, período afectado cuando aplique y causa del núcleo. Ejemplos: `wrong_quantity / observations[0].volume_bbl`, `measured_zero / observations[2].volume_bbl`, `insufficient_months / fit_start`, `invalid_bound / options.max_decline_per_day`, `invalid_shape / model.n`, `cutoff_overlap / fit_stop`, `future_evidence / right.source.known_at` (solo validación), `basis_mismatch / right.series.volume_basis`. Distinguir entradas inadmisibles de fallo numérico; una integral fallida o un ajuste no identificado no devuelve proyección parcial. Nunca sustituir la familia.

Usar la tabla de familias para revisar las operaciones admitidas. Diferir un catálogo en tiempo de ejecución hasta que un cliente necesite negociar versiones. Entonces exponer solo combinaciones probadas de familia, operación, observable y unidades. El cliente controla textos y visibilidad en la interfaz. Otros dominios pueden adoptar solicitudes tipadas con resultados propios: una resta de grillas conserva coordenadas y CRS; las propiedades de fluidos conservan presión, temperatura y base de volumen. No hace falta un objeto de cálculo común. Los nombres públicos pueden evolucionar independientemente de las importaciones v0.1.0. Preservar entradas históricas, unidades, resultados numéricos y rechazos con casos de regresión; documentar una migración explícita si cambia el significado de un dato.

## Evidencia de aceptación para implementar

1. Instalar la wheel sin dependencias en un entorno limpio. Fuera del checkout, ejecutar núcleos y llamadas propuestas con Python -I. Comparar cada fila, parámetros y diagnósticos antes de redondear (tolerancias para filas ordinarias del ejemplo: relativa 2e-12 y absoluta 1e-10). Probar febrero bisiesto, horizonte cero y frontera de fin de mes. Registrar versión instalada y de compilación, digest de wheel y resultados.

2. Añadir junio a la misma entrada sintética y repetir el ajuste de mayo. Deben coincidir meses seleccionados, parámetros y SSE. Recargar el ajuste de mayo y proyectar primero un mes y luego dos: junio debe coincidir en ambos, incluida la referencia a la evidencia. Puntuar una proyección al cierre de abril con el ajuste de mayo debe fallar incluso tras recargarlo. Rechazar una ventana explícita posterior al cierre. En la validación retrospectiva del adaptador, una corrección posterior de mayo no reemplaza el snapshot original. Un juego de parámetros conocido en junio puede compararse como escenario retrospectivo, pero debe fallar al evaluar fuera de muestra al cierre de mayo.

3. Reproducir el ejemplo sintético de 31 días y verificar el total exacto del período junto con la duración operada y la semántica de tasa. Probar mes ausente, cero medido, reporte parcial, duplicado, series/bases distintas, cobertura nula y un mes con cero medido al puntuar. Los ejemplos en ambos idiomas deben producir resultados numéricos idénticos.
