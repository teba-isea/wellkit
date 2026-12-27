# Wellkit

[English](README.md) · **Español**

Biblioteca de Python para pronosticar producción, calcular propiedades de fluidos y estudiar yacimientos. Cada ejemplo declara sus supuestos y usa datos sintéticos.

**¿Operas pozos de crudo pesado con bombeo?** [Empieza aquí: de tu libro de datos a siete respuestas](https://github.com/teba-isea/wellkit/blob/main/docs/getting-started.es.md).

## De un libro de campo a preguntas sobre cada pozo

`wellkit[tables]` **todavía no está en PyPI**: la 0.9.0 publicada no tiene `tables` ni `field`. Instala desde una copia de este repositorio:

```sh
git clone https://github.com/teba-isea/wellkit
cd wellkit
python -m pip install ".[tables]"
```

```python
from datetime import date
from wellkit import field, tables

raw = tables.read_raw("field.xlsx", sheet="Pruebas", header_rows=3)
print(tables.match_columns(raw, "tests"))  # cómo se entendió cada encabezado; las dudas se listan, no se adivinan
tests = tables.clean(raw, "tests", columns={"Bruta (BPD)": "liquid_with_diluent_stb_day"},
                     constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"})
print(tests)                               # filas aceptadas, filas apartadas con su motivo, celdas cambiadas
today = date(2025, 1, 10)
print(field.rates_now(tests.rows, as_of=today, compute_missing_rates=True))     # petróleo hoy, intervalo del 80 %
print(field.rate_changes(tests.rows, as_of=today, compute_missing_rates=True))  # quién perdió petróleo y por qué
```

Cambia el archivo, la hoja, la fila de encabezados, la columna y las constantes por lo que diga tu libro. Cuando un encabezado, una fecha o un número pueden significar dos cosas, la biblioteca se detiene y nombra el argumento que lo resuelve. ¿Tienes una tabla de pandas con los nombres de columna estándar? Pásala directamente a `field`.

Consulta [cómo limpiar un libro](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/tables.md), [las seis preguntas](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/field.md) y [la guía paso a paso](https://github.com/teba-isea/wellkit/blob/main/docs/getting-started.es.md).

## Primer pronóstico: ¿cuánto petróleo podría producir este pozo el próximo mes?

Necesitas Python 3.11 o posterior.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install wellkit
```

En Windows PowerShell, activa el entorno con `.\.venv\Scripts\Activate.ps1`. Para geometría WGS84 instala `"wellkit[geodesy]"`. NumPy y SciPy son obligatorios; no se admite instalar Wellkit sin ellos. Wellkit los importa cuando un cálculo los necesita.

Guarda esto como `forecast.py` y ejecuta `python forecast.py`:

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.642),
    decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=653.236),
    decline.MonthlyVolume(month=date(2024, 5, 1), volume_bbl=326.088),
]
result = production.forecast_monthly(
    history, decline.Exponential(), as_of=date(2024, 5, 31), months=1
)
june = result.forecast[-1]
print(f"{june.volume_bbl:.2f} bbl; {june.rate_bbl_day:.2f} bbl/d al cierre")
```

```text
152.01 bbl; 3.47 bbl/d al cierre
```

**152,01 barriles** es el volumen total estimado para junio. **3,47 barriles por día** es la tasa al cierre de junio, no el promedio del mes.

Estos volúmenes sintéticos siguen una declinación exponencial. El modelo supone que la tasa cae en la misma proporción durante intervalos iguales. Falta el reporte de marzo, así que el calendario avanza sin añadir una observación. El ajuste usa datos hasta el 31 de mayo y la proyección comienza el 1 de junio. [Adapta `forecast.py` a tus datos mensuales de petróleo](docs/arps-monthly.md) en inglés.

`decline.compare_monthly_rate_curves` compara curvas Arps, Duong, SEPD y PLE ajustadas, en los mismos meses reservados. El ejemplo muestra el error de ajuste, los errores en los meses reservados y los fallos de ajuste, sin ordenar las curvas. [Ejemplo con datos sintéticos](https://github.com/teba-isea/wellkit/blob/main/examples/non_arps_rate_fits.py).

## Publicado y sin publicar

`pip install wellkit` instala la 0.9.0. Esta página y las demás de la rama `main` describen también trabajo
**sin publicar**: los módulos `changes`, `diluent_plan`, `field`, `finite_aquifer`, `forecast_range`,
`gas_deliverability`, `heavy_oil`, `last_test`, `outcome`, `pump_choice`, `pumped_test`, `quality`,
`relative_permeability`, `rods`, `survey`, `tables`, `viscosity` y `well_allocation`, los ajustes de tasa
Duong, SEPD y PLE, el ajuste de curvas tipo de Fetkovich y otras funciones y opciones nuevas. El
[registro de cambios](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md), en inglés, los lista
bajo Unreleased.

## Novedades de la 0.9.0

- Nuevo: `production.monthly_volumes_from_daily` suma volúmenes diarios por mes calendario y entrega al pronóstico solo los meses en los que se conocen todos los días. **Un día que falta nunca se estima.** [De volúmenes diarios a meses](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/production.md#daily-volumes-to-months), en inglés.
- `fluids.oil` responde para más petróleos: gravedad del gas hasta 1,7, gravedad del petróleo en tanque hasta 57 °API y Rsb hasta 2200 scf/STB. Los resultados de las entradas que la 0.8.0 aceptaba no cambian. **Con gravedad del gas por encima de 0,95 la presión de burbuja se desvía alrededor de un 20 %**, y los petróleos por debajo de 16,5 °API se rechazan. [Errores medidos](https://github.com/teba-isea/wellkit/blob/main/specs/pvt-oil-checked-state.md#measured-error), en inglés.
- ¿Vienes de la 0.8.0? [Lee lo que puede sorprenderte](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md#090), en inglés. Si vienes de la 0.7.0, lee también los [cambios incompatibles de la 0.8.0](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md#080).

## Estabilidad de la API

Todo lo que Wellkit exporta es estable, salvo lo que la política de estabilidad lista como **experimental**
(en prueba, sin validar contra mediciones, solo en `main`): los nombres estables reciben al menos una versión
menor de aviso de obsolescencia. Los métodos sin evidencia suficiente están en un paquete aparte,
[`wellkit-preview`](preview/README.md), que no está publicado.
Los cálculos experimentales son la excepción: están en Wellkit y todavía no cumplen la regla siguiente.

Una función entra en Wellkit junto con sus tipos de entrada y resultado. La promoción exige que la API esté lista y
que la evidencia corresponda al método. Usa la fuente original, una revisión
de unidades, casos límite y un caso resuelto publicado. Para una definición
simple basta un caso calculado a mano y una fuente o la indicación de que
Wellkit la define. Las correlaciones también requieren el rango de los datos
y el comportamiento fuera de él. Si el original es de pago, cita un ejemplo
resuelto publicado y dos reimpresiones independientes que coincidan, e indica
que el original no se leyó. Los métodos numéricos requieren medir el error
frente a una solución analítica o una tabla publicada. Solo las reglas propias
requieren datos de campo. Las opciones y los valores predeterminados
propios se evalúan por separado.

Consulta la [política de estabilidad de la API](docs/stability.md) en inglés.

Consulta la [referencia de Python](docs/python-api/README.md) y las
[operaciones JSON](docs/python-api/serialization.md#call-with-json-values).

Usa la [API de serialización](docs/python-api/serialization.md), en inglés, para guardar y recuperar entradas y resultados estables en JSON estricto.

## Por dónde seguir

- **Usar.** Parte de una pregunta en las [guías de ingeniería](docs/methods.md) en inglés o ejecuta el [ejemplo del flujo de pronóstico](examples/production_forecast.py) para ver los diagnósticos del ajuste y el detalle mensual.
- **Consultar.** La [referencia de la API de Python](docs/python-api/README.md), en inglés, cubre los módulos públicos, opciones de modelo, unidades y límites.
- **Mejorar.** Si una entrada confunde, falta una capacidad o el resultado sorprende, muestra un caso sintético pequeño. La [guía de contribución](CONTRIBUTING.md#from-a-use-case-to-a-library-change) explica cómo probar una idea antes de incorporarla a la API pública.
- **Verificar el wheel.** Consulta el [benchmark público y los resultados de evaluación](docs/benchmark.md).

## Contribuciones

Consulta la [guía de contribución](CONTRIBUTING.md) para conocer los requisitos y cómo añadir el visto bueno a los commits. Consulta el [código de conducta](CODE_OF_CONDUCT.md) y reporta vulnerabilidades según la [política de seguridad](SECURITY.md).

## Licencia

Wellkit se distribuye bajo la [licencia Apache 2.0](LICENSE).

Consulta el [balance de un tanque cerrado](examples/closed_tank.py) y el [catálogo de flujos](specs/catalog.toml).
