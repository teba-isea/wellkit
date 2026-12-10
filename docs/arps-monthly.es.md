# Pronostica la producción mensual de petróleo con tus datos

[English](arps-monthly.md) · **Español** · [Volver al README](../README.es.md) · [Métodos por tarea](methods.es.md)

Empieza por la [instalación y el ejemplo](../README.es.md). Mantén activo el entorno virtual y edita la copia de `arps_monthly.py` que está en tu proyecto.

1. **Sustituye las observaciones.** Para cada mes reportado, indica la fecha del primer día y el total de barriles de petróleo producidos durante todo ese mes calendario. Por ejemplo, `decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.6419958899164)` representa el total de los 29 días de febrero. Si falta el dato de un mes, déjalo sin fila. El calendario conserva el tiempo transcurrido.
2. **Elige el período de ajuste.** El ejemplo ajusta todas las observaciones. Para acotar el ajuste, pasa a `decline.fit_monthly` las fechas de inicio de mes `start` y `stop`. El período incluye el inicio y excluye el final. El ajuste requiere al menos tres meses completos distintos con volúmenes positivos dentro de su ventana. Conserva los ceros medidos en tus registros: `decline.fit_monthly` rechaza una ventana que los contenga, incluso si hay otros tres meses positivos. Si el cero corresponde a un cierre del pozo, este modelo exponencial no puede describir ese cierre.
3. **Define las fechas del pronóstico.** En la llamada a `decline.forecast`, fija `as_of` en el último día calendario anterior al primer mes que quieres pronosticar. Indica en `months` cuántos meses completos quieres proyectar. Ejecuta la copia desde tu proyecto con `python -I arps_monthly.py`.

La primera fila marca el punto de partida, con volumen pronosticado cero. Cada fila posterior da los barriles del mes, los barriles acumulados desde el inicio del pronóstico y la tasa al cierre en barriles por día. Para evaluar un pronóstico, compara sus volúmenes mensuales con los totales medidos de meses que dejaste fuera del ajuste.

La [referencia de Arps exponencial (español)](../specs/arps-monthly.md) contiene la fórmula, los límites del ajuste y los errores. Tres mediciones mensuales permiten intentar el ajuste; su precisión debe comprobarse aparte.
