# Migración de capacidades a Python

## Declinación y pronóstico empírico

- [x] [Arps exponencial mensual para petróleo (primer porte): serie, ajuste por volumen mensual y pronóstico.](specs/arps-monthly.md)
- [x] [Arps hiperbólico.](specs/arps-free-b.md)
- [x] [Arps armónico.](specs/arps-general-fit.md)
- [x] [Pronóstico Duong.](specs/duong.md)
- [x] [Pronóstico SEPD (exponencial estirada).](specs/sepd.md)
- [x] [Pronóstico PLE (exponencial de ley de potencia).](specs/ple.md)
- [x] [Ajuste clásico tasa–tiempo en las familias y restricciones cotejadas.](specs/decline-rate-time-refinement.md)
- [x] [Ajuste clásico tasa–acumulado en los casos definidos y cotejados.](specs/decline-rate-cum-active.md)
- [x] [Conversión entre declinación nominal y efectiva con intervalo explícito.](specs/decline-conventions.md)
- [x] [Anclaje y reanclaje de una curva al histórico.](specs/anchoring.md)
- [x] [Pronóstico Arps por tramos de calendario.](specs/arps-schedule.md)
- [x] [Corte de un pronóstico por límites de tasa, tiempo o acumulado, según el caso definido.](specs/forecast-limits.md)

## Pozo tipo y estadística

- [x] [Alineación de históricos mensuales por primera observación válida.](specs/typewell-alignment.md)
- [x] [Alineación por pico de producción.](specs/typewell-alignment.md)
- [x] [Alineación por fecha de evento suministrada.](specs/typewell-alignment.md)
- [x] [Normalización por factor fijo por completación.](specs/typewell-alignment.md)
- [x] [Percentiles mensuales de excedencia P10/P50/P90 con cobertura mínima.](specs/typewell-statistics.md)
- [x] [Distribución acumulada empírica de una muestra.](specs/typewell-statistics.md)
- [x] [Ajuste normal de la distribución acumulada.](specs/typewell-statistics.md)
- [x] [Relleno de eventos numéricos en el alcance mensual documentado.](specs/typewell-events.md)
- [x] [Pronóstico de la serie P50 con el motor de declinación.](specs/typewell-forecast.md)

## GIS y grillas

- [x] [Resta celda a celda de grillas alineadas.](specs/grid-subtract-aligned.md)
- [x] [Remuestreo bilineal a los centros de una grilla destino.](specs/grid-bilinear-resample.md)
- [x] [Interpolación por distancia inversa (IDW), con reglas de vecindad y radio explícitas.](specs/grid-idw.md)
- [x] [Interpolación por spline de placa delgada, con política de selección de vecinos explícita.](specs/grid-thin-plate.md)
- [x] [Kriging ordinario con semivariograma lineal.](specs/grid-ordinary-kriging.md)
- [x] [Kriging ordinario con semivariograma esférico en los casos cotejados.](specs/grid-ordinary-kriging.md)
- [x] [Máscara poligonal con huecos aplicada a una grilla.](specs/grid-polygon-mask-area.md)
- [x] [Trazado de curvas de nivel con cierre de líneas y huecos sin datos.](specs/grid-contours.md)
- [x] [Intersección de polígonos.](specs/grid-overlay.md)
- [x] [Unión de polígonos.](specs/grid-overlay.md)
- [x] [Diferencia de polígonos.](specs/grid-overlay.md)
- [x] [Diferencia simétrica de polígonos.](specs/grid-overlay.md)
- [x] [Área geométrica de un polígono.](specs/grid-polygon-mask-area.md)
- [x] [Área de cobertura válida de una superficie dentro de un polígono.](specs/grid-coverage-integral.md)
- [x] [Integral de una superficie en un polígono con celdas parciales y huecos.](specs/grid-coverage-integral.md)

## Patrones y barrido

- [x] [Asignación mensual de completaciones a patrones por vigencia.](specs/pattern-allocation.md)
- [x] [Reparto de producción e inyección por factor y pérdida de inyección.](specs/pattern-allocation.md)
- [x] [Combinación y filtrado explícitos de conjuntos de patrones dentro del alcance cotejado.](specs/pattern-aggregation.md)
- [x] [Suma mensual por patrón.](specs/pattern-aggregation.md)
- [x] [Promedio mensual por patrón con tratamiento del cero explícito.](specs/pattern-aggregation.md)
- [x] [Geometría de patrones: contornos, áreas y distancias.](specs/pattern-geodesic.md)
- [x] [Líneas de corriente de un barrido productor–inyector.](specs/pattern-anisotropy.md)
- [x] [Frentes de avance del barrido a tiempos solicitados.](specs/pattern-anisotropic-fronts.md)
- [x] [Factores de reparto productor–inyector a partir del barrido.](specs/pattern-weighted-allocation.md)

## Series, fórmulas, calendario y unidades

- [x] [Agrupación de observaciones por períodos calendario.](specs/series-calendar.md)
- [x] [Desplazamiento y diferencia entre fechas calendario.](specs/series-calendar.md)
- [x] [Tiempo transcurrido en días y meses, sin comprimir huecos.](specs/series-calendar.md)
- [x] [Normalización de volumen a tasa por días calendario.](specs/series-calendar.md)
- [x] [Escalado y conversión de unidades de series con factores explícitos.](specs/series-scaling.md)
- [x] [Suma y promedio móviles sobre ventanas explícitas.](specs/series-reductions.md)
- [x] [Reducciones por período: suma, promedio, extremos y primer/último valor.](specs/series-reductions.md)
- [x] [Reducciones acumuladas y reinicio explícito de acumuladores.](specs/series-reductions.md)
- [x] [Medidas de dispersión sobre series: varianza, desviación estándar y desviación absoluta.](specs/series-reductions.md)
- [x] [Correlación de series con observaciones emparejadas.](specs/series-comparison.md)
- [x] [Suma y promedio entre series con columnas explícitas.](specs/series-comparison.md)
- [x] [Selección de observaciones por posición o fecha sobre una serie ya resuelta.](specs/series-comparison.md)
- [x] [Cambio absoluto y porcentual entre observaciones.](specs/series-comparison.md)
- [x] [Interpolación de series con pares XY explícitos.](specs/series-interpolation.md)
- [x] [Evaluación de series escalonadas.](specs/series-interpolation.md)
- [x] [Integración de área bajo una serie.](specs/series-interpolation.md)
- [x] [Búsqueda de raíz con función e intervalo explícitos.](specs/series-numerics.md)
- [x] [Ajuste de curvas sobre datos explícitos en las familias cotejadas.](specs/series-polynomial-fit.md)
- [x] [Cálculo de calidad del ajuste (R²) sin estado de sesión.](specs/series-numerics.md)
- [x] [Descuento de flujos con período y tasa explícitos.](specs/series-discount.md)

## PVT y modelos físicos

- [x] [Correlaciones PVT de petróleo en los dominios cotejados.](specs/pvt-oil-checked-state.md)
- [x] [Correlaciones PVT de agua en los dominios cotejados.](specs/pvt-water-effective-state.md)
- [x] [Propiedades de gas a partir de gravedad específica.](specs/pvt-gas-state.md)
- [x] [Propiedades de gas por composición, con impurezas en los rangos cotejados.](specs/pvt-first-density-gas-viscosity.md)
- [x] [Pronóstico físico para geometría vertical en los casos cotejados.](specs/pvt-vertical-coverage.md)
- [x] [Pronóstico físico para geometría fracturada en los casos cotejados.](specs/pvt-fracture-coverage-contract.md)
- [x] [Pronóstico físico para geometría horizontal en los casos cotejados.](specs/pvt-horizontal-coverage-contract.md)
- [x] [Evaluación con cronograma de presión fluyente por escalones.](specs/pvt-pressure-schedules.md)
- [x] [Evaluación con cronograma de presión fluyente por tramos lineales.](specs/pvt-pressure-schedules.md)
- [x] [Balance de materiales en régimen pseudoestacionario (PSS_MB).](specs/pvt-pss-variable.md)
- [x] [Ajuste de curvas tipo físicas con parámetros y geometría explícitos.](specs/pvt-physical-typecurve-observables.md)
- [x] [Fetkovich en régimen tardío.](specs/fetkovich-late-free-b.md)
- [x] [Fetkovich en régimen transitorio.](specs/fetkovich-radial.md)
- [x] [Respuesta adimensional del acuífero (Wd) en los casos cotejados.](specs/pvt-aquifer-coverage-contract.md)
