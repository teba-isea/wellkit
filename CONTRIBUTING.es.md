# Cómo contribuir a Wellkit

[English](CONTRIBUTING.md) · **Español**

Wellkit es una biblioteca de Python con métodos de ingeniería de petróleo construidos solo a partir de fuentes públicas. Cada método tiene un contrato escrito, casos sintéticos y pruebas. Esta guía explica cómo proponer un cambio que encaje en ese modelo. Al participar, aceptas seguir el [código de conducta](CODE_OF_CONDUCT.md) (en inglés). Para informar de un problema de seguridad, sigue la [política de seguridad](SECURITY.md) (en inglés), no abras un issue público.

## Qué puedes aportar

- Informes de errores con una entrada sintética pequeña, el resultado obtenido y el resultado esperado.
- Correcciones de métodos existentes, con una prueba que falle antes de la corrección.
- Métodos nuevos o ampliaciones del dominio de un método, según la regla de especificación previa descrita más abajo.
- Correcciones y aclaraciones en las guías, la referencia de la API y las especificaciones.

Para un método nuevo o un cambio grande, abre primero un issue. Indica el método y la fuente pública que piensas usar.

## De un caso de uso a una mejora de la biblioteca

Empieza por lo que un desarrollador intenta hacer. Describe en el issue o PR qué datos tiene, qué resultado espera y dónde se atasca hoy. Usa un caso sintético pequeño. Si una guía o un ejemplo basta para resolverlo, cambia eso primero.

- **Ejemplo:** usa la API documentada para resolver una tarea. Pon el script ejecutable en `examples/` y comprueba que funciona con una wheel instalada.
- **Experimento:** prueba una capacidad que Wellkit todavía no ofrece. Si vale la pena revisarla en público, deja un prototipo ejecutable en `research/studies/` con la pregunta, entradas sintéticas, comando, hallazgos y límites. Queda fuera de `src/wellkit/` y del paquete distribuido. No tiene garantía de compatibilidad. No incluyas material que no puedas publicar.
- **Método público:** resuelve un caso de uso demostrado con un contrato en el que el consumidor pueda confiar. Antes de incorporar un prototipo, muestra cómo se usaría, declara unidades y supuestos y verifica tanto los resultados esperados como los rechazos. Sigue la sección de especificación y pide revisión a alguien distinto del autor antes de integrar el cambio.

Cuando corrijas un comportamiento confuso en una API publicada, añade una prueba de regresión que use el import documentado y explica qué cambia para quien la usa. Deja los experimentos fuera de las instrucciones de instalación hasta que se conviertan en métodos soportados.

## Prepara el entorno y ejecuta las pruebas

Necesitas [uv](https://docs.astral.sh/uv/) y Git. Si no tienes Python, uv instala una versión adecuada (3.11 o posterior). Haz un fork del repositorio en GitHub, clona tu fork y trabaja en una rama. Desde la raíz del repositorio:

```sh
uv sync --locked
uv run pytest
```

`uv sync --locked` crea `.venv` a partir de `uv.lock` e instala Wellkit en modo editable con las herramientas de desarrollo. `uv run pytest` ejecuta todas las pruebas. Para ejecutar un solo archivo, pasa su ruta:

```sh
uv run pytest tests/test_sepd.py
```

La integración continua construye una wheel, la instala en un entorno limpio fuera del checkout y ejecuta las mismas pruebas en Ubuntu y macOS con Python 3.11 y 3.14. Declara las bibliotecas necesarias en `pyproject.toml`, justifica su beneficio científico o de mantenimiento y actualiza `uv.lock`. Separa las herramientas exclusivas de investigación o pruebas de los requisitos de ejecución.

## Primero la especificación

Cada método nuevo o modificado llega con cuatro elementos en el mismo pull request.

1. **Una especificación en [`specs/`](specs/index.md).** Parte de [`specs/template.md`](specs/template.md). Define entradas, unidades, reglas, salidas y rechazos. Cita una fuente pública y verificable para cada fórmula: un DOI, un artículo público, una tesis o un libro de texto con edición y página. Registra cualquier decisión que la fuente no tome. Añade una fila a [`specs/index.md`](specs/index.md).
2. **Casos sintéticos en [`specs/cases/`](specs/cases/).** Un archivo JSON autocontenido con entradas explícitas y resultados esperados o códigos de rechazo. Cubre casos nominales, límites y rechazos. Calcula los números esperados con un oráculo independiente, como una forma cerrada, una serie o aritmética `Decimal` de alta precisión. Nunca los tomes del código que se prueba. [`specs/cases/sepd.json`](specs/cases/sepd.json) nombra su oráculo dentro del archivo.
3. **Pruebas que reproduzcan los números de la especificación.** Añade `tests/test_<nombre>.py`. Carga el JSON desde `specs/cases/` y compara con la tolerancia que declara la especificación. Prueba también la validación y los límites documentados.
4. **Una ruta por la API pública.** Expón el método desde el módulo público correspondiente y documéntalo en la página correspondiente de [`docs/python-api/`](docs/python-api/README.md). El código bajo `wellkit._kernels` es privado. [`tests/test_api_coverage.py`](tests/test_api_coverage.py) falla si una función del núcleo no tiene ruta pública y no figura en `INTERNAL`. Registra el flujo, ejemplo y contratos vigentes en [el catálogo](specs/catalog.toml). Declara los contratos reemplazados en `superseded`.

Sigue las convenciones de la [referencia de la API de Python](docs/python-api/README.md) (en inglés). Las entradas son valores simples de Python y los resultados son registros inmutables. Las unidades van en los nombres. Un argumento que cambia el significado de un resultado no tiene valor por defecto. Todo rechazo lanza `wellkit.WellkitError`.

## Qué no aceptamos

- Datos reales de campo o cualquier dato que no tengas libertad de publicar. Los casos y ejemplos usan solo datos sintéticos.
- Fórmulas, coeficientes o tablas de fuentes que otras personas no puedan citar ni comprobar, como informes internos, software propietario o correspondencia privada.
- Copias literales extensas de textos, tablas o figuras con derechos de autor. Cita la fuente y describe el método con tus propias palabras. Reescribir una fórmula en una especificación está bien.
- Código copiado de proyectos con licencias incompatibles con Apache-2.0.

## Idiomas de la documentación

El README, las guías de [`docs/`](docs/methods.es.md) y esta guía existen en inglés (`.md`) y en español (`.es.md`). Si cambias una versión, cambia la otra en el mismo pull request, con el selector de idioma al principio de cada una. Las especificaciones están en español y la referencia de la API en [`docs/python-api/`](docs/python-api/README.md) está en inglés. Edítalas en su idioma actual. Si no puedes escribir en uno de los dos idiomas, dilo en el pull request y pide ayuda.

## Ramas y versiones

`main` es la única rama permanente de desarrollo. Parte de la última revisión de `main` para cada cambio, abre un pull request hacia ella y elimina la rama de trabajo después de la integración. Nombra las ramas nuevas según su propósito, por ejemplo `feat/pvt-gas-density`, `fix/decline-zero-rate`, `docs/forecast-examples` o `exp/pvt-correlation-range`. Las ramas existentes pueden conservar su nombre.

Para un experimento, registra la pregunta y la conclusión antes de cerrar la rama. Si otras personas necesitan reproducirlo, incluye el prototipo y las entradas sintéticas en `research/studies/`. Para incorporar un método o cambiar resultados numéricos, reúne en el mismo PR la evidencia indicada en [Primero la especificación](#primero-la-especificación). Antes de integrarlo, pide una revisión a alguien distinto del autor que pueda comprobar la fórmula, las unidades, el dominio y los resultados esperados. Registra su aprobación en el PR.

La protección de `main` exige un pull request, las cuatro verificaciones de la matriz de CI, el DCO y la resolución de las conversaciones de revisión, también para administradores. GitHub bloquea los envíos forzados y la eliminación de `main`.

Para publicar una versión, etiqueta el commit revisado con `vX.Y.Z` según la versión de `pyproject.toml`. Registra los cambios de resultados numéricos en [CHANGELOG.md](CHANGELOG.md) e identifica el método y las entradas afectadas. Si el proyecto se compromete a mantener una serie anterior, crea una rama como `maint/0.3.x` desde la última etiqueta de esa serie, amplía el CI para cubrirla y aplica las correcciones pertinentes a ambas líneas de desarrollo.

Mantén las campañas y las descargas fuera de Git. [Wellkit Lab](research/README.es.md) permite comparar dos instalaciones y exportar únicamente la evidencia seleccionada.

## Pull requests

- Un cambio por pull request. Separa refactorizaciones, cambios de formato y métodos nuevos en pull requests distintos.
- Título con la forma `type(scope): subject`, en inglés, por ejemplo `fix(api): preserve exact results and validate public inputs` o `docs(decline): align monthly forecast contract with Wellkit`. Los tipos habituales son `feat`, `fix`, `docs`, `test`, `refactor`, `build` y `chore`. El ámbito es el módulo público o el área que cambias.
- Explica por qué hace falta el cambio y cómo lo comprobaste. Enlaza el issue si existe.
- La integración continua debe pasar antes de la revisión.

## Firma tus commits (DCO)

Wellkit usa el [Developer Certificate of Origin](https://developercertificate.org) (DCO). Al firmar, declaras que escribiste el cambio o que tienes derecho a enviarlo bajo la licencia del proyecto. Cada commit necesita una línea como esta al final del mensaje, con tu nombre real y el correo de tu identidad de Git:

```text
Signed-off-by: Tu Nombre <tu@example.com>
```

`git commit -s` añade la línea por ti:

```sh
git commit -s -m "docs(fluids): state the units of gas density"
```

Para firmar el último commit, corrígelo con amend. Para firmar los tres últimos, aplica un rebase:

```sh
git commit --amend --no-edit -s
git rebase --signoff HEAD~3
```

No se fusionan pull requests con commits sin firmar.

## Licencia

Wellkit se distribuye bajo la [Licencia Apache 2.0](LICENSE). Tu contribución queda bajo los mismos términos (inbound = outbound), como indica la sección 5 de la licencia. Conservas los derechos de autor de tu trabajo.
