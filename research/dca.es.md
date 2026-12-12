# Evaluar pronósticos mensuales de petróleo

[English](dca.md) · [Protocolo y fuentes](dca-protocol.md)

Para un nuevo estudio, [define qué necesita pronosticar el ingeniero](production-forecasting.es.md). Este piloto evalúa la producción mensual efectiva de petróleo. El potencial del pozo requiere una referencia independiente bajo condiciones operativas especificadas.

Usa una revisión de confianza para el evaluador y ejecuta su script con el Python de la instalación estudiada. Desde la raíz del proyecto, construye una wheel y reproduce el piloto sintético.

```sh
work=$(mktemp -d)
uv venv --python 3.11 "$work/env"
uv build --wheel --out-dir "$work/dist"
uv pip install --python "$work/env/bin/python" "$work"/dist/*.whl
"$work/env/bin/python" -I tools/lab.py dca study01 control --pilot
```

Se esperan 3 series, 24 registros y 0 fallos de pronóstico. En el último registro el selector elige la hiperbólica. Tras una caída abrupta, su error absoluto medio (MAE) sube a unos 366,81 bbl por mes, frente a 272,64 de la exponencial. Una ejecución correcta puede refutar la hipótesis.

Si hay retrasos, revisiones o meses ausentes, usa la
[comparación por fecha de emisión](dca-comparison.es.md). Conserva cada
emisión solicitada y distingue los pronósticos sin puntuar de los ajustes fallidos.

## Usar observaciones propias con el protocolo predeterminado

Prepara un CSV UTF-8 con cabecera exacta `well,month,volume_bbl`. Cada fila contiene un seudónimo estable, el inicio de mes en formato `2022-01-01` y el volumen mensual completo de petróleo en barriles de superficie. Convierte las tasas a volúmenes medidos antes de importar. Se conservan los ceros registrados. Un hueco, duplicado, valor negativo o no finito, o una serie demasiado corta invalida el conjunto. Verifica antes la calidad, los retrasos de reporte y la cobertura de cada mes. Separa los estudios de pozos y campos.

```sh
"$work/env/bin/python" -I tools/lab.py dca study01 observed --input "$HOME/oil.csv" --first 18 --horizon 6 --step 6
```

Los valores predeterminados exigen al menos 24 meses consecutivos por serie. Cada repetición requiere un nombre nuevo. El código 0 indica que se puntuaron todos los pronósticos, 1 indica que el informe guardado incluye fallos y 2 indica un error de uso o de entrada. Los errores de software inesperados muestran la traza.

## Leer el informe local

Abre `${WELLKIT_LAB_HOME:-$HOME/.wellkit/lab}/study01/dca/control.json`. Cada registro identifica serie, corte, política y modelo ajustado. El primer elemento de cada vector corresponde al mes siguiente al corte. Compara políticas para la misma serie y corte. Revisa los fallos y el diagnóstico del ajuste antes de ordenar los resultados. Un `bias_bbl` positivo indica sobreestimación acumulada en el horizonte.

Ante `fit_failed`, consulta `error_code` antes de cambiar de ventana o modelo.
Por ejemplo, `measured_zero` identifica un cero medido en el historial seleccionado.
Su causa requiere evidencia independiente. Si falla una comparación interna,
`validation_error_codes` indica los motivos por política. En DCA-005 aparecen
en el bloque de validación correspondiente. En DCA-003, `component_error_codes`
identifica las ventanas fallidas de la mezcla. El campo `reason` explica la decisión
del selector. Si el respaldo funciona, conserva su propio modelo y puntuación.
[Códigos de rechazo mensual](../docs/python-api/decline.md#monthly-rejection-codes)

Los informes anteriores pueden omitir estos campos. Si el código falta o es
nulo, la causa queda sin determinar. Conserva el registro fallido con sus
métricas nulas al calcular la cobertura.

El informe contiene identificadores y mediciones. El comando general de exportación de Lab excluye los registros DCA. Conserva localmente entradas, diseño, derechos, fecha de extracción, huella de la wheel y entorno bloqueado. Reproduce el resultado seleccionado con un protocolo aprobado antes de compartir evidencia anonimizada. Si cambian entradas, evaluador o cortes, vuelve a medir la referencia.

[Comparar ventanas de ajuste al mismo corte (DCA-002)](dca-windows.es.md)

[Evaluar interrupciones, segmentación y producción reciente (DCA-003)](dca-operations.es.md)

[Evaluar tiempo en producción y petróleo mensual (DCA-004)](dca-uptime.es.md)

[Evaluar selección y abstención (DCA-005)](dca-selection.es.md)

[Comparar flujo radial cerrado e infinito (DCA-007)](dca-boundary.es.md)

[Separar cambios de presión y efectos de frontera (DCA-008)](dca-superposition.es.md)
