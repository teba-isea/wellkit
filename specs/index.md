# Catálogo de contratos portables

El [inventario de capacidades](../TODO.md) es la lista aprobada de 79 capacidades. Cada casilla representa una capacidad y se marca al aceptar su implementación. El único porte inicial es **Arps exponencial mensual para petróleo: serie, ajuste por volumen mensual y pronóstico**, ya implementado. Las grillas permanecen solo especificadas; la existencia de una ficha o de casos no significa que una capacidad esté implementada.

| Capacidad | Estado | Ficha | Casos |
| --- | --- | --- | --- |
| Arps exponencial mensual para petróleo | Implementado; único porte inicial | [arps-monthly](arps-monthly.md) | [Constante](cases/arps-monthly-constant.json), [ajuste](cases/arps-monthly-fit.json), [pronóstico](cases/arps-monthly-forecast.json), [cero medido](cases/arps-monthly-measured-zero.json) |
| Resta celda a celda de grillas alineadas | Solo especificada; implementación pendiente | [grid-subtract-aligned](grid-subtract-aligned.md) | [JSON sintético](cases/grid-subtract-aligned.json) |

Las demás capacidades permanecen pendientes en el inventario hasta que se defina su contrato y se acepte su implementación. Usar la [plantilla de ficha](template.md) para documentar alcance, entradas, reglas, rechazos, salidas y evidencia reproducible. Todos los datos de este catálogo son sintéticos, creados desde cero; los contratos no dependen de archivos externos.
