# Comparar pronósticos mensuales con los datos disponibles al emitirlos

[English](dca-comparison.md) · [Preparación](dca.es.md) · [Evaluador](../evaluation/dca_comparison.py) · [Controles](../tests/test_dca_comparison.py)

**¿Cuánto cambia el error al igualar el último volumen mensual frente al ajuste exponencial original y a la persistencia?** Fija los pozos, las fechas de emisión, el retraso, el horizonte y las versiones de los datos antes de examinar los errores. Lab conserva los tres pronósticos. La elección queda en manos del investigador.

## Ejecutar el control sintético

Usa la [rueda instalada](dca.es.md) con `production.compare_monthly` y ejecuta el comando desde la revisión de confianza. En cada repetición elige un nombre de ejecución nuevo.

```sh
"$work/env/bin/python" -I tools/lab.py dca dated control --pilot \
  --compare-at 2023-12-31 --compare-at 2024-06-30 --lag-months 2 --horizon 6
```

Debes obtener **4 series, 24 registros, 0 fallos y 3 sin puntuar**. El comando guarda el informe y sale con código 1 porque se retiraron datos a propósito. En la serie `incomplete` solo se conocen los 3.000 bbl de septiembre del segundo horizonte. En `step` la tasa se mantiene en 60 bbl/d tras una caída anterior. La persistencia reproduce ambos horizontes. Este caso sintético no demuestra precisión predictiva en campo.

## Fijar qué se sabía al emitir el pronóstico

Repite `--compare-at` para distintos cierres de mes. Cada `issued_on` corresponde al final del día de emisión. Indica un entero no negativo en `--lag-months`, incluso si es cero. En este informe `as_of` es el cierre del **último mes de producción admisible**, calculado al retroceder ese número de meses de calendario. La última medición disponible puede ser anterior. La biblioteca recibe solo las observaciones admisibles y proyecta desde la fecha de emisión. Este calendario es incompatible con `--first`, `--step` y los demás modos de DCA.

Para emitir el 30 de junio de 2024 con dos meses de retraso, el historial llega hasta abril. Mayo y junio transcurren sin observaciones. Los seis objetivos van de julio a diciembre, pasos 3 a 8 desde abril. Los meses ausentes mantienen su lugar. Cada serie del archivo conserva todas las emisiones solicitadas, incluso sin historial o sin seguimiento. El horizonte predeterminado es de seis meses.

Para usar datos propios sustituye `--pilot` por `--input "$HOME/oil.csv"`. Usa UTF-8, un seudónimo estable y una de estas cabeceras exactas.

- `well,month,volume_bbl` representa una sola captura. Admite una fila por pozo y mes. El retraso simula la disponibilidad. Si el archivo incluye revisiones posteriores, la reconstrucción puede estar sesgada.
- `well,month,volume_bbl,available_on` registra versiones fechadas. Incluye cuándo estuvo disponible cada versión, en el cierre del mes de producción o después. Para cada mes admisible se utiliza la última versión conocida al emitir, incluida una publicación de ese día. Dos versiones del mismo pozo y mes con idéntica fecha son ambiguas y se rechazan. Para puntuar se usa la última versión de cada objetivo en el archivo congelado, aunque se publicase después.

Usa fechas ISO y el primer día del mes para `month`. Ingresa totales mensuales completos de petróleo de superficie en bbl, finitos y no negativos. Omite un mes desconocido o deja su volumen vacío. Una revisión vacía retira el valor anterior. Un cero reportado es una medición. Verifica la disponibilidad histórica en la fuente. El programa no autentica las fechas.

```csv
well,month,volume_bbl,available_on
A,2024-01-01,310,2024-02-20
A,2024-02-01,290,2024-03-05
A,2024-03-01,310,2024-04-30
A,2024-03-01,620,2024-05-01
A,2024-05-01,275,2024-06-10
A,2024-06-01,310,2024-07-01
```

Guarda este CSV sintético en `$work/oil.csv` y ejecuta la emisión de abril.

```sh
"$work/env/bin/python" -I tools/lab.py dca dated april --input "$work/oil.csv" \
  --compare-at 2024-04-30 --lag-months 1 --horizon 2
```

Con `--compare-at 2024-04-30 --lag-months 1 --horizon 2` el ajuste conoce los 310 bbl de marzo. La corrección a 620 bbl llega al día siguiente. Las tres proyecciones dan 310 y 300 bbl en mayo y junio. Frente a las mediciones, el error absoluto medio (MAE) es de 22,5 bbl/mes y la sobrestimación acumulada es de 25 bbl.

## Leer el informe

Abre `${WELLKIT_LAB_HOME:-$HOME/.wellkit/lab}/dated/dca/control.json`. El protocolo `wellkit-dca-comparison-v1` registra el calendario, la versión de Python y las huellas de la instalación, los dos archivos del evaluador y el CSV si se suministró. Conserva los identificadores, fechas, mediciones y registros completos en tu equipo.

- `exp` usa todos los totales admisibles para ajustar [Arps exponencial](../specs/arps-monthly.md), con D entre 0 y 1 día⁻¹. `rescaled` iguala la integral del último mes observado. `naive` mantiene constante la tasa media diaria de calendario de ese mes. Consulta las [ecuaciones y límites](../specs/monthly-comparison.md). `last_available_on` indica cuándo se conoció la versión de `last_observed_month` si se proporcionó ese dato. El registro reescalado incluye el residuo dentro del ajuste, observado menos ajustado.
- Un cero medido en el historial impide ajustar la curva. La persistencia puede usar un último total de cero. Si solo falla la normalización, Lab prueba el pronóstico original por separado. `fit_failed` conserva el código de rechazo y deja nulas las predicciones. `invalid_score` indica un fallo aritmético. Informa de fallos y cobertura antes de comparar errores.
- Para H objetivos observados y errores eⱼ = pronosticado − observado, `mae_bbl` = Σ|eⱼ|/H y `bias_bbl` = Σeⱼ en bbl. Si falta algún objetivo, se conservan las H predicciones, las mediciones desconocidas se indican con `null` y ambas métricas quedan en `null`. El registro recibe `incomplete_target` y cuenta en `unscored`.
- `mae_delta_vs_naive_bbl` compara cada curva con la persistencia. En la curva reescalada, `mae_delta_vs_exp_bbl` aísla el efecto de cambiar el nivel. Cada campo queda en `null` cuando falta el par o la comparación no corresponde.

### ¿Cuánto podrían cambiar el resultado los meses que faltan?

Para la predicción p y la referencia n, el par da las cotas inferior y superior de MAE(p) − MAE(n) en bbl/mes. Si se conoce el total y, ambos extremos usan |p − y| − |n − y|. Si se desconoce, la desigualdad triangular inversa acota la diferencia por ±|p − n|. Los casos y = 0 e y ≥ máx(p,n) alcanzan los dos extremos. Se admite cualquier total no negativo para cada mes ausente, sin restricciones entre meses. Se suma cada extremo sobre los meses de calendario y se divide por H. Las cotas describen los posibles efectos de datos faltantes y carecen de probabilidad asignada.

Con seguimiento completo coinciden los extremos. Si la cota superior es negativa, el resultado favorece a la curva en esa emisión. Considera inconcluyentes las diferencias del orden del redondeo. El [control con marzo desconocido](../tests/test_dca_comparison.py) ilustra el valor de la comparación directa. Ambas curvas pueden ganar o perder frente a la persistencia. Aun así, el reescalado aumenta el error en más de 1 bbl/mes para cualquier total de marzo.

El código 0 indica que se pudieron calcular todos los errores. El 1 señala un informe guardado con fallos o pronósticos sin puntuar. El 2 indica un error de uso, entrada o almacenamiento. Compara las mismas series y emisiones e informa del denominador. Los horizontes solapados y la repetición de pozos introducen dependencia.

## Fundamento

Hyndman y Athanasopoulos, *Forecasting: Principles and Practice*, 3.ª ed., [sección 5.8](https://otexts.com/fpptr/accuracy.html) y [sección 5.10](https://otexts.com/fpptr/tscv.html), describen los errores y los orígenes móviles. [Hewamalage et al.](https://link.springer.com/article/10.1007/s10618-022-00894-5) estudian las filtraciones de información. Los [periodos de disponibilidad de ALFRED](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html) motivan la separación entre el periodo observado y la fecha en que se conoció una versión. Wellkit define el retraso, la puntuación con la última captura, el signo del error y el tratamiento de datos faltantes.
