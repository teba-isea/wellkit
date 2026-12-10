# Elige un método por tarea

[English](methods.md) · **Español** · [Volver al README](../README.es.md)

| ¿Qué quieres hacer? | Qué datos necesitas y qué obtienes | Por dónde empezar |
| --- | --- | --- |
| ¿Cuánto petróleo podría producir un pozo el próximo mes? | Ajusta una curva de declinación exponencial de Arps a volúmenes mensuales de petróleo. El pronóstico da los barriles de cada mes y la tasa al cierre. | [Pronóstico con tus datos](arps-monthly.es.md) |
| ¿Cómo varía la producción entre pozos? | Agrupa los valores de producción en las mismas unidades por completación (la parte productora de un pozo) y por mes desde un inicio elegido. Indica el mínimo de completaciones por mes. El método devuelve percentiles de producción para los meses con cobertura suficiente. | [Percentiles mensuales (español)](../specs/typewell-statistics.md) |
| ¿Dónde difieren dos mapas? | Usa dos grillas regulares con las mismas coordenadas, sistema de referencia y unidades para obtener la diferencia en cada celda comparable. | [Resta de grillas alineadas (español)](../specs/grid-subtract-aligned.md) |
| ¿Qué área abarca un grupo de pozos? | Indica las ubicaciones de los pozos con coordenadas x/y proyectadas en un sistema común y con unidades compatibles. El método calcula el contorno, el área y las distancias del grupo. Proyecta la latitud y la longitud antes de usar este método plano. | [Geometría plana de pozos (español)](../specs/pattern-geometry.md) |
| ¿Cómo comparo tasas diarias entre meses de distinta duración? | Indica el volumen mensual y el período de calendario. Al dividir el volumen entre los días reales se obtiene la tasa media diaria. | [Cálculos de calendario (español)](../specs/series-calendar.md) |
| ¿Cómo cambian la presión y la producción en un yacimiento cerrado? | Para una sola fase de fluido, indica la presión inicial del yacimiento, la presión de fondo fluyente fija, la productividad y el almacenamiento constantes y el tiempo transcurrido. El modelo devuelve la presión media del yacimiento, la tasa y la producción acumulada. | [Balance de materiales de un yacimiento cerrado (español)](../specs/pvt-pss-material-balance.md) |

Cada tarea tiene una ruta pública en Python. La [referencia de la API de Python](python-api/README.md), en inglés, describe los ocho módulos.
