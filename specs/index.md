# Catálogo de contratos portables

El [inventario de capacidades](../TODO.md) conserva 79 capacidades en seis grupos: **13 implementadas y 66 pendientes**. Las 12 casillas acreditadas por los PR [#5](https://github.com/teba-isea/petro-methods/pull/5), [#6](https://github.com/teba-isea/petro-methods/pull/6), [#7](https://github.com/teba-isea/petro-methods/pull/7), [#8](https://github.com/teba-isea/petro-methods/pull/8) y [#9](https://github.com/teba-isea/petro-methods/pull/9), ya fusionados, se suman al porte anterior de Arps exponencial mensual. Cada estado se limita al alcance de su ficha y a sus casos sintéticos; una ficha por sí sola no acredita una implementación ni paridad con productos.

| Capacidad | Estado | Ficha | Casos |
| --- | --- | --- | --- |
| Arps exponencial mensual para petróleo | Implementado; porte inicial conservado | [arps-monthly](arps-monthly.md) | [Constante](cases/arps-monthly-constant.json), [ajuste](cases/arps-monthly-fit.json), [pronóstico](cases/arps-monthly-forecast.json), [cero medido](cases/arps-monthly-measured-zero.json) |
| Resta celda a celda de grillas alineadas | Implementado; 1 casilla, PR #5 | [grid-subtract-aligned](grid-subtract-aligned.md) | [JSON sintético](cases/grid-subtract-aligned.json) |
| Alineación mensual por primera observación válida, pico o evento y normalización por factor fijo | Implementado; 4 casillas, PR #6 | [typewell-alignment](typewell-alignment.md) | [JSON sintético](cases/typewell-alignment.json) |
| Asignación mensual por vigencia y reparto de producción e inyección | Implementado; 2 casillas, PR #7 | [pattern-allocation](pattern-allocation.md) | [JSON sintético](cases/pattern-allocation.json) |
| Agrupación por períodos, desplazamiento y diferencia de fechas, tiempo transcurrido y volumen a tasa por días calendario | Implementado; 4 casillas, PR #8 | [series-calendar](series-calendar.md) | [JSON sintético](cases/series-calendar.json) |
| Conversión entre declinación nominal y efectiva con intervalo explícito | Implementado; 1 casilla, PR #9 | [decline-conventions](decline-conventions.md) | [JSON sintético](cases/decline-conventions.json) |
| PVT de agua | Alcance parcial del PR [#4](https://github.com/teba-isea/petro-methods/pull/4); casilla pendiente | [pvt-water](pvt-water.md) | [JSON sintético](cases/pvt-water.json) |

La conversión de declinación no acredita las casillas de pronóstico Arps hiperbólico o armónico. El alcance acotado de PVT de agua tampoco acredita la casilla completa de correlaciones PVT. Las demás capacidades permanecen pendientes. Usar la [plantilla de ficha](template.md) para documentar alcance, entradas, reglas, rechazos, salidas y evidencia reproducible. Todos los datos de este catálogo son sintéticos, creados desde cero; los contratos no dependen de archivos externos.
