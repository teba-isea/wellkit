# Ajuste mensual integrado Arps con b declarado

Esta especificación es autónoma. La API nueva ajusta q0 y D por mínimos
cuadrados de volúmenes de meses calendario, para un b fijo elegido por el
llamador: hiperbólico `0<b<1` o armónico `b=1`. Devuelve el `Model` de
`petro_methods._kernels.decline.arps_general`, directamente utilizable en su `forecast`.
Solo usa la biblioteca estándar. No modifica la preparación, ajuste, import ni
proyección exponenciales existentes. No selecciona familia ni estima b.

## Evaluación de las casillas exactas

| Casilla | Estado al combinar este cambio con #14 | Motivo |
| --- | --- | --- |
| Arps armónico. | Completa en el alcance mensual integrado | b=1 define la familia; se dispone de tasa, volumen, proyección y ajuste de sus dos parámetros q0 y D, con diagnóstico de fronteras y límites. |
| Arps hiperbólico. | Parcial | Se proyecta cualquier b en (0,1) y se ajustan q0/D con b conocido. Falta la estimación de b libre y su identificación conjunta con q0/D; no se considera completa la casilla amplia. |

Este diagnóstico no cambia TODO, índice ni otros archivos de coordinación.
«Ajuste clásico tasa–tiempo» y «Ajuste clásico tasa–acumulado» son capacidades
aparte y no se completan aquí. Tampoco se implementan cortes económicos,
transiciones terminales, incertidumbre o validación física de pozos reales.

## Contrato de entrada y salida

```python
from datetime import date
from petro_methods._kernels.decline.arps_monthly import Observation, prepare
from petro_methods._kernels.decline.arps_general_fit import fit
from petro_methods._kernels.decline.arps_general import forecast

# Sintético armónico; marzo y junio ausentes, no medidos como cero.
data = prepare([
    Observation(date(2024, 2, 1), 2364.0909322134125),
    Observation(date(2024, 4, 1), 1504.5118561955974),
    Observation(date(2024, 5, 1), 1302.5776511891786),
    Observation(date(2024, 7, 1), 983.5848277669351),
])
result = fit(data, b=1, max_decline_per_day=0.1)
rows = forecast(result.model, as_of=date(2024, 7, 31), months=1)
print(result.model, result.sse_bbl2, result.identification)
print(rows[-1])
```

`fit(data: Prepared, *, b, start=None, stop=None, max_decline_per_day=1.0)`:

- `Prepared`, `Observation` y `prepare` son las estructuras ya existentes en
  `arps_monthly`. Cada observación es el volumen en bbl de un mes completo,
  con fecha `datetime.date` de su primer día. No se aceptan horas, parciales,
  duplicados, negativos o no finitos. Se revalida incluso Prepared manual.
  Debe estar ordenado y su ancla no puede excluir observaciones almacenadas.
- La selección opcional `[start,stop)` usa primeros de mes. Se conserva el
  ancla preparada salvo `start` explícito, que pasa a ser el ancla del modelo
  ajustado. No se recuperan meses previamente excluidos por `prepare`.
  Cada mes conserva su duración y separación real. No hay interpolación.
- `prepare` conserva ceros medidos; `fit` rechaza cualquier cero dentro de su
  ventana. Los ceros fuera de ella no participan. Se requieren al menos tres
  meses positivos tras seleccionar, sin exigir contigüidad. Una ventana vacía
  es un error de validación. Tres meses no garantizan identificación física.
- b es int/float finito en `(0,1]`, sin bool ni cadenas. b=0 se rechaza: el
  ajuste exponencial sigue en su API anterior. El límite de D debe ser
  int/float finito positivo, sin bool. No se convierte porcentaje a fracción.
- D es nominal **por día en el ancla**, q0 es tasa instantánea en bbl/d al
  inicio del ancla. No se ajustan tasas promedio ni logaritmos. El resultado
  contiene `model`, `sse_bbl2` en bbl², `max_decline_per_day`,
  `at_zero_boundary` e `identification`. Es un dataclass inmutable.
- `identification='zero_boundary'` y `at_zero_boundary=True` declaran D=0.
  Este óptimo restringido puede aparecer con datos de tasa creciente: no
  prueba producción constante del yacimiento. Para un mínimo interior se
  devuelve `'interior_bounded_profile'`; no certifica unicidad o confianza.

El forecast devuelve una fila inicial con volumen/acumulado cero y luego los
meses completos, en bbl y bbl/d. La etiqueta del último día del mes representa
el instante de inicio del día siguiente. El acumulado parte de la proyección,
no del histórico. En el ejemplo se recuperan q0=95 bbl/d y D=0,012/d; agosto
integra 874,7762265503791 bbl y cierra a 26,71541057367829 bbl/d.

## Fórmula y método numérico

Para días reales t desde el ancla:

```
q(t) = q0 (1+b D t)^(-1/b)                     [bbl/d]
F(t) = q0/[D(1-b)] [1-(1+b D t)^((b-1)/b)]    0<b<1, D>0
F(t) = q0/D ln(1+D t)                        b=1, D>0
F(t) = q0 t                                 D=0
V_i(q0,D) = F(t_fin_i)-F(t_inicio_i)           [bbl]
A_i(D) = V_i(1,D)
q0(D) = sum(A_i Y_i)/sum(A_i²)
SSE(D) = sum((q0(D) A_i-Y_i)²)                 [bbl²]
```

Las integrales se evalúan mediante `Model.volume`, que integra localmente
con log1p/expm1 y evita restar acumulados cercanos. La función objetivo es SSE
sin ponderar: no hay pesos por duración ni transformaciones de las observaciones.
Para estabilidad se escalan Y por su máximo y A por su máximo. Se recuperan
q0 y SSE en las unidades originales al finalizar. Para datos positivos, q0
perfilado es positivo; no se necesita un límite superior arbitrario de q0.

Se explora D en `[0,max_decline_per_day]`: 256 intervalos uniformes más
`upper*2^-i`, i=1..52, y ambos extremos. Se refinan todos los mínimos locales
estrictos en al menos un vecino con 100 iteraciones de sección áurea. Se
comparan los extremos. Si el SSE normalizado en cero es <=1e-28 y el candidato
solo lo mejora, se conserva exactamente D=0. La variación del perfil muestreado
<=1e-14 de la energía normalizada de Y se declara numéricamente plana.
Un óptimo >=`upper*(1-1e-8)` se rechaza como frontera superior, incluso si el
parámetro sintético verdadero coincide con el límite. Ampliarlo exige que el
llamador suministre otro límite explícito.

Es una búsqueda numérica finita; la malla no demuestra mínimo global ni
unicidad. El diagnóstico de perfil plano detecta insensibilidad numérica global
en el intervalo elegido, no todas las formas de mala identificación local o
estadística con ruido. No se calculan covarianzas, intervalos de confianza ni
pruebas de adecuación. No se devuelve un buen SSE como certificado físico.

## Errores y límites

`FitError(ValueError)` tiene atributo `code` estable:

| code / error | Condición |
| --- | --- |
| `measured_zero` | Cualquier volumen cero medido en la ventana de ajuste |
| `insufficient_data` | Menos de tres meses positivos en ventana no vacía |
| `unidentifiable` | Perfil numéricamente plano dentro de los límites |
| `upper_boundary` | Óptimo en/tan cerca del límite superior como 1e-8 relativo |
| `numeric_range` | Perfil unitario nulo/no finito, integral no evaluable o q0/SSE finales no representables |
| ValueError | Tipo Prepared inválido, fechas, observaciones, ventana, b o límite inválidos |

Se usa binary64, sin garantía para todo parámetro finito extremo. Un ancla muy
anterior a la primera observación puede hacer subdesbordar todas las integrales
unitarias en algún punto de búsqueda: se devuelve `numeric_range`, no un ajuste
aparentemente exitoso ni una reducción silenciosa del dominio. Subdesbordamientos
parciales y de SSE pueden perder precisión; no hay aritmética de precisión
arbitraria en producción. Solo se admiten meses con final exclusivo representable
por datetime.date (por ejemplo diciembre de 9999 no lo tiene).

## Bibliografía pública y evidencia sintética independiente

La relación tasa–tiempo es la de J. J. Arps (1945), *Analysis of Decline Curves*,
[DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G);
[resumen público AIME](https://onetunnel.org/documents/petroleum-economics-analysis-of-decline-curves-t-p-1758-petr-tech-sept-1944-).
Las ecuaciones se pueden consultar en H. Dou et al. (2009), *Analysis and
Comparison of Decline Models*, SPE RE&E 12(1), 68–78,
[DOI 10.2118/106440-PA](https://doi.org/10.2118/106440-PA),
[texto público depositado por el autor](https://www.researchgate.net/publication/250089911_Analysis_and_Comparison_of_Decline_Models_A_Field_Case_Study_for_the_Intercampo_Oil_Field_Venezuela),
ecuaciones 1, 2, 4 y 6. No se reclama lectura del texto completo original de
1945, ni se copian datos de campo o código de proveedor. La integral y el perfil
lineal de q0 se derivan aquí; la búsqueda es implementación propia estándar.

`cases/arps-general-fit.json` es portable, sin rutas absolutas ni datos externos.
Usa ancla 2024-02-01, meses febrero/abril/mayo/julio (marzo y junio faltantes),
q0=128, D=0,02, b=0,5 y q0=95, D=0,012, b=1. Los volúmenes y agosto proyectado
se generan con las antiderivadas anteriores en Decimal de 70 dígitos a partir
de esos parámetros decimales exactos, sin llamar a la API ajustada.

El caso con ruido suma `[12,-17,9,-3]` bbl a los volúmenes decimales publicados.
Su oráculo usa bisección de la derivada analítica del SSE perfilado: 220 pasos
en `[0.001,0.1]`, con Decimal a 70 dígitos. Para reproducirlo, se usan:

```
b=0.5: A=h/[(1+D a/2)(1+D z/2)]
       A'=-A/2 [a/(1+D a/2)+z/(1+D z/2)]
b=1:   L=ln[(1+D z)/(1+D a)], A=L/D
       A'=[z/(1+D z)-a/(1+D a)]/D-L/D²
SSE'(D)=2 q0(D) sum[(q0(D) A_i-Y_i) A'_i]
```

La derivada tiene signos opuestos en los extremos del bracket de esos dos
casos; no es una afirmación general para cualquier serie. El oráculo no usa
la sección áurea ni integrales de producción del módulo. Las tolerancias
relativas de recuperación sin ruido son 2e-12; con ruido 2e-7 para parámetros
y 1e-11 para SSE, por resolución finita del mínimo binary64.

Las pruebas ejercitan fit→forecast, recuperación, SSE sin ponderar con ruido,
fronteras cero/superior, perfil plano, límites numéricos, selección y ceros en
ventanas, revalidación, meses faltantes, año bisiesto y límite b→0 frente al
ajuste exponencial existente. No constituyen validación con datos de campo.

## Reproducción de la verificación

Desde el checkout:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m pip wheel --no-deps --wheel-dir /tmp/arps-fit-wheel .
python -m venv /tmp/arps-fit-venv
/tmp/arps-fit-venv/bin/python -m pip install --no-deps /tmp/arps-fit-wheel/petro_methods-0.1.0-py3-none-any.whl
```

Copiar tests y specs/cases fuera del checkout a `/tmp/arps-fit-installed`,
ejecutar desde allí con `/tmp/arps-fit-venv/bin/python -I -m unittest discover
-s tests -v`. Ejecutar también allí el ejemplo completo de esta especificación
con Python -I, confirmar import desde site-packages y ausencia de Requires-Dist.
El SHA exacto del código probado, hash de wheel y resultados reales se registran
en el PR. Se verifica Linux y el Python disponible en Cloud. Otros sistemas,
otras versiones, b libre y adecuación a datos reales quedan sin verificar.
