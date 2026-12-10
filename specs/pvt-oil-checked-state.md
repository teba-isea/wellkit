# Estado de petróleo con Bg externo comprobado

Contrato `pvt-oil-checked-state/v1`. Compone las APIs públicas de [equilibrio #68](pvt-oil-equilibrium.md) y [transporte #73](pvt-oil-transport.md), sin modificarlas. Lleva a producción la comprobación de metadatos de Bg que [#91](pvt-oil-reference-checks.md) hacía únicamente en pruebas. El resultado contiene Pb/Rs/Bo/co y viscosidades muerta/live, más derivadas y su lado explícito.

## API pública y metadatos

```python
from petro_methods.fluids import BlackOil, FreeGasVolumeFactor, oil, oil_bubblepoint

fluid = BlackOil(
    temperature_f=150, stock_tank_api=35, gas_specific_gravity=.75,
    solution_gor_at_bubblepoint_scf_stb=600,
)
# Valor inventado y declarado por el llamador.
bg = FreeGasVolumeFactor(
    bg_rb_scf=.003, pressure_psia=1000, temperature_f=150,
    standard_pressure_psia=14.65, standard_temperature_f=60,
)
below = oil(fluid, pressure_psia=1000, gas_volume_factor=bg)
at = oil(fluid, pressure_psia=oil_bubblepoint(fluid))
above = oil(fluid, pressure_psia=4000)
```

`BlackOil` declara T, API, gravedad de gas y Rsb. La API fija la base estándar en 14.65 psia y 60 °F. La presión de consulta es absoluta en psia. Bg debe ser un `FreeGasVolumeFactor` congelado, con todos sus campos explícitos. `bg_rb_scf` está en RB/scf. Las presiones absolutas y las temperaturas del registro se expresan en psia y °F. Numerador: barriles de gas seco al estado; denominador: pies cúbicos del mismo gas seco a la referencia estándar. No se acepta gas húmedo, volumen de aceite, STB/scf ni mezcla de ft³/scf con RB/scf.

Se comprueban valor finito 0<Bg<=1, p/T idénticos al estado consultado y estándar idéntico al fluido (14.65 psia/60 °F). La comparación es exacta tras validar números int/float finitos, excluidos bool; sin tolerancia que oculte una base diferente. Metadatos inconsistentes se rechazan **antes** de invocar transporte bajo Pb. Es una garantía formal sobre declaraciones, no prueba de que el dato corresponda realmente al gas de la muestra: identidad/composición, medición/EOS, Zsc y la procedencia siguen a cargo del llamador. La API no infiere gas ideal, Bg, Z ni información de campo.

Bajo Pb Bg es obligatorio; en Pb y arriba debe omitirse (`None`). No se acepta siquiera un Bg válido que esa rama no use. El resultado incluye una copia del registro validado, o None. Ningún objeto de salida comparte diccionarios con las entradas; la llamada no las modifica.

## Intersección y ramas

Ventana operativa explícita heredada, **no rango de calibración**: T100–175 °F; p y Pb correlacionado130–5000 psia; API16.5..<45; gravedad de gas aire=1 .59...95; Rsb20–1425 scf/STB; petróleo negro declarado. Deben además resultar co>0 y K>0 donde corresponda. El estándar y las unidades son los de #68. `oil` asigna la fase de `OilState` según p<Pb, p==Pb o p>Pb, con comparación exacta respecto del Pb correlacionado.

La implementación llama a `bubblepoint_pressure` y `oil_transport` públicos. Este último compone Standing inferior, co de Martin inferior y viscosidades documentadas. Arriba se usa co=K/p e integración Bo=Bob*(Pb/p)^K de #73, **no** la rama de co constante de #68 ni la sustitución co(p)*(p−Pb).

Salidas nuevas junto a todos los valores/etiquetas de #73:

| Campo | Bajo Pb | En Pb / arriba |
| --- | --- | --- |
| `derivative_side` | `saturated_local` | `undersaturated_right_limit` / `undersaturated_local` |
| `compressibility_definition` | `martin_effective_with_gas_release` | `negative_log_bo_derivative_fixed_rsb` |
| `solution_gor_derivative_scf_stb_per_psi` | Rs/[.83*(p+25.48)] | 0 |
| `formation_volume_factor_derivative_rb_stb_per_psi` | (dBo/dRs)*(dRs/dp) | −co*Bo |
| `negative_log_bo_derivative_per_psi` | −(dBo/dp)/Bo | co |

Con r=sqrt(g/(141.5/(131.5+API))), dBo/dRs=.000144*(Rs*r+1.25*T)^.2*r. Bajo Pb se mantiene la identidad **co=(Bg*dRs/dp−dBo/dp)/Bo**: co es positiva aunque −dlogBo/dp sea negativa. No se llama a ambas cantidades una misma derivada. Co y derivadas pueden saltar en Pb; allí se devuelve y etiqueta el límite derecho sin solicitar Bg. Rs/Bo/mu son continuas algebraicamente en la unión. No se promete continuidad de las derivadas ni una co izquierda sin Bg de ese estado.

## Errores y verificación

Se conserva `OilEquilibriumError` con `code`/`field` de #68/#73. Códigos nuevos: `MISSING_GAS_VOLUME_FACTOR`, `INVALID_GAS_VOLUME_FACTOR`, `UNUSED_GAS_VOLUME_FACTOR`, `GAS_STATE_MISMATCH`. Unidades/estándar/números/dominio reutilizan sus códigos existentes, con campo `gas_volume_factor.<nombre>` cuando aplica. Orden: fluido y Pb, presión/intersección, fase, metadatos Bg, transporte y derivadas. No hay resultados parciales, reparaciones de signo ni datos faltantes rellenados.

[Fixture sintético](cases/pvt-oil-checked-state.json): tres fluidos (T/API/g/Rsb=100/25/.65/300, 150/35/.75/600, 175/40/.9/900) con p=0.5/0.999/1.001/1.2 veces Pb; Bg=.003 RB/scf es una hipótesis externa inventada a cada estado inferior, **no** un gas ideal implícito ni una medida. Oráculo independiente Decimal de 80 dígitos de las ecuaciones e integral declaradas, usando las presiones binary64 realmente suministradas; tolerancia relativa 3e-12. Estos doce puntos son el dominio sintético cotejado, no una certificación de toda combinación dentro de la ventana.

Pruebas por la API nueva: igualdad de valores previos con #73; ambos lados de Pb y continuidad a un ULP; etiquetas y salto de co; derivadas contra diferencias centrales en 1000/4000 psia; balance de Martin; error de p de un ULP; metadatos, volumen, unidades y estándar erróneos rechazados antes del backend; números inválidos/no finitos, ceros/negativos, Bg faltante/no utilizado; intersección, fase y co no positiva; ausencia de mutación y aliasing. Verificación final sobre wheel instalada sin dependencias, Python -I fuera del checkout; SHA/digest/suite en PR.

## Evaluación del contrato y límites

**Sí satisface un contrato acotado de correlaciones documentadas y estado condicionado**, dentro de la intersección propia, las ramas nombradas, positividad y declaraciones externas verificadas. Hace utilizables ambos regímenes sin ambigüedad formal de Bg y sin cambiar #73. No demuestra el contrato más amplio de correlaciones empíricamente cotejadas para muestras reales: esa parte sigue pendiente según #91. No se modifica TODO ni se afirma cierre empírico general.

La fuente y su auditoría están vinculadas en [#91](pvt-oil-reference-checks.md) y las fichas previas: persisten las bases originales de Standing no verificadas por completo, rangos primarios ausentes de algunas ramas y ausencia de un ejemplo primario conjunto contra laboratorio. No se han añadido límites primarios ni ajustado coeficientes. Los chequeos de metadatos no calibran las ecuaciones y no justifican exactitud experimental, multifase, hidrocarburos volátiles ni un modelo de campo.
