# Wellkit

[English](README.md) · **Español**

Biblioteca de Python para pronosticar producción, calcular propiedades de fluidos y estudiar yacimientos. Cada ejemplo declara sus supuestos y usa datos sintéticos.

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

`decline.compare_monthly_rate_curves` compara curvas exponenciales, armónicas e hiperbólicas en los mismos meses reservados; el ajuste de Duong está en el paquete aparte `wellkit-preview`. El ejemplo muestra el error de ajuste, los errores en los meses reservados y los fallos de ajuste, sin ordenar las curvas. [Ejemplo con datos sintéticos](examples/compare_rate_curves.py).

## Novedades de la 0.9.0

- Nuevo: `production.monthly_volumes_from_daily` suma volúmenes diarios por mes calendario y entrega al pronóstico solo los meses en los que se conocen todos los días. **Un día que falta nunca se estima.** [De volúmenes diarios a meses](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/production.md#daily-volumes-to-months), en inglés.
- `fluids.oil` responde para más petróleos: gravedad del gas hasta 1,7, gravedad del petróleo en tanque hasta 57 °API y Rsb hasta 2200 scf/STB. Los resultados de las entradas que la 0.8.0 aceptaba no cambian. **Con gravedad del gas por encima de 0,95 la presión de burbuja se desvía alrededor de un 20 %**, y los petróleos por debajo de 16,5 °API se rechazan. [Errores medidos](https://github.com/teba-isea/wellkit/blob/main/specs/pvt-oil-checked-state.md#measured-error), en inglés.
- ¿Vienes de la 0.8.0? [Lee lo que puede sorprenderte](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md#090), en inglés. Si vienes de la 0.7.0, lee también los [cambios incompatibles de la 0.8.0](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md#080).

## Estabilidad de la API

Todo lo que Wellkit exporta es estable: los nombres reciben al menos una versión menor de aviso
de obsolescencia. Los métodos sin evidencia suficiente están en un paquete aparte,
[`wellkit-preview`](preview/README.md), que no está publicado.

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
