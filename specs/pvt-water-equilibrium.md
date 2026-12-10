# Agua en equilibrio: Bw/densidad saturados y rama líquida integrada

## Resultado de la revisión y alcance

Se revisaron TODO, `water.py` y `pvt-water.md`: #4 aporta viscosidad líquida,
#15 Bw/densidad saturados y #21 Rsw/Cw con sus bases explícitas. Ninguna API
anterior se modifica. El nuevo módulo compone Bw/densidad/Rsw en dos regímenes
con Pb suministrado, incluyendo Bw/densidad subsaturados derivados de la
compresibilidad líquida correlacionada por Osif como la reproduce McCain.

La casilla amplia «Correlaciones PVT de agua en los dominios cotejados» permanece
**parcial**. El subconjunto volumétrico/Rsw aquí definido está verificado, pero
no se entrega una preparación autónoma con todas las propiedades simultáneas:
la viscosidad de #4 está restringida a100–167°F y la ecuación Osif utilizada aquí
a200–270°F; su intersección es vacía. No se extrapola ninguna ni se introduce una
compresibilidad externa para ocultar ese hueco. Cw total bajo Pb todavía requiere
Bg y base líquida coherentes en la API explícita de #21; este módulo no lo predice.

No es una recuperación de una correlación empírica adicional de Bw: la rama
subsaturada es una **integración derivada** de una correlación Cw ya publicada,
anclada al Bw saturado. No se añaden coeficientes ajustados o datos externos,
implementación/datos legacy ni dependencias. No hay viscosidad en esta salida.

## Evidencia primaria comprobada

W.D. McCain Jr. (1991), *Reservoir-Fluid Property Correlations—State of the Art*,
SPE18571, [DOI10.2118/18571-PA](https://doi.org/10.2118/18571-PA),
[PDF público TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
Se inspeccionaron visualmente p269 y p270 (PDF4/5): tabla1, ecuaciones49–59 y
62–65. La definición de volumen/densidad estándar también se verificó en
McCain (1990), *The Properties of Petroleum Fluids*, cap16, pp446–449,
[texto del capítulo](https://ro.scribd.com/document/346492896/Properties-of-Water-Mccain-1990).
Se usan ecuaciones públicas, sin copiar ejemplos experimentales de esas fuentes.

La identidad líquida impresa es `Cw=-(1/Bw)(dBw/dp)_T=(1/rho)(d rho/dp)_T`.
La ecuación59 reproduce Osif; no se afirma lectura de su artículo original:

```
Cw(p) = 1/H(p)
H(p) = 7.033*p + 0.5415*S_mgL - 537*T + 403300
```

T en°F, p absoluta en psia, Cw en psi^-1. La definición y esta correlación,
no una ecuación recuperada de software, justifican la siguiente derivación.

## Derivación y continuidad en Pb

Se declara una salmuera con composición constante e inventario disuelto máximo
correspondiente a Pb. Para p<=Pb la fase líquida está saturada en equilibrio:
se llaman las API públicas de #15 y #21 a la presión p. No se modela el volumen
ni densidad de una mezcla líquido–gas libre. Para p>Pb se mantiene Rsw(Pb) y la
salmuera es subsaturada; su masa/composición líquida fija permite integrar Cw.

Con `B_b=Bw_saturado(T,Pb)` y `rho_b=rho_st/B_b`:

```
I = integral_Pb^p Cw(u) du = ln[H(p)/H(Pb)]/7.033
Bw(p) = B_b*exp(-I)
rho(p) = rho_b*exp(I) = rho_st/Bw(p)
Rsw(p) = Rsw(Pb)
```

Se evalúa I como `log1p(7.033*(p-Pb)*Cw(Pb))/7.033` para evitar pérdida de
precisión cerca de Pb. Se reutiliza la API pública Osif de #21 en Pb, y las API
saturadas existentes. Para p=Pb se escoge la rama saturada y para p→Pb+ I→0;
Bw, rho y Rsw son continuos por construcción. Se verifica también el límite
p→Pb- mediante la rama saturada. No se fuerza continuidad de derivadas ni se
afirma que Cw total saturada sea igual a la líquida en la frontera.

La relación rho*Bw=rho_st conserva la aproximación de densidad de McCain ya
adoptada por #15; no se añade un término de masa de gas ni se presenta como un
balance composicional exacto de todas las fases. Pb lo da el llamador: no se
infiere del petróleo, gas, temperatura o Rsw. Los valores p<Pb significan que
la fase líquida se reequilibra, no que se imponga gas atrapado o sobresaturación.

## Salinidad: conversión elegida, no identidad ppm=mg/L

La tabla1 da `S_mgL=rho_st[g/cm3]*S_wt%*10000`. La nueva API exige confirmar
`salinity_basis='wt_percent_mccain_stock_density'`. Esto declara que se usa la
densidad estándar de la ecuación52 para convertir porcentaje **másico** de sólidos
en mg por litro de salmuera estándar. Se aplica lbm=0.45359237kg y ft=0.3048m:

```
rho_st_g_cm3 = rho_st_lbm_ft3 * 0.45359237/(0.3048^3)/1000
S_mgL = rho_st_g_cm3 * S_wt% * 10000
```

La salida incluye S_mgL. No se usa densidad a condiciones de yacimiento ni una
densidad implícita igual a1. No se aceptan mg/L rotulados como wt%, ni una base
alternativa. La correlación de densidad es parte de esta conversión elegida;
no sustituye un análisis de composición o densidad medido. Las API anteriores
que exigen mg/L conservan su contrato, sin conversiones nuevas o cambios ocultos.

## API y dominio conjunto

```python
from petro_methods._kernels.pvt.water_equilibrium import equilibrium_mccain_osif

for pressure in (2000, 3000, 7000):
    state = equilibrium_mccain_osif(
        temperature_f=220, pressure_psia=pressure,
        salinity_weight_percent=10, bubble_point_psia=3000,
        salinity_basis='wt_percent_mccain_stock_density',
    )
    print(state.regime, state.bw_rb_stb, state.density_lbm_ft3, state.rsw_scf_stb)
```

Todos los argumentos son obligatorios y solo por nombre. Int/float Python finitos,
sin bool, None o texto; valores fuera de dominio se rechazan:

| Campo | Dominio inclusivo y significado |
| --- | --- |
| temperature_f | 200–250°F: intersección con Rsw/saturación y Osif |
| pressure_psia | 1000–10000psia absolutas |
| bubble_point_psia | 1000–5000psia, ancla dentro del dominio de Bw saturado |
| salinity_weight_percent | 0–26g de sólidos por100g de salmuera |
| conversión S_mgL | Además, <=200000mg/L para Osif; no es un dominio rectangular en wt% |

Bajo Pb, p<=Pb<=5000 mantiene la llamada saturada en su rango. Sobre Pb, solo se
evalúa Bw saturado en Pb; su polinomio **no se extrapola** a la presión alta. La
presión alta está cubierta por Osif y por el contrato de Rsw que congela contenido.
El denominador H es positivo en este dominio; no hay polo interno.

WaterEquilibrium es inmutable. Devuelve Bw en RB/STB, densidades líquidas en
lbm/ft³, Rsw en scf/STB, S convertido en mg/L, régimen y procedencia de Bw.
Las bases volumétricas compartidas son 60°F/14.65psia. `regime='gas_saturated'`
para p<=Pb y `'undersaturated'` para p>Pb. bw_model distingue la ecuación49
de `integrated_osif_eq59_from_pb`; no permite confundir derivación y ajuste.
No se devuelve Cw saturada total ni viscosidad fuera de su contrato.

Errores WaterInputError(ValueError) existentes con code/field:

- INVALID_NUMBER: tipo/finitud; se validan T,p,S,Pb en ese orden.
- OUTSIDE_DOMAIN: límites de esos campos; también converted_salinity_mg_l cuando
  la conversión excede200000. Se comprueban todos antes de elegir rama.
- UNSUPPORTED_SALINITY_BASIS: etiqueta distinta de la declaración requerida.
- NONFINITE_RESULT: resultado no representable (protección del evaluador).

Argumentos ausentes/desconocidos producen TypeError; por ejemplo no hay un
external_cw_per_psi ignorado. No se reciben unidades alternativas ni se calcula
Pb o especiación de gas, CO2/H2S, precipitación o vapor.

## Oráculos sintéticos y aceptación

`cases/pvt-water-equilibrium.json` usa Decimal de80 dígitos, expansión polinómica
independiente y `ln H(p)-ln H(Pb)` para integrar, no la expresión de producción
log1p/Cw(Pb). Solo estados nuevos: p bajo/en/sobre Pb con T220°F, S10wt%, Pb3000;
y dos casos adicionales frescos/salinos. Números esperados como cadenas para
portabilidad. La comparación usa 3e-12 relativo/1e-13 absoluto.

Pruebas de API: ambos regímenes, valores adyacentes a Pb, Rsw constante sobre Pb,
rho*Bw, derivadas de log(Bw)/log(rho) contra Cw, integración Simpson independiente
del denominador original, conversión de salinidad, fronteras y rechazos. Se
comprueba que la API de viscosidad siga rechazando T220°F. No se normalizan los
polinomios para forzar valores de referencia o suavizar la frontera.

La exactitud aritmética no es precisión experimental combinada: el Osif reproducido
por McCain no aporta estimación de error; se mantienen las limitaciones de los
contratos heredados. No se valida un fluido real ni se garantizan derivadas
continuas. Falta una correlación líquida de compresibilidad verificada en el rango
de viscosidad aceptado, o una viscosidad a alta temperatura con corrección de
presión primaria cotejada; sigue fuera el ensamblaje autónomo de Cw bajo Pb con Bg.
No se cuenta un Cw externo como recuperación de ninguna de esas correlaciones.

## Verificación de paquete

Suite del checkout; wheel sin deps, venv limpio --no-deps sin system-site-packages,
tests/fixtures copiados fuera del repo y `python -I -m unittest discover -s tests -v`.
Ejecutar también el ejemplo literal con -I, confirmar site-packages, hash del
módulo igual al fuente y Requires-Dist vacío. SHA exacto, digest de wheel y resultados
en el PR. No verificados otros sistemas/Python, composición real, datos de campo
ni paridad con selectores históricos. La casilla amplia sigue parcial.
