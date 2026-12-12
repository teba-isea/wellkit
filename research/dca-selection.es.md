# DCA-005 · ¿Cuándo conviene conservar la última tasa?

[English](dca-selection.md) · [Entorno](dca.es.md) · [Evaluador](../evaluation/dca_selection.py) · [Controles](../tests/test_dca_selection.py)

Ejecuta desde el repositorio de confianza contra el wheel instalado. Usa nombres nuevos en cada ejecución.

```sh
"$work/env/bin/python" -I tools/lab.py dca study05 control --selection --pilot
```

Para datos privados sustituye `--pilot` por `--input "$HOME/oil.csv"`. Usa el [CSV y las ecuaciones de DCA-001](dca-protocol.md). Conserva localmente entradas, decisiones, exclusiones y resultados. El informe en `study05/dca/control.json` registra la huella de ambos evaluadores bajo `wellkit-dca-selection-v1`. El wheel permanece intacto.

## Decisión en cada corte

Conserva los cuatro registros de DCA-001, incluido el selector de un bloque. Añade dos registros con la misma justificación. Para horizonte H e historia de n meses, ajusta hasta n−2H y pronostica los H meses siguientes. Amplía hasta n−H y repite. Exige al menos 12 meses antes del primer bloque. Por defecto H=6, n inicial=24 y paso=6. Dos bloques permiten repetir la comparación y el primer ajuste cubre un año calendario. Son decisiones experimentales. Véase la [validación con origen móvil](https://robjhyndman.com/hyndsight/tscv/).

1. Compara la exponencial y la hiperbólica integrada (b=0,5) frente a la última tasa diaria calendario. Mide el error absoluto medio (MAE) de petróleo mensual en superficie, en bbl. Exige dos ajustes válidos y la misma curva ganadora con declinación positiva en ambos bloques. Su MAE debe superar en precisión a cada alternativa por más de 0,01 bbl/mes, la resolución de DCA-001.
2. Reajusta hasta n. Exige pronóstico válido y declinación positiva. De lo contrario `selective` se abstiene, deja métricas nulas e indica el primer motivo. Revisa ambos bloques. Distingue los ajustes fallidos de los empates.
3. Evalúa `fallback` en **todos** los cortes. Aplica la curva aceptada o, en su defecto, la última tasa. Una tasa cero tras una parada puede subestimar mucho un reinicio. Informa cobertura y [error condicional](https://arxiv.org/abs/2110.15403) junto con el error de la política completa. Nunca asignes error cero a una abstención.

Antes del ajuste fija la muestra y registra la decisión localmente. Resta al MAE de fallback el de la última tasa en cada corte, promedia por pozo y después entre pozos completos con igual peso. Para avanzar exige cobertura completa, alguna aceptación, mejora media superior a 0,01 y ningún deterioro superior a 0,01 por corte. Informa exclusiones, errores firmados acumulados, peor pérdida y comparaciones pareadas separadas con cada control. Las historias se solapan. El umbral y la frecuencia de aceptación carecen de interpretación económica o probabilística.

## Controles e interpretación

Espera código 1 con 30 registros, cinco sin puntuar, incluidas dos abstenciones previstas. Las curvas analíticas recuperan sus respectivas familias. La serie constante carece de ventaja. Un cero en el mes 24 impide ambos reajustes y el selector original. Reducir 40 % los volúmenes futuros de la hiperbólica conserva la decisión y genera un exceso semestral de 0,4 × [N(912) − N(730)] bbl con la integral de DCA-001. Simula un cambio imprevisto.

[Okouma y colaboradores, SPE 162910](https://doi.org/10.2118/162910-MS) discuten los supuestos de presión y flujo dominado por fronteras. Los totales mensuales por sí solos no permiten confirmarlos. La aceptación no acredita régimen físico, reservas ni extrapolación fiable. Presión, restricciones, tiempo operativo e intervenciones requieren comprobaciones independientes.

Revisamos la [partición temporal de Equinor](https://github.com/equinor/decline-curve-analysis/blob/8da9b97e34a90c9aa9d81bfda28c066eb510afe9/dca/adca/well.py) (MIT), los [mínimos cuadrados de aRpsDCA](https://github.com/derrickturk/aRpsDCA/blob/12a938a6cedc0f12836a62e9116f94a0796ba5b0/R/bestfit.R) (LGPL-2.1) y el [filtrado de residuos de automatedDCA](https://github.com/temex12/automatedDCA/blob/014fa2412b08e0c7ffbbda7eb165e1f4d89af531/src/autodca/analysis.py) (MIT). Comparten conceptos de declinación. No se importó código ni se usaron como patrones numéricos independientes. El piloto conserva los picos observados y evalúa el error futuro por separado del ajuste histórico.
