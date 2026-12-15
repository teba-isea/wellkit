# Comparar dos instalaciones de Wellkit

[English](README.md) · **Español**

Usa una revisión aprobada para ejecutar el protocolo y construye el candidato por separado. Elige una [tarea](../specs/catalog.toml), consulta las fichas vigentes y registra hipótesis, uso previsto, métrica, error aceptable, regla de selección y presupuesto antes de explorar. Conserva notas, descargas, variantes descartadas y datos privados fuera de Git.

Completa el [registro de decisión](study-record.es.md) para decidir primero si el estudio valida un cálculo, ofrece un método o cambia una política. Es el mismo registro para un resultado negativo o bloqueado.

## Reproducir una comparación

Este ejemplo compara la interfaz publicada en 0.3.2 con la revisión actual. Desde la raíz del proyecto, usa uv y una shell POSIX. Los entornos temporales pueden reconstruirse. Los registros se guardan en `~/.wellkit/lab` o en un directorio externo indicado por `WELLKIT_LAB_HOME`.

```sh
work=$(mktemp -d)
uv venv --python 3.11 "$work/base"
uv venv --python 3.11 "$work/candidate"
uv pip install --python "$work/base/bin/python" wellkit==0.3.2
uv build --wheel --out-dir "$work/dist"
uv pip install --python "$work/candidate/bin/python" "$work"/dist/*.whl
"$work/base/bin/python" tools/lab.py run pilot base --python "$work/base/bin/python"
"$work/base/bin/python" tools/lab.py run pilot trial --python "$work/candidate/bin/python"
"$work/base/bin/python" tools/lab.py compare pilot base trial
"$work/base/bin/python" tools/lab.py export pilot base trial --output "$work/evidence.json"
```

Para repetir el ejemplo, usa un nuevo nombre de estudio. Cada ejecución admite 60 segundos por defecto (`--timeout`). El código 0 registra una aprobación, 1 registra un fallo científico y 2 indica un error del entorno o del registro. La herramienta rechaza sobrescrituras y guarda los archivos de resultados con permisos privados en POSIX. Los registros locales incluyen tiempo de pared. Los de DCA también incluyen CPU del proceso. Estas medidas incluyen preparación y cálculo, por lo que una ejecución aislada no compara rendimiento de dos algoritmos. Guarda aparte el commit, el hash de la wheel y el entorno bloqueado para poder reconstruir cada instalación. La huella del paquete incluye los archivos instalados salvo las cachés de bytecode.

## Interpretar y compartir

El [protocolo fijo](../evaluation/evaluate.py) evalúa comportamiento público compartido, incluidos agotamiento analítico, volúmenes calendario, escalado de gas, IDW y tránsito radial. Exige ceros exactos y admite 1e-12 de redondeo relativo en estos casos sintéticos bien escalados. Justifica cada nueva tolerancia según la escala y el condicionamiento. Consulta los [casos de aceptación](../specs/workflow-controls.md). Un resultado favorable se limita a las entradas evaluadas. Para afirmar una mejora de precisión o rendimiento, mide la variable elegida por separado.

La exportación contiene mediciones en el orden del protocolo, huellas, versión de Python y cantidad de ejecuciones comparables en `completed_runs`, incluidas la base y las que fallaron científicamente. La huella del evaluador, Python y las definiciones de los casos deben coincidir. `other_records` cuenta los demás archivos JSON del estudio en esa carpeta. Revísala antes de compartirla. En un estudio seleccionado bajo `research/studies/` incluye pregunta, revisiones, derechos sobre datos, proceso de selección, intentos fallidos relevantes, confirmación independiente y comando de reproducción. Usa datos sintéticos publicables. Conserva datos de clientes y validación privada en el equipo del investigador. Archiva entradas públicas voluminosas externamente con versión, licencia y suma de comprobación.

Usa un evaluador aprobado en ambas instalaciones. El CI de PR también ejecuta el evaluador base cuando existe. Un cambio de protocolo requiere revisión independiente y volver a medir la base. Usa compilaciones de confianza. El aislamiento de importaciones controla la ruta de módulos. El candidato conserva los permisos del proceso. Las afirmaciones de campo requieren observaciones independientes adecuadas. [Reutilización adaptativa de datos](https://doi.org/10.1126/science.aaa9375) · [Reproducibilidad](https://doi.org/10.1371/journal.pcbi.1003285)

[Diseñar una comparación de pronósticos de producción](production-forecasting.es.md) · [Evaluar pronósticos mensuales de petróleo con Wellkit Lab](dca.es.md)
