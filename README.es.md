# Wellkit

[English](README.md) · **Español**

Biblioteca de Python para pronosticar producción, calcular propiedades de fluidos y estudiar yacimientos. Cada ejemplo declara sus supuestos y usa datos sintéticos.

## Primer pronóstico: ¿cuánto petróleo podría producir este pozo el próximo mes?

Necesitas Python 3.11 o posterior. Desde la raíz de este repositorio instala la versión en desarrollo.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
```

En Windows PowerShell, activa el entorno con `.\.venv\Scripts\Activate.ps1`. Para geometría WGS84 usa `python -m pip install ".[geodesy]"`. La última publicación en PyPI puede tener una API anterior.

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

Los datos son sintéticos y siguen una declinación exponencial. Elegimos ese modelo de forma explícita: supone que la tasa cae en la misma proporción durante intervalos iguales. En marzo falta el dato; eso no equivale a cero. El ajuste usa datos anteriores al 1 de junio; el pronóstico arranca después del 31 de mayo. Con datos propios, [revisa qué admite el ajuste](docs/arps-monthly.es.md) antes de elegir un modelo.

## Por dónde seguir

- **Usar.** Parte de una pregunta en las [guías de ingeniería](docs/methods.es.md) o ejecuta el [ejemplo completo de pronóstico](examples/arps_monthly.py) para ver los diagnósticos del ajuste y el detalle mensual.
- **Consultar.** La [referencia de la API de Python](docs/python-api/README.md), en inglés, cubre los módulos públicos, opciones de modelo, unidades y límites.
- **Mejorar.** Si una entrada confunde, falta una capacidad o el resultado sorprende, muestra un caso sintético pequeño. La [guía de contribución](CONTRIBUTING.es.md#de-un-caso-de-uso-a-una-mejora-de-la-biblioteca) explica cómo probar una idea antes de incorporarla a la API pública.

## Contribuciones

Consulta la [guía de contribución](CONTRIBUTING.es.md) para conocer los requisitos y cómo añadir el visto bueno a los commits. Consulta el [código de conducta](CODE_OF_CONDUCT.md) y reporta vulnerabilidades según la [política de seguridad](SECURITY.md).

## Licencia

Wellkit se distribuye bajo la [licencia Apache 2.0](LICENSE).

Para comparar dos versiones, sigue la [guía de Wellkit Lab](research/README.es.md). Consulta el [balance de un tanque cerrado](examples/closed_tank.py) y el [catálogo de flujos](specs/catalog.toml).
