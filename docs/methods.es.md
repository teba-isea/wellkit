# De una pregunta a un resultado

[English](methods.md) · **Español** · [Volver al README](../README.es.md)

[Pronóstico mensual](../examples/production_forecast.py) · [Pozo tipo y calendario](../examples/typewell_calendar.py) · [Balance cerrado](../examples/closed_tank.py) · [Estado del gas](../examples/gas_state.py) · [Volumen cubierto](../examples/mapped_volume.py) · [Conciliación por patrón](../examples/pattern_balance.py) · [Tránsito radial](../examples/radial_transit.py)

## ¿Cuánto podría producir este pozo y cómo se compara con pozos similares?

Empieza con los volúmenes medidos de petróleo de un pozo. La [guía de Arps mensual](arps-monthly.es.md) ajusta la curva al histórico del ejemplo y pronostica los barriles de cada mes futuro y la tasa al cierre. El ajuste requiere al menos tres meses completos con volúmenes positivos. Un mes sin reporte queda como hueco. Un cero medido dentro de la ventana impide este ajuste.

Consulta los [métodos para proyectar la producción mensual](production-methods.es.md) para usar persistencia, ponderación por recencia, escenarios de horas operativas e intervalos a partir de errores previos.

Parte del histórico del pozo, pronostica su producción y compara los barriles mensuales con los de un grupo que elijas. En tu script, elige un mes de inicio para cada completación (la parte productora de un pozo). Alinea los registros por meses desde ese inicio y aplica las mismas unidades y la misma normalización a ambos lados. En cada mes con suficientes registros, compara el volumen mensual del pozo con la mediana o los percentiles del grupo. El grupo describe la variación observada. Sus percentiles no dan un intervalo de confianza del pronóstico. La selección del grupo y la comparación de principio a fin quedan a cargo de tu script. [Alineación de registros mensuales (español)](../specs/typewell-alignment.md) · [Percentiles del grupo (español)](../specs/typewell-statistics.md)

## ¿Dónde difieren los mapas y hasta dónde podría llegar el fluido inyectado?

Resta dos grillas de la misma magnitud para localizar los cambios celda a celda. Deben coincidir las coordenadas, el sistema de referencia y las unidades. Para medir distancias entre pozos, usa coordenadas x/y proyectadas en un sistema común con unidades compatibles. Proyecta la latitud y la longitud antes de calcular distancias en el plano. [Diferencias entre grillas (español)](../specs/grid-subtract-aligned.md) · [Distancias en el plano (español)](../specs/pattern-geometry.md)

Para un inyector aislado, elige dos radios positivos desde el pozo e indica el espesor de la capa, la porosidad y un caudal de inyección constante en condiciones de yacimiento. El modelo radial estima cuánto tarda una partícula de fluido en desplazarse del radio menor al mayor. Puedes variar el caudal para comparar tiempos en la misma roca. Este escenario supone roca uniforme y un solo fluido incompresible. Predecir la llegada de agua a un pozo productor requiere más información de la que aporta este cálculo. [Tiempo de tránsito radial (español)](../specs/pattern-travel-time.md)

## ¿Qué densidad tiene el gas y cómo podría cambiar la presión del yacimiento?

Para calcular la densidad del gas, indica la presión y la temperatura absolutas, la masa molar y el factor de compresibilidad Z del gas en ese estado. Para comparar densidades a dos presiones, indica el Z correspondiente a cada una. [Propiedades del gas y unidades (español)](../specs/pvt-gas-transport.md)

Para pronosticar la presión, parte por separado de un yacimiento cerrado que contiene una sola fase de fluido. Indica la presión inicial del yacimiento, la presión de fondo fluyente fija, el almacenamiento, la productividad y el tiempo transcurrido. El modelo devuelve la presión media del yacimiento, la tasa de producción y el volumen acumulado. El almacenamiento y la productividad permanecen constantes en este modelo. El cálculo de densidad por sí solo no proporciona esos datos. [Balance de materiales de un yacimiento cerrado (español)](../specs/pvt-pss-material-balance.md)

## Compara fechas y unidades sobre la misma base

Usa los días reales del calendario para convertir los barriles mensuales en tasa media diaria. Al normalizar registros, elige y documenta una base común. Para cambiar de unidades por multiplicación, indica el factor de conversión. Pasar de volúmenes de superficie a volúmenes de yacimiento requiere además las propiedades del fluido en las condiciones correspondientes. [Períodos de calendario (español)](../specs/series-calendar.md) · [Escalado y unidades (español)](../specs/series-scaling.md)

La [referencia de la API de Python](python-api/README.md), en inglés, enumera los módulos públicos.
