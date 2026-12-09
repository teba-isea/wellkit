# PVT de agua: delimitación pendiente de evidencia independiente

## Estado y alcance

Contrato bloqueado; implementación no iniciada. La línea candidata del inventario es:

```text
- [ ] Correlaciones PVT de agua en los dominios cotejados.
```

Esta ficha no cubre ni permite marcar esa casilla. No se proporciona una API numérica
sin identificar primero las correlaciones y sus dominios. No hay declaración de
paridad con otro producto.

## Evidencia de alcance consultada

Se consultaron exclusivamente el [README de pvt-oil-water](https://github.com/teba-isea/ofm-recovery/blob/main/pvt-oil-water/README.md)
(blob `0859f71b6599d834479edaed02b9e6a1815b584b`) y su
[contrato de API](https://github.com/teba-isea/ofm-recovery/blob/main/pvt-oil-water/docs/imported-oil-water-api.md)
(blob `5328f596050c0ee22afddc90ba2bdfc5a0fc6c2c`). No se consultaron
implementaciones, tablas de constantes, datos de cotejo ni binarios del proveedor.

| Magnitud mencionada | Selectores documentados | Dependencias de alcance |
|---|---|---|
| Gas disuelto, Rsw | 0–2 | Identidad de correlaciones y condiciones estándar pendientes |
| Factor volumétrico, Bw | 0–1 | El README limita Bw0 a T >= 100 °F y menciona pruebas de Bw1 entre 32 y 99.99 °F; no define un dominio completo |
| Densidad | 0 | Base de salinidad y estado de referencia pendientes |
| Viscosidad | 0–3 | Identidad y dominio de cada correlación pendientes |
| Compresibilidad, Cw | Sobre/en Pb: 0–2; bajo Pb: 0–1 | Depende de Bw seleccionado, Pb efectivo y propiedades del gas bajo Pb |

Los selectores son identificadores del sistema examinado, no nombres de publicaciones.
El contrato documenta comparaciones a presiones en psi a ambos lados de Pb y en Pb,
pero no especifica la base absoluta/manométrica para una nueva API. El README menciona
60 °F y 14.7 psi como condiciones estándar de sus ejemplos, y salinidades numéricas
sin unidad explícita en el resumen. Eso no basta para fijar unidades, composición de
sal, referencia volumétrica o dominios científicos de cada correlación.

## Contraste con fuentes primarias

[McCain, Reservoir-Fluid Property Correlations—State of the Art, SPE-18571-PA (1991)](https://doi.org/10.2118/18571-PA)
es una publicación primaria cuyo resumen incluye propiedades del agua de formación.
El resumen público consultado no aporta las ecuaciones ni identifica los selectores
del inventario. No se extrajeron coeficientes ni dominios de esa referencia.

La [formulación IAPWS 2008 de viscosidad del agua ordinaria](https://iapws.org/technical-guidance/release/viscosity)
es una referencia primaria independiente para una de las magnitudes, con dependencia
de temperatura y densidad y un dominio propio. Su existencia no demuestra que sea
ninguno de los selectores 0–3 ni permite sustituirlos. No se implementa como reemplazo.

## Entradas, salidas y rechazos

No existe todavía un contrato numérico aprobado para entradas o salidas. No se
asignan códigos de rechazo a una API inexistente. La [fixture de delimitación](cases/pvt-water.json)
es JSON interoperable de escenarios sintéticos propuestos, todos bloqueados, sin
resultados numéricos esperados. No constituye una fixture de aceptación numérica.

Para cada subcapacidad se requiere una referencia primaria accesible que identifique
ecuación, constantes, unidades y dominio, y una justificación independiente de su
inclusión en el alcance. Deben definirse presión absoluta, temperatura, salinidad,
estado de gas disuelto, condiciones estándar y rama de saturación, según corresponda.
Después se podrán calcular casos sintéticos con un procedimiento independiente y
fijar tolerancias y rechazos de límites, no finitos y unidades incompatibles.

## Fuera de alcance y verificación realizada

No se implementan petróleo, gas, lectura de archivos PVT, pronósticos, selectores
privados ni integración con software legacy. No se incorporan datos o código del
proveedor. La preparación de un paquete instalado y Python -I solo verifica la base
existente: no puede acreditar una API de agua que no se ha implementado.

La única aceptación aplicable a esta entrega documental es comprobar que la fixture
se puede leer con un lector JSON estándar, que sus identificadores son únicos y que
todos los escenarios están expresamente bloqueados sin oráculos inventados.
