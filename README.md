# petro-methods

Biblioteca Python de métodos petroleros reproducibles, con contratos explícitos y casos sintéticos. Requiere Python 3.11 o posterior. Incluye Arps exponencial mensual para petróleo: preparación de la serie, ajuste por volumen mensual y pronóstico. La [resta de grillas alineadas](specs/grid-subtract-aligned.md) está implementada para grillas regulares con coordenadas, CRS y unidades coincidentes, sin alineación automática ni reproyección.

Desde la raíz de una copia local de este repositorio, crea un entorno virtual e instala el paquete:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
```

En Windows, activa el entorno con `.venv\Scripts\Activate.ps1` en PowerShell. El paquete base no tiene dependencias de ejecución obligatorias. Las variantes con dependencias opcionales se declaran en sus fichas.

Ejecuta el ejemplo sintético desde la misma raíz:

```sh
python -I examples/arps_monthly.py
```

El ejemplo muestra el ajuste de tres volúmenes mensuales y el pronóstico con volumen, acumulado y tasa. Conserva los huecos del calendario y usa las duraciones reales de cada mes. Consulta la [ficha de Arps](specs/arps-monthly.md) para conocer unidades, ventanas, validaciones y límites del ajuste.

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
