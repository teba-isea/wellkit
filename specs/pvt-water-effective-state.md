# Estado de agua con Cw efectivo bajo Pb

## Alcance y fuente

`petro_methods._kernels.pvt.water_effective_state` articula las API de #21, #79 y #84 sin
modificarlas. Usa [McCain1991, SPE18571](https://doi.org/10.2118/18571-PA),
[original público TAMU, p270, Eqs59–61](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
Se verificó visualmente: el texto permite estimar el primer término de Eq60 con
Eq59; el segundo usa Bg/Bw y la derivada de Rsw corregida por salinidad.
La precisión bajo Pb se describe como desconocida y de orden de magnitud.
No se adopta la estimación de Bg mediante gravedad de gas propuesta allí.

Para volúmenes/densidades y bases véase [#79](pvt-water-equilibrium.md);
para viscosidad Kestin y su fuente primaria véase [#84](pvt-water-state.md).
No se añade correlación, ajuste, dependencia, dato de campo ni código de proveedor.

## API y datos declarados

```python
from petro_methods._kernels.pvt.water_effective_state import GasVolumeFactor, effective_state

bg = GasVolumeFactor(
    value=0.0012, unit='RB/scf', temperature_f=220, pressure_psia=2000,
    standard_temperature_f=60, standard_pressure_psia=14.65,
    volume_basis='dry_gas_at_row_over_standard_dry_gas',
)
state = effective_state(
    temperature_f=220, pressure_psia=2000, bubble_point_psia=3000,
    salinity_weight_percent=10,
    salinity_basis='wt_percent_mccain_stock_density',
    viscosity_basis='methane_free_nacl_surrogate', gas_volume_factor=bg,
)
```

Todos los argumentos de `effective_state` son obligatorios y solo por nombre.
`GasVolumeFactor` es un registro inmutable validado al entrar a esa función:

- Valor finito positivo, unidad exactamente `RB/scf`: barriles de **gas** a p/T
  de la fila por pie cúbico estándar de gas seco. No volumen de agua o mezcla,
  gas húmedo, ft3/scf ni m3/m3. No se convierten unidades automáticamente.
- T y presión de evaluación deben coincidir exactamente con la fila, sin
  tolerancia que permita reutilizar Bg de otra condición. Presión en psia,
  nunca psig. La metadata declara la procedencia; no puede detectar una etiqueta falsa.
- Base estándar exactamente 60 F y 14.65 psia, la misma de Rsw y del barril de
  agua de Bw. No se normalizan 14.7 psia, 1 atm, 15 C ni otras referencias.
- El llamador proporciona Bg del gas pertinente al equilibrio de Rsw; esta API
  comprueba metadata, no composición, medición, modelo ni plausibilidad de campo.
  No predice Pb, gas ideal, Z, gravedad o una EOS incompleta.

Sobre/en Pb se exige `gas_volume_factor=None`; un Bg sobrante se rechaza.
Bajo Pb es obligatorio el registro completo. Una propiedad externa explícita
no cuenta como recuperación de una correlación de gas faltante.

## Dominio conjunto y regímenes

T=200–250 F; p y Pb=1000 psia hasta 30 MPa absolutos (~4351.13 psia), inclusive.
Se heredan las restricciones de #79/#84: 0–26 wt% **NaCl** y conversión de stock
<=200000 mg/L para Osif, además de molalidad <=5.4 mol/kg H2O para Kestin.
El porcentaje no es ppm ni mg/L; la conversión stock usa la densidad de #79.

Un rectángulo conjunto no vacío, más conservador, es **200–250 F, p/Pb entre
1000–4000 psia, S entre 0–15 wt%**. Sus temperaturas son 93.333–121.111 C,
presiones 6.895–27.579 MPa y salinidad stock hasta 166529.26 mg/L; la molalidad
máxima es menor de 3.020 mol/kg H2O. Por tanto cruza los límites de Bw, Rsw,
Osif y Kestin en ambos regímenes. Se prueban vértices e interiores.

Bajo Pb se obtiene Bw/rho/Rsw saturados a p con #79. Se evalúa #84 con una
**referencia de componente** Pb_ref=p para reutilizar Osif a p y Kestin. Esto
no sustituye el Pb físico suministrado: solo calcula el término líquido que
McCain autoriza usar bajo Pb. El resultado conserva el Pb físico y se ensambla
mediante la API pública de #21:

```
Cl = 1/(7.033*p + .5415*S_mgL - 537*T + 403300)
Cw_effective = Cl + (Bg/Bw)*(dRsw/dp)_T
```

Cl es una aproximación de la compresibilidad del componente líquido; **no** es
la derivada total del Bw saturado de Eq49 que también se devuelve. El Cw efectivo
incluye liberación de gas y tampoco es −d ln(Bw_saturado)/dp. Se mantienen las
correlaciones empíricas separadas; no se promete una EOS termodinámica conjunta.

En/sobre Pb se delega íntegramente a #84: Rsw queda fijo en Rsw(Pb), Bw/rho
siguen la rama líquida integrada desde Pb. Allí Cl coincide con −d ln Bw/dp.
En Pb se devuelve el valor líquido **por la derecha**. No se aplica Eq60 en la
igualdad ni se fuerza continuidad de compresibilidades. Los valores Bw/rho/Rsw
sí conservan la frontera de #79.

La salida inmutable `WaterEffectiveState` contiene `equilibrium` (#79), Cl y Cw
(ambos psi^-1), `compressibility_kind` (`effective_below_pb`,
`liquid_right_at_pb` o `liquid_above_pb`), viscosidad cP, molalidad, Pb físico y
el registro Bg suministrado (None sobre/en Pb). Conserva etiqueta explícita de
viscosidad `methane_free_nacl_surrogate`: consentimiento obligatorio, sin efecto
de metano disuelto ni promesa de otras sales.

## Unidades, ejemplos y verificación independiente

Dimensionalmente `(RB/scf)/(RB/STB)*(scf/STB/psi) = psi^-1`. El volumen relevante
es el barril de gas en Bg y el barril de agua en Bw, ambos a p/T de la fila;
los denominadores estándar coinciden con Rsw. Las pruebas repiten la cancelación
en SI usando m3 y Pa, sin introducir una EOS. El cálculo es isotermo: no produce
energía, entalpía o balance térmico ni requiere una conversión de energía.

Fixture sintética de cuatro estados con Decimal de 65 dígitos, sin imports del
módulo: diferencias simétricas de Rsw y cuadratura de punto medio con 20000 celdas
para la integral de Cl (en vez de la primitiva log1p de producción).
Tolerancia relativa 2e-12 para la fixture y 1e-10 para derivada/unidades.

Con T=220 F, Pb=3000 psia, S=10 wt%:

| p psia | Bg RB/scf | Bw RB/STB | Cl psi^-1 | Cw psi^-1 |
|---|---|---|---|---|
| 2000 | .0012 explícito | 1.04324504722 | 2.79902486553e-6 | 6.18676127929e-6 efectivo |
| 4000 | None | 1.03821622709 | 2.69299859239e-6 | 2.69299859239e-6 líquido |

Las pruebas cubren ambas ramas/Pb, saltos de Cw, continuidad de valores, relación
con las API previas, factor dos en Bg, unidades, registros incompatibles,
no finitos y consentimiento de viscosidad. No son validación de campo.

Rechazos públicos `WaterInputError` con code/field: `INVALID_NUMBER`,
`OUTSIDE_DOMAIN` y errores heredados; además `MISSING_GAS_VOLUME_FACTOR`,
`INCOMPATIBLE_UNIT`, `INCOMPATIBLE_VOLUME_BASIS`, `INCOMPATIBLE_STANDARD_BASE`,
`GAS_STATE_MISMATCH`, `UNUSED_GAS_VOLUME_FACTOR`, `NONFINITE_RESULT`.
No hay resultados parciales; argumentos ausentes/desconocidos dan TypeError.

## Evaluación de la casilla de agua

En el dominio declarado y con los insumos/consentimientos explícitos, #21/#79/#84
y este ensamblaje cubren las cinco propiedades solicitadas, Bw/rho/Rsw/Cw/mu,
en ambas ramas. Esto satisface «Correlaciones PVT de agua en los dominios
cotejados» **como contrato de correlaciones aproximadas acotadas**, no como cierre
termodinámico autónomo o paridad legacy. No se modifica TODO ni catálogo.

Exclusiones: predicción de Bg/Pb/composición, viscosidad con gas disuelto,
soluciones de otras sales o CO2/H2S, vapor/precipitación, gas atrapado o cinética,
energía, balance multifásico, extrapolación y rangos ajenos al contrato.
Cl bajo Pb es la aproximación publicada, no una derivada ajustada para hacer
coincidir Eq49; el ensamblaje efectivo conserva su incertidumbre publicada.
