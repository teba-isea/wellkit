# ¿Qué necesita pronosticar el ingeniero de producción?

[English](production-forecasting.md) · [Lab](README.es.md)

Un pozo produjo 300 bbl en 30 días. Tanto 10 bbl/d durante 30 días como 20 bbl/d durante 15 días dan ese total. Incluso con horas exactas, dividir por el tiempo en producción da la tasa media bajo las condiciones observadas. Sigue sin conocerse la tasa con otro ajuste del levantamiento artificial.

| Decisión de ingeniería | Magnitud | Comprobación independiente |
|---|---|---|
| Planificar la producción efectiva | Petróleo de superficie en el punto de medición declarado, en bbl por mes calendario, incluidas las paradas | Total mensual reconciliado con el mismo criterio de asignación y revisión |
| Comparar planes operativos | bbl mensuales condicionados a un plan fechado de levantamiento, inyección, paradas y capacidad compartida | Verificar las condiciones que ocurrieron. Mantener como escenarios los planes alternativos que nunca se ejecutaron. |
| Evaluar el potencial del pozo | Tasa de petróleo en bbl/d para una terminación, presión, levantamiento, estrangulador y duración de prueba especificados | Prueba independiente con controles, estabilización, unidades e incertidumbre de medición comparables |

Usa la [comparación por fecha de emisión](dca-comparison.es.md) para la primera fila. Puntúa por separado la exponencial, la curva reescalada y la persistencia. Un [resultado de solo persistencia](../specs/monthly-comparison.md) conserva una referencia para revisión cuando se rechaza el ajuste. Cuéntalo por separado de los ajustes válidos. Las otras dos filas son preguntas de investigación. La [guía de la NSTA sobre potencial](https://www.nstauthority.co.uk/media/jpxbl0r5/ukss-production-efficiency-section-guide-2026.pdf#page=28) ilustra el papel de las condiciones de prueba y el levantamiento. Su convención de reporte por campo es propia de esa encuesta.

## Elegir una prueba que pueda cambiar la decisión

Escribe una [ficha local](study-record.es.md) breve antes de modificar un modelo.

1. **Fallo y valor.** Identifica dónde falla el pronóstico actual, quién toma la decisión y qué reducción del error sería útil. Fija la población, la fase, la asignación, las unidades, las fechas de emisión, el horizonte, el deterioro admisible, los intentos y el presupuesto de cómputo. Distingue ceros medidos, ausencias, paradas y revisiones.
2. **Comparación justa.** Fija la misma información y el mismo presupuesto de intervención para cada método. Incluye la persistencia por día calendario, el flujo actual con su respaldo explícito y un rival adecuado al fallo. Un [modelo compartido entre pozos](https://doi.org/10.1016/j.ijforecast.2021.03.004) puede competir con una curva ajustada por pozo. Mide el aporte de los datos operativos retirándolos del mismo método. Para herramientas externas exige pronósticos autorizados con entradas, versiones y ajustes trazables. Puntúa aparte las ediciones manuales.
3. **Tiempo e independencia.** En cada [corte](https://otexts.com/fpp3/toolbox.html#sec-tscv), limita la [información disponible al emitir](https://otexts.com/fpp3/regression.html#ex-ante-versus-ex-post-forecasts) para **todos** los pozos, incluidos los objetivos de entrenamiento, las transformaciones y la calibración. Usa los días productivos futuros observados solo para el diagnóstico. Declara los desfases simulados. Fija los pronósticos antes de revelar los resultados. Reserva periodos posteriores y grupos operativos independientes para la confirmación. El evaluador controla los criterios de aceptación.
4. **Decisión.** Informa el error absoluto mensual emparejado por horizonte, el error acumulado con signo (pronóstico menos observado), las pérdidas grandes, los objetivos ausentes, las abstenciones y la cobertura del respaldo. Considera las instalaciones compartidas y los pozos repetidos al cuantificar la incertidumbre. Para cada variable con intervalos, revisa cobertura, ambas colas, amplitud y [puntuación](https://otexts.com/fpp3/toolbox.html#winkler-score). Registra tiempo de ejecución y esfuerzo de revisión. Detén la prueba si falla un criterio o se agota el presupuesto. Confirma el resultado de la versión congelada de forma independiente dentro del dominio demostrado antes de proponer un [cambio público](../CONTRIBUTING.es.md).

## Comprobar la transferencia según las condiciones operativas

Tres casos históricos venezolanos sugieren controles distintos. Sirven para diseñar estudios. Cada caso necesita observaciones fechadas propias antes de afirmar que un método mejora el pronóstico.

- En [Cerro Negro, Faja del Orinoco](https://www.ogj.com/general-interest/companies/article/17220659/geologic-reality-altered-cerro-negro-development-scheme), se mezclaba crudo extrapesado con condensado para su transporte. Concilia los volúmenes de crudo sin diluir y de mezcla antes de puntuar.
- En [Bachaquero Lago, lago de Maracaibo](https://www.osti.gov/etdeweb/servlets/purl/21008386#page=1), se aplicó inyección cíclica de vapor. Distingue inyección, remojo y producción. Reserva ciclos completos al evaluar la transferencia a un ciclo nuevo.
- En [El Furrial, oriente de Venezuela](https://www.searchanddiscovery.com/abstracts/html/1996/intl/abstracts/1324b.htm), se inyectaba agua para mantener la presión. Comprueba si los historiales fechados de presión e inyección reducen el error en grupos de pozos conectados que quedaron fuera del entrenamiento.
