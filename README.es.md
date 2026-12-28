# Wellkit

[English](https://github.com/teba-isea/wellkit/blob/main/README.md) · **Español**

Wellkit es una biblioteca de Python para ingenieros de petróleo. Convierte un Excel de pruebas de pozo en respuestas sobre cada pozo, y calcula pronósticos, propiedades de fluidos, bombas y yacimientos con métodos publicados. Cada método cita su fuente y declara sus límites.

## Qué responde

| Sobre tus pozos | Sobre un cálculo |
| --- | --- |
| ¿Cuánto produce hoy cada pozo, y con qué rango? | Curvas de declinación y pronósticos mensuales |
| ¿Qué pozos perdieron petróleo y por qué? | Propiedades de petróleo, gas y agua |
| ¿Qué pruebas debo revisar? | Bomba, varillas, tubería y afluencia |
| ¿Cuánto petróleo en los próximos meses? | Balance de materiales, acuíferos y curvas tipo |
| ¿Cuánto diluyente necesita cada pozo? | Mapas, patrones e inyección de agua |

## Instalación

Necesitas Python 3.11 o posterior.

```sh
python -m pip install "wellkit[tables]"
```

`[tables]` añade lo que Wellkit necesita para leer tus hojas de cálculo. No hace falta si solo usas los cálculos de la derecha.

**Las preguntas sobre tus pozos no están en la 0.9.0, la última versión publicada en PyPI.** Hasta que salga la próxima, [instálalas desde el repositorio](https://github.com/teba-isea/wellkit/blob/main/docs/status.md#install-the-next-release). Esa página, en inglés, también dice qué es experimental y qué se ha medido.

## Pregúntale desde Claude

Sin escribir Python: [conecta Wellkit con Claude](https://github.com/teba-isea/wellkit/blob/main/docs/ask-from-claude.md) (en inglés) y pregunta por tu Excel con tus palabras, también en español. Tus datos llegan entonces a la empresa que opera el modelo.

## Pruébalo en Python

Descarga el Excel inventado [field.xlsx](https://github.com/teba-isea/wellkit/blob/main/examples/field.xlsx) y ejecuta esto en la misma carpeta:

```python
from datetime import date
from wellkit import field, tables

raw = tables.read_raw("field.xlsx", sheet="Pruebas", header_rows=3)
pruebas = tables.clean(raw, "tests", columns={"Bruta (BPD)": "liquid_with_diluent_stb_day"},
                       constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"})
cambios = field.rate_changes(pruebas.rows, as_of=date(2025, 1, 10), compute_missing_rates=True)
for fila in cambios.rows.head(3).to_dicts():
    print(f"{fila['well']}: {fila['change_stb_day']:+.0f} bbl/d de petróleo, sobre todo por {fila['main_cause']}")
```

```text
X-03: -120 bbl/d de petróleo, sobre todo por efficiency
X-02: -88 bbl/d de petróleo, sobre todo por efficiency
X-01: -72 bbl/d de petróleo, sobre todo por efficiency
```

`efficiency` es la eficiencia de la bomba: entrega menos a la misma velocidad.

Wellkit no adivina. Si un encabezado, una fecha o un número puede significar dos cosas, se detiene y dice qué argumento lo resuelve. Si un pozo no tiene respuesta, su fila explica por qué.

**Siguiente paso:** la [guía de inicio](https://github.com/teba-isea/wellkit/blob/main/docs/getting-started.md) va paso a paso desde este Excel hasta lo que produce hoy cada pozo. Está en inglés, como el resto de la documentación.

## Encuentra lo que necesitas

- [Documentación](https://github.com/teba-isea/wellkit/blob/main/docs/index.md): guías, referencia y cuánto confiar en cada parte
- [Las preguntas sobre el campo, una por una](https://github.com/teba-isea/wellkit/blob/main/docs/field-questions.md)
- [Pronosticar un pozo con sus volúmenes mensuales](https://github.com/teba-isea/wellkit/blob/main/docs/arps-monthly.md)
- [Todos los módulos](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/README.md), con unidades y límites
- [Ejemplos ejecutables](https://github.com/teba-isea/wellkit/blob/main/examples)

## Antes de confiar en un número

Cada respuesta es un cálculo hecho con tus datos. **Que un nombre sea estable no garantiza que el número sea exacto**, y las preguntas sobre todo el campo siguen siendo experimentales. La [página de estado](https://github.com/teba-isea/wellkit/blob/main/docs/status.md) dice contra qué se comprobó cada cálculo.

## Contribuir

¿Una entrada confusa o un resultado inesperado? [Abre un issue](https://github.com/teba-isea/wellkit/issues) con un caso pequeño e inventado. La [guía de contribución](https://github.com/teba-isea/wellkit/blob/main/CONTRIBUTING.md) explica cómo entra un cambio. Consulta también el [código de conducta](https://github.com/teba-isea/wellkit/blob/main/CODE_OF_CONDUCT.md), la [política de seguridad](https://github.com/teba-isea/wellkit/blob/main/SECURITY.md) y el [registro de cambios](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md).

Wellkit se distribuye bajo la [licencia Apache 2.0](https://github.com/teba-isea/wellkit/blob/main/LICENSE).
