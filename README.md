# petro-methods

Biblioteca Python de métodos petroleros reproducibles, con contratos explícitos y casos sintéticos. Requiere Python 3.11 o posterior. El primer método implementado es Arps exponencial mensual para petróleo: preparación de la serie, ajuste por volumen mensual y pronóstico. La resta de grillas alineadas tiene contrato y casos; su implementación está pendiente.

Desde la raíz del checkout local, crea un entorno virtual e instala el paquete:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
```

En Windows, activa el entorno con `.venv\Scripts\Activate.ps1` en PowerShell. El paquete no tiene dependencias de ejecución externas.

Ejecuta el ejemplo sintético desde la misma raíz:

```sh
python -I examples/arps_monthly.py
```

El ejemplo muestra el ajuste de tres volúmenes mensuales y el pronóstico con volumen, acumulado y tasa. Conserva los huecos del calendario y usa las duraciones reales de cada mes. Consulta la [ficha de Arps](specs/arps-monthly.md) para conocer unidades, ventanas, validaciones y límites del ajuste.

El [catálogo](specs/index.md) enlaza los contratos y casos. El [inventario de capacidades](TODO.md) registra el alcance y el estado de cada capacidad.
