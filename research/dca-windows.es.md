# DCA-002 · ¿Cuánto historial conviene usar?

[English y referencias](dca-windows.md) · [Preparación y CSV](dca.es.md) · [Evaluador](../evaluation/dca.py)

Usa una misma wheel y una revisión de confianza del laboratorio para toda la comparación. Tras [preparar el entorno](dca.es.md), ejecuta primero el control sintético. Usa nombres nuevos en cada repetición.

```sh
"$work/env/bin/python" -I tools/lab.py dca study02 control --windows --pilot
"$work/env/bin/python" -I tools/lab.py dca study02 observado --windows --input "$HOME/oil.csv"
```

El control produce 45 registros de tres series, tres cortes y cinco estrategias. Revisa `${WELLKIT_LAB_HOME:-$HOME/.wellkit/lab}/study02/dca/control.json`. El protocolo se llama `wellkit-dca-windows-v1`. Omite `--windows` para repetir [DCA-001](dca-protocol.md).

## Diseño

Mantén fijos el [ajuste exponencial integrado](../specs/arps-monthly.md), los límites, las fechas objetivo y la métrica. En cada corte n, pronostica H meses completos. Para 36 meses consecutivos, los valores predeterminados dan H = 6 y cortes en los meses 18, 24 y 30. El primer corte exige al menos H + 12 meses conocidos y otros H para evaluar.

- `naive` conserva la última tasa diaria calendario como referencia.
- `exp`, `exp12` y `exp6` usan todo el historial, los últimos doce meses y los últimos seis. Las dos ventanas fijas corresponden a la calibración inicial y al horizonte del piloto.
- `select_window` ajusta las tres reglas hasta n−H y compara el error absoluto medio (MAE) en los últimos H meses conocidos. Reajusta la ganadora hasta n. En empate exacto prefiere historial completo, doce y seis meses, en ese orden. Con n = 18 y H = 6, el historial completo y la ventana de doce meses coinciden durante la validación interna y difieren al reajustar. Si falta alguna puntuación interna, se abstiene.

Revisa `fit_start`, `train_months`, `validation_mae_bbl`, `status` y los vectores mensuales. El ajuste exponencial rechaza ceros medidos en la ventana de entrenamiento. Un cero en el horizonte de prueba cuenta para el error. Incluye los fallos en la cobertura. Compara sobre los mismos meses. Si usas los resultados externos para elegir una estrategia, necesitas otra muestra para confirmarla.

## Controles y decisión del piloto

Entre enero de 2022 y diciembre de 2024 se simulan una tasa constante de 100 bbl/d, la exponencial de DCA-001 y un escalón de 100 a 60 bbl/d desde julio de 2023. En junio de 2023 las cinco estrategias sobreestiman el semestre del escalón en 40 × 184 = 7.360 bbl. En diciembre la ventana corta ya observa seis meses a 60 bbl/d. El selector aún desempata a favor del historial completo porque validó proyecciones ajustadas antes del cambio.

En el panel de 36 meses promedia los tres MAE por serie y estrategia. Resta la referencia al candidato y divide la diferencia por el volumen medio mensual del primer año de cada serie. Resume con la mediana de esas diferencias normalizadas. Excluye denominadores nulos de la mediana. Cuenta victorias, empates y derrotas sin normalizar, con resolución aritmética de 0,01 bbl/mes. Declara cuántas series carecen de los tres pares válidos.

Para considerar el reemplazo general se exige mediana negativa, más victorias que derrotas, cobertura completa y ninguna regresión por serie superior a esa resolución. Es una regla conservadora del piloto sin interpretación económica. Mantén separados pozos y campos, documenta las exclusiones y evita contar cortes correlacionados como réplicas independientes. Consulta las [fuentes y límites de transferencia](dca-windows.md#sources-and-implementation-choices).
