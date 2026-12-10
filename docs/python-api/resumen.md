# Diseño de la API Python para clientes de ingeniería

[Decisiones y aceptación (EN)](design.md) · [Contratos por dominio (EN)](contracts.md) · [Trazabilidad interna](trace.md)

Flucto sería el primer cliente. Selecciona el modelo, las fuentes y las opciones de ingeniería y conserva una revisión reproducible. Petro Methods recibe esos datos en Python, valida cada combinación y devuelve resultados con unidades, procedencia y diagnósticos. Las firmas propuestas están pendientes de implementación.

| Tarea | Decisión del cliente y resultado |
| --- | --- |
| Declinación | Elegir volumen mensual, tasa instantánea frente al tiempo o tasa frente al acumulado. Ajustar una vez y reutilizar el modelo para distintos horizontes. Duong, SEPD y PLE proyectan parámetros suministrados. |
| Comparación entre pozos | Declarar integrantes, inclusión del objetivo, ancla, normalización y cobertura. El escenario sitúa el pronóstico frente al grupo; la validación usa mediciones posteriores emparejadas. El corte de disponibilidad precede a la elección del pico y a cualquier interpolación. |
| Mapas | Declarar geometría, orden de ejes, CRS, unidades, bordes de celdas y soporte. El resultado distingue área geométrica, área cubierta e integral. |
| Patrones y barrido | Mantener separadas la asignación contable por vigencia y la simulación de partículas. Componerlas requiere identificadores y correspondencias revisadas, tasas a condiciones de yacimiento, medio físico y pesos. Una trayectoria no demuestra comunicación hidráulica ni saturación. |
| Series | Conservar huecos, nulos y ceros medidos. Especificar ventanas, convención de calendario, unidades, mínimos y política de reinicios. La bisección queda como utilidad interna. |
| Fluidos y física | Identificar fase, base de volumen, referencia estándar, geometría, observable y frontera. La evidencia finita de viscosidad CN10 cubre diez estados. En un acuífero, presión fija da acumulado Wd y caudal fijo da caída de presión pD. |

El catálogo propuesto incluye solo combinaciones comprobadas y disponibles en la instalación. Cada resultado conserva la versión efectiva del contrato y sus controles. Los errores de entrada, la falta de cobertura y un ajuste mal identificado requieren respuestas distintas.

Se propone retirar rutas duplicadas del futuro contrato y conservar los núcleos numéricos. La aceptación exige probar cada ruta mediante la wheel instalada, reproducir los rechazos y resultados actuales, repetir el análisis con los datos disponibles al corte y comprobar las correspondencias entre dominios con un cliente real. Este PR entrega documentación de diseño.
