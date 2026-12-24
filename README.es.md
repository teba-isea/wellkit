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

`decline.compare_monthly_rate_curves` compara curvas exponenciales, armónicas, hiperbólicas y de Duong en los mismos meses reservados; su candidato Duong es experimental. El ejemplo muestra el error de ajuste, los errores en los meses reservados y los fallos de ajuste, sin ordenar las curvas. [Ejemplo con datos sintéticos](examples/compare_rate_curves.py).

## Novedades de la 0.7.0

- Ya son estables y se pueden llamar con `wellkit.call`: propiedades de fluidos, pozos y acuíferos, mapas, patrones y líneas de flujo, ajustes de tasa mensuales y por intervalos con b libre, relaciones entre fases y pronósticos multifásicos.
- ¿Vienes de la 0.6.0? Los nombres estables siguen funcionando. Si usabas `fluids`, `reservoir`, `spatial`, `sweep`, `patterns` o `FreeB`, lee [cómo migrar desde la 0.6.0](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md#070), en inglés: cambiaron nombres y algunas respuestas son distintas.
- Los pronósticos para historiales que no se pueden ajustar tienen límites medidos. Un estudio de Wellkit Lab sobre arrendamientos petroleros de Texas (datos y código no públicos) encontró que la política de respaldo pronosticó un 12 % por debajo de la producción reportada a seis meses y un 14 % por debajo a doce. El valor predeterminado ajusta ahora la tasa inicial a la escala de cada pozo. En una prueba sellada con otros 26.855 arrendamientos petroleros de Texas, a seis meses, bajó el error mediano por arrendamiento del 36,4 % al 31,8 %, y siguió pronosticando un 8 % de menos. Por debajo de 1 bbl/d el error mediano fue del 74,9 %, y para plazos más largos solo hay evidencia exploratoria. [Qué pronóstico usar y dónde es débil](docs/production-methods.md#which-monthly-forecast-to-use), en inglés.

## Estabilidad de la API

| Nivel del módulo | Módulos | Compatibilidad |
| --- | --- | --- |
| Estable | `production`, `decline`, `typewell`, `series`, `sweep`, `patterns`, `spatial`, `fluids`, `diagnostics`, `well`, `pcp`, `diluent`, `multiphase`, `ratio_fit`, `waterflood`, `reservoir`, `tubing` | Los nombres estables reciben al menos una versión menor de aviso de obsolescencia. La política enumera las excepciones experimentales. |
| Experimental | `production_clock`, `statistical_decline`, `statistical_batch`, `connectivity` | Contiene nombres estables y experimentales. Las exportaciones experimentales pueden cambiar en cualquier versión menor. El primer acceso a una de ellas emite un aviso por módulo y por proceso de Python. |

[Las propiedades del petróleo negro](docs/python-api/fluids.md#oil),
[el gas a partir de su composición](docs/python-api/fluids.md#gas_from_composition),
[la viscosidad de una mezcla binaria de gases](docs/python-api/fluids.md#binary_gas_viscosity),
[las propiedades del agua](docs/python-api/fluids.md#water),
[el gas seco a partir de su gravedad específica](docs/python-api/fluids.md#gas_from_gravity),
[el factor volumétrico del gas a partir de Z](docs/python-api/fluids.md#gas_volume_factor_from_z) y
[la viscosidad de salmuera de Kestin](docs/python-api/fluids.md#water-correlations)
son exportaciones estables de `fluids`, disponibles mediante `wellkit.call`.

Una función puede pasar a estable junto con sus tipos de entrada y resultado
dentro de un módulo experimental. La promoción exige que la API esté lista y
que la evidencia corresponda al método. Usa la fuente original, una revisión
de unidades, casos límite y un caso resuelto publicado. Para una definición
simple basta un caso calculado a mano y una fuente o la indicación de que
Wellkit la define. Las correlaciones también requieren el rango de los datos
y el comportamiento fuera de él. Si el original es de pago, cita un ejemplo
resuelto publicado y dos reimpresiones independientes que coincidan, e indica
que el original no se leyó. Los métodos numéricos requieren medir el error
frente a una solución analítica o una tabla publicada. Solo las reglas propias
requieren datos de campo. Marca las opciones y los valores predeterminados
propios por separado.

Consulta la [política de estabilidad de la API](docs/stability.md) en inglés.

Los nombres estables de los módulos experimentales incluyen los pronósticos
por fase mensuales y continuos, el corte de agua, los ajustes de relaciones y su
comparación, el historial mensual y por intervalos, la comparación estadística de
una curva con datos, la respuesta radial y de acuíferos, el influjo de agua, los pronósticos y
ajustes de presión y la productividad de pozos verticales centrados en
rectángulos y en discos, y de fracturas de ancho completo entre dos bloques.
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
