# Presión radial a caudal constante: radio finito, exterior infinito

Contrato `pvt-aquifer-rate-pressure/v1`: respuesta **de presión adimensional** en la frontera interior rD=1 a extracción constante unitaria. No es Wd volumétrico ni volumen acumulado a presión impuesta; no cambia ni importa ese cálculo. Solo archivos propios nuevos, sin datos/tablas publicados, referencias a archivos históricos, TODO, dependencias o infraestructura.

## Fuente primaria y normalización

A. F. van Everdingen y W. Hurst (1949), *The Application of the Laplace Transformation to Flow Problems in Reservoirs*, T.P.2732, [DOI](https://doi.org/10.2118/949305-G), [PDF completo TAMU, 20 páginas](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf). SHA256 del PDF revisado: `322a7846582e037878c5b5891ce5e1982d9f2a879d130e41f7b74313101a6020`. Inspección visual de páginas impresas 306,308,311–313: II-4, IV-10/11, condición y transformada VI-3/4, límites VI-7/15 y solución VI-24. Se descargó la publicación completa; no se distribuye ni se transcribe su tabla numérica.

La fuente prescribe gradiente −1 en radio unidad para caudal constante y calcula caída de presión, inicialmente cero. Su IV-11 usa caudal por espesor; incluyendo h resulta Δp=qμ pD/(2πkh). II-4 fija tiempo adimensional mediante difusividad y radio interior. VI-4 proporciona la solución de Laplace para radio finito; VI-24 su integral real en la frontera. Se implementa esta última, sin sustituir el radio finito por un sumidero puntual ni el problema de Neumann por el de presión fija.

Derivación/convención explícita, en unidades SI coherentes:

```text
rD = r/rb
alpha = k/(phi*mu*c)                       [m²/s]
tD = alpha*T/rb²                          [1]
pD = 2*pi*k*h*(pi_initial-p_boundary)/(q*mu) [1]
```

k[m²], h/rb[m], T[s], μ[Pa*s], c[1/Pa], φ[1], q[m³/s] **a condiciones de yacimiento**, no caudal estándar sin conversión. c es almacenamiento compresible constante del modelo; la derivación original considera líquido ligeramente compresible y porosidad fija. Incorporar compresibilidad de roca exigiría declarar el almacenamiento efectivo apropiado; la API no lo selecciona. q>0 significa extracción hacia la frontera: pD>0 es caída, no presión absoluta ni aumento por inyección. La API no recibe ni convierte estos parámetros físicos; el llamador debe construir tD coherentemente. No se infiere Bg, B, salinidad, presión inicial ni propiedades de campo.

Problema definido por este contrato:

```text
pD_t = pD_rr + pD_r/rD, rD >= 1
a tiempo 0: pD=0; pD(rD -> infinito,tD)=0
pD_r(1,tD)=-1, para tD>0
salida: pD(1,tD)
```

Homogéneo, isotrópico, monofásico y lineal; radio interior finito constante, sin skin, almacenamiento de pozo, exterior cerrado/finito, fracturas ni descarga de anular. No resuelve perfiles rD>1, cronogramas o superposición, ajuste de campo ni inversión de parámetros. La respuesta bajo presión impuesta requiere otro problema de frontera; no se obtiene tomando 1/pD(tD).

## API y dominio numérico

```python
from petro_methods._kernels.pvt.aquifer_rate_pressure import constant_rate_pressure_dimensionless

initial = constant_rate_pressure_dimensionless(0)  # 0.0
pressure_d = constant_rate_pressure_dimensionless(1)  # aproximadamente 0.8021451666033
```

Entrada int/float finita, excluidos bool. Acepta **tD=0** exactamente, o **1e-4<=tD<=1e3**. Devuelve float adimensional, positivo para tD>0. Se rechaza todo 0<tD<1e-4 y tD>1e3, sin extrapolar ni saturar el valor. `AquiferRatePressureError(ValueError)` incluye `code` y `field='time_dimensionless'`: `INVALID_NUMBER`, `NON_FINITE_INPUT`, `OUTSIDE_DOMAIN`. El dominio es una decisión numérica propia comprobada, no rango empírico de calibración. Objetivo de aceptación relativo **2e-9** sobre los puntos cotejados; no es un intervalo riguroso de error para toda entrada real.

## Algoritmo sin SciPy/mpmath en ejecución

Transformada que define el oráculo independiente, con s de Laplace:

```text
F(s)=K0(sqrt(s))/(s*sqrt(s)*K1(sqrt(s)))
```

Integral implementada:

```text
pD(t)=4/pi² * integral_0^infinity [(1-exp(-t*u²))/(u³*(J1(u)²+Y1(u)²))] du
```

Cambio y=ln(u); integración compuesta de Simpson en −28<=y<=28, 4096 paneles pares; `-expm1(-t*u²)` evita cancelación en el numerador. Se añade la cola superior dominante `(2/pi)*exp(-28)`. La cola inferior omitida tiene orden `(t/2)*exp(-56)`; la corrección siguiente de la superior tiene orden exp(-84). Estas estimaciones asintóticas no sustituyen un acotamiento riguroso del error completo.

J1/Y1 se calculan mediante series matemáticas propias hasta u=14. J1: término inicial u/2, recurrencia a_k/a_(k−1)=−u²/[4k(k+1)]. Y1 se expresa con log(u/2), constante de Euler y números armónicos H_k+H_(k+1). Referencias matemáticas [NIST DLMF 10.8.1](https://dlmf.nist.gov/10.8.E1) y [10.2.2](https://dlmf.nist.gov/10.2.E2); sumas con `math.fsum`, corte absoluto del término 1e-18, máximo 90 términos contando el inicial. No se copiaron aproximantes, coeficientes ajustados o implementaciones de un proveedor.

Para u>14 se generan los coeficientes de Hankel [DLMF 10.17.1/3/4](https://dlmf.nist.gov/10.17): a_n/a_(n−1)=[4−(2n−1)²]/(8n). Se construyen P/Q pares/impares alternos; J1²+Y1²=2(P²+Q²)/(πu), cancelándose la fase. Se trunca antes del crecimiento asintótico o al término<1e-18, máximo 199 términos. Esta es una aproximación numérica acotada al uso privado indicado, no una API general de Bessel. Se cachean hasta tres mallas inmutables generadas por fórmulas; la respuesta no depende del orden de llamadas.

## Oráculo, convergencia y evidencia

[Fixture sintético](cases/pvt-aquifer-rate-pressure.json): 29 valores tD=10^(-4+i/4), i=0..28, obtenidos **de las ecuaciones**, no de tablas publicadas. Se invirtió F(s) con mpmath 1.3.0, 35 dígitos, de Hoog grado24; ocho tiempos (i múltiplo de4) se repitieron con grado32. Procedimiento reproducible fuera del runtime:

```python
import mpmath as mp
mp.mp.dps = 35
F = lambda s: mp.besselk(0, mp.sqrt(s))/(s*mp.sqrt(s)*mp.besselk(1, mp.sqrt(s)))
reference = mp.invertlaplace(F, mp.mpf(tD), method='dehoog', degree=24)
```

Como segundo contraste se usaron Bessel de SciPy y `quad` adaptativo sobre la integral transformada, tolerancias abs/rel2e-12, separación en ln(14), misma cola superior; las versiones se registran en el fixture. Esas bibliotecas solo se usaron para generar/cotejar referencias; no son dependencias de ejecución o de los tests distribuidos. Diez valores sintéticos adicionales de J1²+Y1², generados con mpmath, cotejan ambos lados del cambio u=14.

Máximos relativos observados en la generación:

| Contraste | Máximo |
| --- | ---: |
| Runtime vs inversión independiente de Laplace, 29 tiempos | 3.649e-13 |
| Integral con Bessel/cuadratura independientes vs Laplace, 29 | 8.179e-14 |
| Simpson 4096→8192 paneles, 29 | 5.811e-14 |
| Laplace grado24→32, ocho | 5.700e-23 |

Son errores observados del modelo matemático, sin exactitud de laboratorio o campo. No se atribuye a esta implementación la cifra de una investigación anterior.

[Test público](../tests/test_pvt_aquifer_rate_pressure.py): acepta fixture con tolerancia2e-9; positividad y monotonía en 141 tiempos; cero y límites de dominio; refinamiento8192/16384; límites plano temprano `2*sqrt(t/pi)` y logarítmico tardío `.5*(ln(4t)−gamma)` con tolerancias asintóticas, sin usarlos como reemplazo general.

Verificación de PDE independiente sin Bessel: volúmenes finitos anulares, masas `(r_hi²−r_lo²)/2`, conductancias `1/ln(r_c,next/r_c)`, flujo interior unitario, Euler implícito y Thomas. Exterior truncado en `1+15*sqrt(tD)` con caída cero; tiempos .01/1/100. Refinamientos conjuntos (celdas,pasos)=(100,400),(200,800),(400,1600) reducen errores máximos relativos aproximadamente .003410→.001709→.000856. El test exige reducción y error fino<.001; no confunde esa aproximación truncada con el exterior matemático infinito del algoritmo espectral.

La wheel y suite se verifican en venv limpios de Python3.11 y3.12 con instalación --no-deps, Python -I fuera del checkout; SHA/digest y resultados exactos en PR. No se cierra ni modifica ninguna casilla Wd y no se promete flujo multifase o uso de campo.
