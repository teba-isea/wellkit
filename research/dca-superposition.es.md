# DCA-008 · ¿Puede un cambio de presión confundirse con una frontera?

[English](dca-superposition.md) · [Respuesta a escalones](../evaluation/dca_superposition.py) · [Simulación independiente](../evaluation/check_dca_superposition.py) · [Pruebas](../tests/test_dca_superposition.py)

[DCA-007](dca-boundary.es.md) mantiene fija la presión de fondo. Aquí una restricción de siete días produce un déficit aparente tanto en el yacimiento cerrado como en el control con frontera lejana. Con presiones diarias conocidas se elimina la falsa señal en el experimento sintético sin perturbaciones. Pequeños errores de volumen pueden hacerla reaparecer.

## Reproducción

Usa el [entorno del wheel del laboratorio](dca.es.md) con Python 3.11 desde una revisión de confianza. Solo el experimento requiere NumPy y SciPy.

```sh
py="$work/env/bin/python"
uv pip install --python "$py" numpy==2.2.6 scipy==1.15.3 pytest==9.2.0
"$py" -I -W error -m pytest -q --import-mode=importlib tests/test_dca_superposition.py
"$py" -I -W error evaluation/dca_superposition.py > "$work/superposition.json"
```

El último comando ejecuta las 30 simulaciones. La suite habitual prueba la aritmética y la información necesaria. Conserva localmente la huella del wheel, la revisión y el informe. El protocolo `wellkit-dca-superposition-v1` registra tres huellas de código, versiones, maniobras, errores por malla e historias diarias de 512 celdas.

## Entradas y salidas

Se conserva el problema radial lineal monofásico de DCA-007, sin daño ni almacenamiento de pozo. Aquí u=(pᵢ−p)/Δp_ref es el abatimiento normalizado y d su valor impuesto en la cara del pozo. Δp_ref es una escala positiva fija. La extracción es positiva y el retorno a la formación es negativo. Los volúmenes son adimensionales a condiciones de yacimiento. Se fijan 100 unidades de tiempo adimensional por día para que el efecto de DCA-007 en R=100 caiga en enero. Enero, febrero y marzo de 2024 aportan 31, 29 y 31 intervalos diarios.

Los eventos cuentan desde cero y los días informados desde uno. El abatimiento inicial vale 1. El control constante lo mantiene. El pulso lo reduce a la mitad los días 13–19 inclusive. El pulso desplazado lo hace los días 23–29. Ambos promedios de enero son 27,5/31. La restauración impone abatimiento cero los días 13–19 y fuerza fluido de vuelta a la región agotada. El cierre impone flujo cero en la cara del pozo y después se reabre. Al terminar cada maniobra se vuelve a d=1. Un cierre real en superficie puede presentar [flujo posterior al cierre](https://ihsenergy.ca/support/documentation_ca/WellTest/content/html_files/analysis_types/conventional_test_analyses/afterflow_analysis.htm).

## Superposición e inversión

Para el día n contado desde cero, Kₙ=W((n+1)Δt)−W(nΔt) es la extracción bajo un escalón unitario. En el anillo sellado R=100 se diferencian los acumulados espectrales de DCA-007. Para la referencia infinita se usa el [acumulado del escalón de presión](../specs/wd-infinite-pressure.md) del wheel en el primer intervalo singular y las [tasas radiales medias](../specs/fetkovich-radial.md) multiplicadas por Δt en los siguientes. Cada escalón comienza al inicio de un día.

Con d₋₁=0 y Δdⱼ=dⱼ−dⱼ₋₁, la linealidad e invariancia temporal dan

```text
Vₙ = Σⱼ₌₀…ₙ Δdⱼ Kₙ₋ⱼ
K̂ₙ = (Vₙ − Σⱼ₌₁…ₙ Δdⱼ K̂ₙ₋ⱼ) / d₀
```

Se aplica superposición discreta de presión según [Van Everdingen y Hurst, secciones IV y VII](https://doi.org/10.2118/949305-G). La inversión usa V diario simulado y escalones conocidos. Exige d₀≠0 y se detiene ante la primera presión o volumen ausente o el primer intervalo controlado por caudal. Reabrir no recupera la historia de presión perdida. Un abatimiento cero medido sí es válido. La aproximación mensual sustituye los valores diarios por su media mensual antes de recalcular V. Es retrospectiva y utiliza información que aún no estaba disponible dentro del mes.

Esta inversión controlada difiere del [análisis de presión y caudal variables de Blasingame y colaboradores](https://doi.org/10.2118/21513-MS). No estima parámetros del yacimiento ni reconstruye presiones desconocidas. [Onur y colaboradores](https://blasingame.engr.tamu.edu/0_TAB_Public/TAB_Publications/SPE_102575_PA_%28Cinar%29_Comparative_Study_of_Deconvolution.pdf) explican la sensibilidad de la deconvolución. Revisamos estáticamente tres proyectos MIT. [Welltest-pta](https://github.com/geoharkat/welltest-pta/blob/5aac57d9cab42c047900285d98751066a181eb1a/src/welltest_pta/analysis/deconvolution.py#L329-L396) regulariza la respuesta de presión ante escalones de caudal. [SRT fracture control](https://github.com/adrianambrus/srt-fracture-control/blob/7c0fa2947a0eb4115972e91c4b3aa9a5edf176cc/srt_fracture_control/reservoir_simulator.py#L310-L327) evoluciona el perfil radial de presión bajo control de caudal. [DFIT diagnostics](https://github.com/tarunjoshi03/dfit-pressure-diagnostics/blob/7d57ff7face235225c494362fedef4175809bc71/dfit/gfunction.py#L173-L196) transforma el tiempo de una prueba de caída de presión. Ningún proyecto se importó como referencia numérica.

## Verificación y decisión

La simulación independiente por volúmenes finitos conserva el perfil de abatimiento entre intervalos. Usa Radau con 128, 256 y 512 celdas logarítmicas. Ambas fronteras exteriores están selladas. R=3000 aproxima el comportamiento infinito solo en esta ventana. Se exige desequilibrio de almacenamiento inferior a 10⁻⁷ del máximo absoluto del acumulado, reducción del error máximo entre malla gruesa y fina y errores finales directo e inverso inferiores a 0,001 del volumen diario unitario infinito. Esa escala evita dividir por un volumen neto casi nulo o negativo. Durante el cierre no se aplica la comparación basada exclusivamente en presión.

Se compara el primer día con déficit 1−Vₙ/K∞,ₙ ≥ 1 % con el mismo cálculo sobre K̂ₙ. Es un diagnóstico sintético de volumen diario. En R=100 el pulso adelanta el cruce aparente del día 28 al 13. La inversión recupera el día 28 y elimina la señal del control lejano. Con errores alternos de +0,5 % y −0,5 % en los volúmenes diarios, comenzando en positivo, ambos cruzan el día 20. La prueba determinista no estima una probabilidad de falso positivo en campo. Un cruce nulo debe leerse junto al número de días utilizables. La inversión sin regularizar permanece en experimentación.
