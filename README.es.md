# Wellkit

[English](README.md) · **Español**

Con Wellkit puedes usar Python para estimar cuánto petróleo producirá un pozo, comparar mapas y explorar el tránsito de fluido alrededor de un inyector o estudiar cómo cambia la presión de un yacimiento al extraer fluido. Para empezar, bastan los totales mensuales de petróleo de un pozo.

## Instala la biblioteca y ejecuta tu primer pronóstico

Necesitas Python 3.11 o posterior. Wellkit no requiere dependencias de ejecución.

Cuando Wellkit esté disponible en PyPI, instálalo en un entorno virtual y ejecuta el ejemplo sintético de Arps mensual.

```sh
python -m venv .venv
. .venv/bin/activate
pip install wellkit
curl -fsSLO https://raw.githubusercontent.com/teba-isea/wellkit/v0.3.1/examples/arps_monthly.py
python -I arps_monthly.py
```

En PowerShell, activa el entorno con `.\.venv\Scripts\Activate.ps1` y descarga el ejemplo con `curl.exe`.

En un proyecto con uv, instala con `uv add wellkit` y ejecuta el ejemplo descargado con `uv run python -I arps_monthly.py`.

Para instalar desde el repositorio público con la etiqueta fija `v0.3.1`, usa `pip install "git+https://github.com/teba-isea/wellkit.git@v0.3.1"`. Esta opción requiere Git.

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

## ¿Qué puedes hacer con Wellkit?

- **Pronosticar y comparar la producción.** El ejemplo anterior convierte los volúmenes mensuales de un pozo en barriles pronosticados y tasas al cierre. Para comparar ese pronóstico con otros pozos, elige el grupo y alinea sus registros mensuales.
- **Comparar mapas y explorar la inyección.** Dos grillas alineadas permiten ver dónde difieren los valores de los mapas. Para un inyector aislado, el caudal de inyección y las propiedades de la roca permiten estimar un tiempo de tránsito idealizado entre dos distancias al pozo.
- **Calcular propiedades de fluidos y explorar cambios de presión.** Estima la densidad de un gas a una presión y temperatura dadas con su factor de corrección y su masa molar. Un modelo separado de yacimiento cerrado estima presión y producción para una sola fase con almacenamiento y productividad fijos.

La [guía de recorridos](docs/methods.es.md) explica los datos y límites de cada cálculo. En tu propio script, puedes comparar el histórico de un pozo y su pronóstico con un grupo que elijas.

La [referencia de la API de Python](docs/python-api/README.md), en inglés, documenta los módulos, las operaciones y los resultados públicos.

## Contribuciones

Consulta la [guía de contribución](CONTRIBUTING.es.md) para conocer los requisitos y cómo añadir el visto bueno a los commits. Consulta el [código de conducta](CODE_OF_CONDUCT.md) y reporta vulnerabilidades según la [política de seguridad](SECURITY.md).

## Licencia

Wellkit se distribuye bajo la [licencia Apache 2.0](LICENSE).
