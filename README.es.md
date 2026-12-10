# Petro Methods

[English](README.md) · **Español**

Petro Methods es una biblioteca de Python para pronosticar la producción de petróleo. Con los volúmenes mensuales de un pozo en barriles puedes estimar cuánto producirá el mes siguiente. También puedes comparar la producción de varios pozos, trabajar con mapas y calcular propiedades de los fluidos.

## Instala la biblioteca y ejecuta tu primer pronóstico

Necesitas Python 3.11 o posterior, Git y acceso a este repositorio privado. Antes de clonar, configura tu gestor de credenciales de Git para HTTPS. Evita incluir credenciales en la URL. El paquete base no requiere dependencias de ejecución.

Abre una terminal POSIX en un directorio vacío. Estos comandos instalan la versión `0.2.0` desde la etiqueta fija `v0.2.0` en un entorno virtual. Copian el ejemplo a tu proyecto para que importe el paquete instalado.

```sh
mkdir mi-pronostico
cd mi-pronostico
python -m venv .venv
. .venv/bin/activate
git clone https://github.com/teba-isea/petro-methods.git petro-methods-src
git -C petro-methods-src checkout --detach v0.2.0
python -m pip install --no-deps ./petro-methods-src
cp petro-methods-src/examples/arps_monthly.py ./arps_monthly.py
python -I arps_monthly.py
```

Probamos los comandos anteriores en Linux. La siguiente variante para PowerShell está pendiente de prueba. Usa `.\.venv\Scripts\Activate.ps1` para activar el entorno y `Copy-Item petro-methods-src/examples/arps_monthly.py arps_monthly.py` para copiar el ejemplo.

## Cómo leer el resultado

El ejemplo usa el **modelo exponencial de Arps**. En este modelo, la tasa de producción de un pozo disminuye en la misma proporción durante intervalos de igual duración. La *tasa* indica a qué ritmo sale el petróleo y se mide en barriles por día (`bbl/d`). El *volumen* es la cantidad producida durante un intervalo y se mide en barriles (`bbl`).

El [script de ejemplo](examples/arps_monthly.py) parte de tres volúmenes mensuales sintéticos de 2024. La fecha de cada observación es el primer día del mes. Febrero tiene 29 días. Falta el dato de marzo, así que el ajuste omite su volumen y conserva el tiempo transcurrido.

| Mes | Petróleo producido (bbl, redondeado) |
| --- | ---: |
| Febrero | 2677,642 |
| Abril | 653,236 |
| Mayo | 326,088 |

`decline.fit_monthly` con `decline.Exponential()` busca la curva que mejor reproduce los volúmenes mensuales. La tasa ajustada comienza en 128 bbl/d el 1 de febrero y se reduce a la mitad cada 29 días. `decline.forecast` parte del cierre del 31 de mayo y suma la producción de los 30 días de junio. Las tres últimas líneas muestran ambas fechas.

```text
month_end,volume_bbl,cumulative_bbl,rate_bbl_day
2024-05-31,0.000000000000,0.000000000000,7.098854316124
2024-06-30,152.008832372833,152.008832372833,3.465595916833
```

El acumulado del pronóstico parte de cero al cierre de mayo. Junio es el primer mes pronosticado, así que sus **152,01 barriles** son también el volumen acumulado. Al dividir ese volumen entre 30 días se obtiene una tasa media de unos 5,07 bbl/d. Al cierre del 30 de junio la tasa ha bajado a **3,47 bbl/d**.

Para evaluar el pronóstico de un pozo real, compáralo con la producción medida. Para [pronosticar con tus datos](docs/arps-monthly.es.md), usa al menos tres meses completos con volúmenes positivos en la ventana de ajuste. Los meses no reportados quedan como huecos. Un cero medido en la ventana impide este ajuste.

## Otros métodos

La guía de [métodos por tarea](docs/methods.es.md) explica qué datos necesita cada cálculo y qué devuelve. La [referencia de la API de Python](docs/python-api/README.md), en inglés, documenta cada módulo, operación y resultado públicos. Las referencias técnicas de la tabla están en español.

| Para trabajar con… | Empieza por aquí |
| --- | --- |
| Pronósticos de producción | [Arps mensual](specs/arps-monthly.md) |
| Producción de varios pozos | [Percentiles mensuales](specs/typewell-statistics.md) |
| Mapas con grillas coincidentes | [Resta celda a celda](specs/grid-subtract-aligned.md) |
| Ubicaciones de grupos de pozos | [Áreas y distancias a partir de coordenadas proyectadas](specs/pattern-geometry.md) |
| Registros de producción con fechas | [Períodos de calendario y tasas medias](specs/series-calendar.md) |
| Presión y producción del yacimiento | [Balance de materiales de un yacimiento cerrado monofásico](specs/pvt-pss-material-balance.md) |
