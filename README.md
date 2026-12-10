# petro-methods

Biblioteca Python de métodos petroleros reproducibles, con contratos explícitos y casos sintéticos. Requiere Python 3.11 o posterior. Incluye Arps exponencial mensual para petróleo: preparación de la serie, ajuste por volumen mensual y pronóstico. La [resta de grillas alineadas](specs/grid-subtract-aligned.md) está implementada para grillas regulares con coordenadas, CRS y unidades coincidentes, sin alineación automática ni reproyección.

## Consumir la versión privada desde tu proyecto

Requiere Python 3.11 o posterior, Git y acceso autorizado al repositorio privado.
Configura la autenticación HTTPS de Git con tu gestor de credenciales habitual;
no pongas tokens en la URL, el código o archivos del proyecto. La referencia
prevista es **v0.1.0** (metadatos del paquete: **0.1.0**). La etiqueta todavía no
existe: esta receta quedará fijada a ella cuando se cree. Para comprobar antes un
candidato aprobado, sustituye `v0.1.0` por su SHA completo en `checkout --detach`.
No uses una rama móvil como referencia de versión.

Desde un directorio vacío, en una terminal POSIX:

```sh
mkdir mi-pronostico
cd mi-pronostico
python -m venv .venv
. .venv/bin/activate
git clone https://github.com/teba-isea/petro-methods.git petro-methods-src
git -C petro-methods-src checkout --detach v0.1.0
python -m pip install --no-deps ./petro-methods-src
cp petro-methods-src/examples/arps_monthly.py ./arps_monthly.py
python -I arps_monthly.py
```

Es una instalación **no editable**: el paquete se instala en la venv y el script
se ejecuta desde tu proyecto, fuera del checkout, sin `PYTHONPATH`. No instala
nada desde PyPI llamado `petro-methods`. El paquete base no tiene dependencias
de ejecución obligatorias; las variantes opcionales se describen en sus fichas.
En PowerShell, activa con `.venv\Scripts\Activate.ps1` y copia el script con
`Copy-Item petro-methods-src/examples/arps_monthly.py arps_monthly.py`; el resto
de las operaciones usa los mismos argumentos. La receta se ha cotejado en Linux;
no se afirma una prueba en Windows o macOS.

## Leer el pronóstico Arps sintético

El [script autocontenido](examples/arps_monthly.py) usa únicamente la API pública
`Observation`, `prepare`, `fit` y `forecast`. Sus tres volúmenes son sintéticos:
febrero de 2024, 2677.6419958899164 bbl; abril, 653.2356053642561 bbl; mayo,
326.08803467783173 bbl. Marzo está ausente y no se convierte en cero ni se comprime
el calendario. No se descargan datos ni se leen fixtures para ejecutarlo.

La salida esperada, salvo redondeo de los últimos dígitos y de SSE, es:

```text
q0=128.000000000000 bbl/d; D=0.023901626915860 /d
SSE=1.38085e-27 bbl^2; bounded numerical profile; no confidence interval or uniqueness guarantee
month_end,volume_bbl,cumulative_bbl,rate_bbl_day
2024-05-31,0.000000000000,0.000000000000,7.098854316124
2024-06-30,152.008832372833,152.008832372833,3.465595916833
```

El ajuste recupera q0=128 bbl/d en el ancla 2024-02-01 y declinación nominal
D=ln(2)/29 por día. Integra cada volumen mensual con sus días reales: febrero
es bisiesto. La primera fila es el cierre de referencia, sin volumen futuro;
la segunda pronostica junio completo. `rate_bbl_day` es la tasa instantánea al
cierre, **no** la media mensual. Los 152.008832372833 bbl son la integral de junio;
la tasa media de ese mes es ese volumen dividido por 30 días. El acumulado
comienza en cero el 31 de mayo y suma solo incrementos pronosticados, no histórico.
Por eso coincide con el volumen de junio en este ejemplo de un mes.

SSE casi nula comprueba este caso sintético, sin acreditar identificación única,
incertidumbre o aplicabilidad de campo. Consulta la [ficha de Arps](specs/arps-monthly.md)
para unidades, anclas, ventanas, ceros, rechazos y límites del ajuste. Esta receta
muestra Arps **exponencial**; las otras familias tienen contratos separados en el
[catálogo de capacidades y límites](specs/index.md).

Para explorar los grupos, estas fichas contienen ejemplos de API y enlazan sus casos sintéticos:

| Grupo | Ejemplo y contrato |
| --- | --- |
| Declinación y pronóstico empírico | [Arps mensual](specs/arps-monthly.md), con [script ejecutable](examples/arps_monthly.py) |
| Pozo tipo y estadística | [Percentiles y CDF](specs/typewell-statistics.md) |
| GIS y grillas | [Resta de grillas alineadas](specs/grid-subtract-aligned.md) |
| Patrones y barrido | [Geometría plana de patrones](specs/pattern-geometry.md) |
| Series, fórmulas, calendario y unidades | [Bisección y R²](specs/series-numerics.md) |
| PVT y modelos físicos | [Balance PSS con coeficientes constantes](specs/pvt-pss-material-balance.md) |

El [catálogo](specs/index.md) reúne los contratos, casos y alcances de las demás capacidades. El [inventario de capacidades](TODO.md) registra el alcance y el estado de cada capacidad.
