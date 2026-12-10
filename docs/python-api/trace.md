# Internal evidence crosswalk

[Design](design.md) · [Proposed contracts](contracts.md) · [Baseline manifest](../../TODO.md)

Baseline commit: `39cf30efd7b5a6c53b7998ce99c5a0c8235da8a4`. Source labels are verbatim. Each appears once. Disposition counts capabilities rather than methods, classes, overloads or endpoints.

| Case | Baseline capability and evidence | Proposed route | Disposition |
| --- | --- | --- | --- |
| 5 | [Arps exponencial mensual para petróleo (primer porte): serie, ajuste por volumen mensual y pronóstico.](../../specs/arps-monthly.md) | `decline.fit(history, Exponential(window, max_D))` | Public |
| 6 | [Arps hiperbólico.](../../specs/arps-free-b.md) | `decline.fit(history, Hyperbolic(window, b, D_bounds))` | Public |
| 7 | [Arps armónico.](../../specs/arps-general-fit.md) | `decline.fit(history, Harmonic(window, max_D))` | Public |
| 8 | [Pronóstico Duong.](../../specs/duong.md) | `decline.project(Duong(origin, anchor, rate, a, m), calendar)` | Public |
| 9 | [Pronóstico SEPD (exponencial estirada).](../../specs/sepd.md) | `decline.project(SEPD(anchor, q0, tau_days, n), calendar)` | Public |
| 10 | [Pronóstico PLE (exponencial de ley de potencia).](../../specs/ple.md) | `decline.project(PLE(anchor, q0, C, D_inf, n), calendar)` | Public |
| 11 | [Ajuste clásico tasa–tiempo en las familias y restricciones cotejadas.](../../specs/decline-rate-time-refinement.md) | `decline.fit(points, RateTime(origin, basis, objective, bounds, controls))` | Public |
| 12 | [Ajuste clásico tasa–acumulado en los casos definidos y cotejados.](../../specs/decline-rate-cum-active.md) | `decline.fit(points, RateCumulative(N0, b, objective, bounds))` | Public |
| 13 | [Conversión entre declinación nominal y efectiva con intervalo explícito.](../../specs/decline-conventions.md) | `decline.convert_decline(value, interval, b, convention, direction, representation)` | Public |
| 14 | [Anclaje y reanclaje de una curva al histórico.](../../specs/anchoring.md) | `decline.reanchor(model, anchor, action)` | Public |
| 15 | [Pronóstico Arps por tramos de calendario.](../../specs/arps-schedule.md) | `decline.schedule(segments)` | Public |
| 16 | [Corte de un pronóstico por límites de tasa, tiempo o acumulado, según el caso definido.](../../specs/forecast-limits.md) | `decline.stop(curve, horizon, limits, cumulative_basis)` | Public |
| 20 | [Alineación de históricos mensuales por primera observación válida.](../../specs/typewell-alignment.md) | `cohort.align(rows, FirstValid(), factors)` | Public |
| 21 | [Alineación por pico de producción.](../../specs/typewell-alignment.md) | `cohort.align(rows, Peak(), factors)` | Public |
| 22 | [Alineación por fecha de evento suministrada.](../../specs/typewell-alignment.md) | `cohort.align(rows, Event(months_by_id), factors)` | Public |
| 23 | [Normalización por factor fijo por completación.](../../specs/typewell-alignment.md) | `cohort.align(rows, anchor, FixedFactors(by_id, basis))` | Public |
| 24 | [Percentiles mensuales de excedencia P10/P50/P90 con cobertura mínima.](../../specs/typewell-statistics.md) | `cohort.percentiles(aligned, min_count)` | Public |
| 25 | [Distribución acumulada empírica de una muestra.](../../specs/typewell-statistics.md) | `cohort.distribution(sample, Empirical())` | Public |
| 26 | [Ajuste normal de la distribución acumulada.](../../specs/typewell-statistics.md) | `cohort.distribution(sample, NormalMLE())` | Public |
| 27 | [Relleno de eventos numéricos en el alcance mensual documentado.](../../specs/typewell-events.md) | `cohort.event_values(events, queries, members, mode, linear_fallback)` | Public |
| 28 | [Pronóstico de la serie P50 con el motor de declinación.](../../specs/typewell-forecast.md) | `cohort.project_median(group, calendar, fit_spec)` | Public |
| 32 | [Resta celda a celda de grillas alineadas.](../../specs/grid-subtract-aligned.md) | `spatial.subtract(left, right)` | Public |
| 33 | [Remuestreo bilineal a los centros de una grilla destino.](../../specs/grid-bilinear-resample.md) | `spatial.resample(surface, target_geometry, Bilinear())` | Public |
| 34 | [Interpolación por distancia inversa (IDW), con reglas de vecindad y radio explícitas.](../../specs/grid-idw.md) | `spatial.estimate(samples, target, IDW(power, neighbors))` | Public |
| 35 | [Interpolación por spline de placa delgada, con política de selección de vecinos explícita.](../../specs/grid-thin-plate.md) | `spatial.estimate(samples, target, ThinPlate(neighbors))` | Public |
| 36 | [Kriging ordinario con semivariograma lineal.](../../specs/grid-ordinary-kriging.md) | `spatial.estimate(samples, target, Kriging(Linear(nugget,slope),neighbors))` | Public |
| 37 | [Kriging ordinario con semivariograma esférico en los casos cotejados.](../../specs/grid-ordinary-kriging.md) | `spatial.estimate(samples, target, Kriging(Spherical(nugget,sill,range),neighbors))` | Public |
| 38 | [Máscara poligonal con huecos aplicada a una grilla.](../../specs/grid-polygon-mask-area.md) | `spatial.mask_centers(surface, polygon)` | Public |
| 39 | [Trazado de curvas de nivel con cierre de líneas y huecos sin datos.](../../specs/grid-contours.md) | `spatial.contours(surface, levels, saddle)` | Public |
| 40 | [Intersección de polígonos.](../../specs/grid-overlay.md) | `spatial.overlay(a,b,intersection)` | Public |
| 41 | [Unión de polígonos.](../../specs/grid-overlay.md) | `spatial.overlay(a,b,union)` | Public |
| 42 | [Diferencia de polígonos.](../../specs/grid-overlay.md) | `spatial.overlay(a,b,difference)` | Public |
| 43 | [Diferencia simétrica de polígonos.](../../specs/grid-overlay.md) | `spatial.overlay(a,b,symmetric_difference)` | Public |
| 44 | [Área geométrica de un polígono.](../../specs/grid-polygon-mask-area.md) | `spatial.area(polygon)` | Public |
| 45 | [Área de cobertura válida de una superficie dentro de un polígono.](../../specs/grid-coverage-integral.md) | `spatial.integrate_cells(surface, edges, region).covered_area` | Public |
| 46 | [Integral de una superficie en un polígono con celdas parciales y huecos.](../../specs/grid-coverage-integral.md) | `spatial.integrate_cells(surface, edges, region).integral` | Public |
| 50 | [Asignación mensual de completaciones a patrones por vigencia.](../../specs/pattern-allocation.md) | `patterns.members_at_month(memberships, months)` | Public |
| 51 | [Reparto de producción e inyección por factor y pérdida de inyección.](../../specs/pattern-allocation.md) | `patterns.allocate_volumes(records, memberships, factors, losses)` | Public |
| 52 | [Combinación y filtrado explícitos de conjuntos de patrones dentro del alcance cotejado.](../../specs/pattern-aggregation.md) | `patterns.select(groups, operation, completion_filter)` | Public |
| 53 | [Suma mensual por patrón.](../../specs/pattern-aggregation.md) | `patterns.summarize_monthly(records, selection, Sum())` | Public |
| 54 | [Promedio mensual por patrón con tratamiento del cero explícito.](../../specs/pattern-aggregation.md) | `patterns.summarize_monthly(records, selection, Mean(zero_policy))` | Public |
| 55 | [Geometría de patrones: contornos, áreas y distancias.](../../specs/pattern-geodesic.md) | `patterns.geometry(members, metric)` | Public |
| 56 | [Líneas de corriente de un barrido productor–inyector.](../../specs/pattern-anisotropy.md) | `sweep.paths(wells, seeds, field, integration)` | Public |
| 57 | [Frentes de avance del barrido a tiempos solicitados.](../../specs/pattern-anisotropic-fronts.md) | `sweep.fronts(timed_paths, times, medium)` | Public |
| 58 | [Factores de reparto productor–inyector a partir del barrido.](../../specs/pattern-weighted-allocation.md) | `sweep.allocate(arrivals, seed_weights, convention)` | Public |
| 62 | [Agrupación de observaciones por períodos calendario.](../../specs/series-calendar.md) | `series.group(rows, periods)` | Public |
| 63 | [Desplazamiento y diferencia entre fechas calendario.](../../specs/series-calendar.md) | `series.shift(date, offset, month_end) / series.difference(a,b,month_end)` | Public |
| 64 | [Tiempo transcurrido en días y meses, sin comprimir huecos.](../../specs/series-calendar.md) | `series.elapsed(start, stop)` | Public |
| 65 | [Normalización de volumen a tasa por días calendario.](../../specs/series-calendar.md) | `series.daily_rate(volume, period, volume_unit)` | Public |
| 66 | [Escalado y conversión de unidades de series con factores explícitos.](../../specs/series-scaling.md) | `series.scale(values,factor,unit) / series.convert(values,conversion)` | Public |
| 67 | [Suma y promedio móviles sobre ventanas explícitas.](../../specs/series-reductions.md) | `series.rolling(values,windows,reduction)` | Public |
| 68 | [Reducciones por período: suma, promedio, extremos y primer/último valor.](../../specs/series-reductions.md) | `series.by_period(rows,periods,reduction)` | Public |
| 69 | [Reducciones acumuladas y reinicio explícito de acumuladores.](../../specs/series-reductions.md) | `series.accumulate(values,resets,reduction)` | Public |
| 70 | [Medidas de dispersión sobre series: varianza, desviación estándar y desviación absoluta.](../../specs/series-reductions.md) | `series.dispersion(values,statistic,normalization,center,min_points,null_policy)` | Public |
| 71 | [Correlación de series con observaciones emparejadas.](../../specs/series-comparison.md) | `series.correlate(left,right,min_pairs)` | Public |
| 72 | [Suma y promedio entre series con columnas explícitas.](../../specs/series-comparison.md) | `series.combine(rows,columns,operation,min_points,null_policy)` | Public |
| 73 | [Selección de observaciones por posición o fecha sobre una serie ya resuelta.](../../specs/series-comparison.md) | `series.select(rows,selection,absence,duplicates)` | Public |
| 74 | [Cambio absoluto y porcentual entre observaciones.](../../specs/series-comparison.md) | `series.change(base,current)` | Public |
| 75 | [Interpolación de series con pares XY explícitos.](../../specs/series-interpolation.md) | `series.sample(points,queries,Linear(),outside,missing)` | Public |
| 76 | [Evaluación de series escalonadas.](../../specs/series-interpolation.md) | `series.sample(points,queries,Hold(side),outside,missing)` | Public |
| 77 | [Integración de área bajo una serie.](../../specs/series-interpolation.md) | `series.integrate(points,start,stop,method,missing)` | Public |
| 78 | [Búsqueda de raíz con función e intervalo explícitos.](../../specs/series-numerics.md) | `_internal.bisect(function,bracket,tolerances,budget)` | Internal |
| 79 | [Ajuste de curvas sobre datos explícitos en las familias cotejadas.](../../specs/series-polynomial-fit.md) | `series.fit_trend(points,degree,selection,missing)` | Public |
| 80 | [Cálculo de calidad del ajuste (R²) sin estado de sesión.](../../specs/series-numerics.md) | `series.score_r2(pairs,min_pairs,missing)` | Public |
| 81 | [Descuento de flujos con período y tasa explícitos.](../../specs/series-discount.md) | `series.discount(flows,effective_rate,period,unit)` | Public |
| 85 | [Correlaciones PVT de petróleo en los dominios cotejados.](../../specs/pvt-oil-checked-state.md) | `fluids.oil(state, BlackOil(inputs), properties)` | Public |
| 86 | [Correlaciones PVT de agua en los dominios cotejados.](../../specs/pvt-water-effective-state.md) | `fluids.water(state, Brine(inputs), properties)` | Public |
| 87 | [Propiedades de gas a partir de gravedad específica.](../../specs/pvt-gas-state.md) | `fluids.gas(state, GravityGas(inputs), properties)` | Public |
| 88 | [Propiedades de gas por composición, con impurezas en los rangos cotejados.](../../specs/pvt-first-density-gas-viscosity.md) | `fluids.gas(state, Composition(inputs), properties) / fluids.transport(state,transport)` | Public |
| 89 | [Pronóstico físico para geometría vertical en los casos cotejados.](../../specs/pvt-vertical-coverage.md) | `reservoir.forecast(Vertical(geometry),tank,times)` | Public |
| 90 | [Pronóstico físico para geometría fracturada en los casos cotejados.](../../specs/pvt-fracture-coverage-contract.md) | `reservoir.forecast(Fractured(geometry),tank,times)` | Public |
| 91 | [Pronóstico físico para geometría horizontal en los casos cotejados.](../../specs/pvt-horizontal-coverage-contract.md) | `reservoir.forecast(Horizontal(geometry),tank,times)` | Public |
| 92 | [Evaluación con cronograma de presión fluyente por escalones.](../../specs/pvt-pressure-schedules.md) | `reservoir.schedule(tank,Step(intervals),queries,flow_mode)` | Public |
| 93 | [Evaluación con cronograma de presión fluyente por tramos lineales.](../../specs/pvt-pressure-schedules.md) | `reservoir.schedule(tank,Ramp(intervals),queries,flow_mode)` | Public |
| 94 | [Balance de materiales en régimen pseudoestacionario (PSS_MB).](../../specs/pvt-pss-variable.md) | `reservoir.balance(tank,pwf,times,controls)` | Public |
| 95 | [Ajuste de curvas tipo físicas con parámetros y geometría explícitos.](../../specs/pvt-physical-typecurve-observables.md) | `reservoir.fit(observations,geometry,objective,bounds,window)` | Public |
| 96 | [Fetkovich en régimen tardío.](../../specs/fetkovich-late-free-b.md) | `reservoir.late(history_or_match, LateBDF(basis,origin,window,b,controls))` | Public |
| 97 | [Fetkovich en régimen transitorio.](../../specs/fetkovich-radial.md) | `reservoir.radial(times,scales,observable,controls)` | Public |
| 98 | [Respuesta adimensional del acuífero (Wd) en los casos cotejados.](../../specs/pvt-aquifer-coverage-contract.md) | `aquifer.respond(times,inner_boundary,exterior,controls)` | Public |
