# DCA-003 · Interrupciones y producción reciente

[English, ecuaciones y fuentes](dca-operations.md) · [Entorno y CSV](dca.es.md) · [Pruebas](../tests/test_dca_operations.py)

Desde una revisión de confianza, usa el Python de la wheel instalada según la [guía de preparación](dca.es.md). Elige nombres nuevos al repetir.

```sh
"$work/env/bin/python" -I tools/lab.py dca estudio03 control --operations --pilot --first 24 --horizon 6 --step 6
```

El control termina con **código 1**, 48 registros y seis pronósticos fallidos previstos. Usa cuatro series de 36 meses desde enero de 2022. La tasa constante y la exponencial sin ruido no deben generar rupturas. El escalón de 100 a 60 bbl/d desde julio de 2023 debe detectarse en diciembre. En la cuarta serie, mayo y junio de 2023 tienen volumen cero. Al recuperar 100 bbl/d, el reinicio pronostica 2.900 bbl en febrero de 2024. En los dos cortes fallan el ajuste completo, el ponderado y la media de pronósticos porque la historia incluye ceros.

Sustituye `--pilot` por `--input "$HOME/oil.csv"` para usar datos propios. Se requieren al menos doce meses de ajuste y un horizonte completo. Conserva los ceros medidos y rechaza los huecos. Inspecciona el informe privado en `${WELLKIT_LAB_HOME:-$HOME/.wellkit/lab}/estudio03/dca/control.json`. La huella del protocolo abarca los tres módulos del evaluador.

## A · Interrupciones y cambios de tendencia

- `naive` conserva la última tasa diaria calendario. `exp` ajusta todo el historial disponible.
- `restart` registra en `interruptions` el inicio de cada tramo de ceros y el siguiente mes positivo observado. Una fecha de retorno nula indica que el retorno aún no se observa. Exige al menos tres meses positivos consecutivos al final.
- `segment` busca una única ruptura en ese tramo positivo. Exige seis meses por lado y compara el ajuste único con el mejor par de ajustes exponenciales mediante el [criterio penalizado](dca-operations.md#a--what-can-be-inferred-from-the-prefix). Si elige dos, pronostica desde el segundo. `break_month` indica su inicio.

Una señal estadística no identifica la causa física. Contrasta por separado las horas de producción, días sin reporte y registros de intervención. El pronóstico solo usa volúmenes conocidos hasta el corte.

## B · Ponderación y combinación

- `weighted` ajusta volúmenes de meses naturales por mínimos cuadrados con semivida de doce meses. Un dato de hace un año pesa la mitad que el último.
- `blend` calcula para cada mes el promedio de los tres pronósticos exponenciales de historial completo, doce meses y seis meses. Si falla un componente, se abstiene.

Compara la cobertura del reinicio con el historial completo, la segmentación con el reinicio y las dos alternativas recientes con el historial completo. Mantén también la última tasa como referencia. Informa los cortes recuperados por separado. En cada serie exige dos pares válidos. Promedia sus MAE, divide la diferencia candidato menos referencia por el volumen medio del primer año cuando sea positivo y toma la mediana entre series. Cuenta victorias sin normalizar con resolución de 0,01 bbl/mes. Documenta exclusiones y el mayor deterioro. Para considerar un reemplazo general exige cobertura completa, mediana negativa, más victorias que derrotas y ninguna regresión por serie que supere esa resolución. Separa campos de pozos.
