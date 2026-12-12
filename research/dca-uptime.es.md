# DCA-004 · ¿El tiempo en producción mejora el pronóstico mensual de petróleo?

[English](dca-uptime.md) · [Entorno](dca.es.md) · [Evaluador](../evaluation/dca_uptime.py) · [Controles independientes](../tests/test_dca_uptime.py)

Desde el repositorio de confianza, ejecuta el piloto con el wheel instalado y nombres locales nuevos.

```sh
"$work/env/bin/python" -I tools/lab.py dca study04 control --uptime --pilot --first 24 --step 6 --horizon 6
```

Espera código 1 y 32 registros en `study04/dca/control.json`. Las horas desconocidas impiden ambos ajustes pareados en dos cortes. La interrupción impide dos ajustes exponenciales con la historia completa. Verifica esos seis fallos. Para datos privados sustituye `--pilot` por `--input "$HOME/oil.csv"`. Usa esta cabecera exacta.

```csv
well,month,volume_bbl,on_stream_hours
A,2022-01-01,1550,372
A,2022-02-01,1400,
A,2022-03-01,0,0
```

Incluye meses calendario completos y consecutivos de petróleo en superficie (mínimo 30 filas por pozo con este comando). Deja vacías las horas desconocidas. Cero horas exige cero petróleo. Se rechazan duraciones fuera de [0, 24 × días del mes]. Audita días ausentes y cambios de hora antes de agregar. Separa las horas medidas de las aproximadas mediante días de producción. Conserva localmente versión de origen, derechos, selección, exclusiones e informes. El protocolo `wellkit-dca-uptime-v1` identifica ambos módulos del evaluador mediante su huella.

## Qué mide la comparación

Pronostica los seis volúmenes mensuales siguientes con información disponible al corte. Avanza seis meses y amplía la historia. Compara la última tasa diaria calendario (`naive`) y la [exponencial integrada](dca-protocol.md) de toda la historia (`exp`) con dos ajustes sobre las mismas fechas.

* Exige al menos tres meses con horas positivas conocidas. Conserva el tiempo calendario transcurrido entre observaciones. Un volumen cero con horas positivas sigue invalidando el ajuste. Para `matched` ajusta los volúmenes observados.
* Para `uptime`, define uᵢ = hᵢ/(24 dᵢ), con horas hᵢ y días calendario dᵢ. Ajusta la misma exponencial a Vᵢ/uᵢ por mínimos cuadrados sin ponderar los errores de volumen. Guarda los volúmenes futuros integrados Fⱼ en `full_uptime_bbl`. Evalúa solo Fⱼ × Σhᵢ/Σ(24 dᵢ) sobre los meses conocidos de los últimos doce meses calendario, incluidas las paradas medidas. Exige seis meses conocidos. La ventana anual y el mínimo de media ventana son decisiones experimentales fijas sin optimalidad demostrada.

A 100 bbl por día en producción y disponibilidad del 50 %, febrero de 2024 da 2.900 bbl a plena operación y 1.450 bbl esperados. Si la disponibilidad se duplica justo después de diciembre de 2023, el pronóstico de ese corte debe permanecer idéntico. El error firmado semestral pasa a −9.100 bbl.

[AutoDCA de Equinor](https://equinor.github.io/decline-curve-analysis/dca_report.html) distingue tiempo calendario y tiempo en producción. Aquí la declinación avanza en tiempo calendario. [Harmony](https://www.ihsenergy.ca/support/documentation_ca/Harmony_Enterprise/2023_3/content/html_files/ref_materials/general_concepts/uptime%20factor.htm) describe aplicar disponibilidad al pronóstico. Ninguna fuente valida este estimador. Véase también el [control de horas cero de Volve](https://github.com/Nhiento/volve-production-analytics/blob/ba9d11ea9ae57598b913d98f6dcf1473c194ffce/dbt/tests/assert_no_volume_with_zero_hours.sql). Se supone que los períodos activos representan el mes. Pocas horas amplifican el ruido y los faltantes pueden ser selectivos. La plena operación es un escenario sin interpretación causal.

## Decisión previa al ajuste

Empareja por pozo y corte. Informa cobertura, fallos, error firmado acumulado y diferencia de MAE mensual (uptime menos matched, luego frente a exp y naive por separado). Cuenta empates dentro de ±0,01 bbl/mes, muestra el peor deterioro, promedia dentro de cada pozo y por separado entre pozos completos con igual peso. Identifica los incompletos. Los cortes comparten historia. Para una sustitución universal el piloto exige pares completos, menor error medio por pozo y ningún deterioro por corte superior a 0,01 contra las tres referencias. La tolerancia carece de interpretación económica.
