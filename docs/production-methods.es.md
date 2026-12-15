# Métodos para proyectar la producción mensual

[English](production-methods.md) · **Español** · [Métodos por tarea](methods.es.md)

Comienza con volúmenes de petróleo en superficie por mes calendario. Fija el
corte y conserva las fechas que conocías al emitir. Una observación sin fila,
un cero reportado y un total de mes parcial requieren tratamientos distintos.
Ejecuta el [ejemplo sintético](../examples/production_methods.py) para ver
las opciones desde el mismo historial.

| Pregunta | Opción en Wellkit | Qué revisar |
| --- | --- | --- |
| ¿Qué pasa si continúa la última tasa media diaria? | `production.persist_monthly` | Antigüedad del dato, interrupciones y ceros. |
| ¿Cómo se proyecta una declinación elegida? | `production.forecast_monthly` con exponencial, hiperbólica, armónica o FreeB | Dominio del ajuste, ventana y diagnóstico. `decline.forecast` también proyecta Duong, SEPD y PLE con parámetros conocidos. |
| ¿Qué cambia al dar más peso a lo reciente? | `decline.WeightedExponential` | Declara la semivida en meses y contrasta en datos reservados. |
| ¿Qué cambia al igualar el último volumen? | `production.compare_monthly` | Conserva el ajuste, el reescalado y la persistencia. Revisa el residuo del último mes. |
| ¿Cómo proceder tras un reinicio documentado? | Elige `start` del nuevo tramo en `production.forecast_monthly` | Usa evidencia operativa al corte. Un salto o cero aislado carece de causa comprobada. |
| ¿Cuánto produciría bajo una disponibilidad declarada? | `production.forecast_monthly_with_availability` | Ajuste en volúmenes equivalentes y fracción futura explícita. Comprueba la calidad de las horas. |
| ¿Cómo aplicar coeficientes calibrados en pozos comparables? | `production.project_monthly_from_recent_rates` | Especifica un triple por mes. Registra origen, edad y horizonte de los coeficientes. |
| ¿Cómo cuantificar dispersión a partir de errores históricos? | `production.volume_prediction_interval` | Emplea pronósticos vencidos comparables y mide cobertura en otra muestra. Calibra los totales directamente. |

Para comparar ventanas, repite el mismo ajuste con cada `start` fijado antes
de observar resultados. Si quieres promediar pronósticos, verifica fechas
iguales y aplica pesos explícitos a los volúmenes. Evalúa la combinación
como un método adicional. Si el ajuste se rechaza,
`production.compare_monthly_or_persistence` permite conservar la referencia
y su código de revisión.

## Alcance de lo incorporado

De los pilotos DCA-001 a DCA-023 se incorporan cálculos con entradas definidas
y expectativas analíticas verificables. Su disponibilidad como opciones es
independiente de su desempeño retrospectivo. La recencia, el escenario de horas
y los intervalos presentaron resultados distintos por población. La receta de
tasas recientes permite aportar coeficientes propios. Los coeficientes
congelados en los pilotos, los selectores automáticos, la detección de cambios,
los árboles y modelos fundacionales se conservan en el laboratorio con sus
evaluaciones. Para ejecutarlos sobre datos propios, usa el entorno y protocolo
del estudio y compara los mismos cortes, volúmenes y observaciones disponibles.
El marco de comparación distingue pronóstico efectivo, escenario operativo y
potencial de producción.

[Referencia de Python](python-api/production.md) · [Contrato y casos sintéticos](../specs/monthly-forecast-methods.md) · [Diseñar una comparación](../research/production-forecasting.es.md)
