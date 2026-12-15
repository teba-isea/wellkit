# Registro de decisión de Wellkit Lab

[English](study-record.md) · **Español** · [Wellkit Lab](README.es.md)

Copia el bloque de registro a la carpeta local del estudio. Completa la
pregunta, la evidencia mínima y la condición de parada antes de puntuar.
Usa el [catálogo](../specs/catalog.toml) para encontrar el contrato y las
pruebas vigentes. Si un estudio previo ya responde la pregunta, enlázalo
y usa su resultado para decidir.

## Elige qué decisión puede cambiar

| Decisión | Evidencia que puede cambiarla |
| --- | --- |
| Validar un cálculo o admitirlo como método explícito | Fuente o derivación, unidades, dominio, resultado y rechazos verificables desde una instalación limpia. Fija un caso independiente para cada fallo que cambie el comportamiento. |
| Ofrecer un modelo entrenado en un dominio | Compara con la referencia vigente y una simple. Congela entrenamiento, selección y pronósticos antes de ver etiquetas. Confirma el efecto práctico, sesgo y pérdidas grandes con grupos y fechas acordes al dominio. |
| Cambiar un método predeterminado o usarlo para decidir en Flucto | Verifica el flujo completo con usuarios y datos autorizados. Mide el beneficio en la población objetivo, cobertura de emisión, coste de errores, abstenciones y esfuerzo de revisión. |

Una mejora de cobertura puede resolver el problema aunque el error de los
pronósticos comparables permanezca igual. Para métodos opcionales, documenta
cuándo se pueden usar y conserva las condiciones de uso como entradas explícitas.
Un resultado por cohorte mantiene ese alcance. Un cálculo numérico de presión,
una comparación de integrales y una evaluación de predicción de petróleo
responden a preguntas distintas.

## Comprueba lo suficiente antes de invertir

- **Inspecciona una muestra pequeña de la fuente.** Verifica identidad y unidades, un historial antes del corte y el primer y último mes objetivo. Para una emisión fechada, comprueba cuándo se conocía cada versión. Registra si la publicación se simula y qué comparación sigue siendo válida. Un panel agregado puede servir para otra pregunta. Conserva ausencias y ceros por separado.
- **Registra la exposición previa al panel.** Identifica por separado coincidencias de pozos, grupos y períodos con entrenamiento, diagnóstico, calibración y confirmación. Especifica qué dimensiones son nuevas. Declara qué resultado queda pendiente si faltan objetivos o períodos independientes. Usa el [diseño de pronósticos](production-forecasting.es.md) para puntuar a cortes comparables.
- **Gasta según la decisión.** Fija intentos y un presupuesto observable de tiempo o cómputo. Empieza con una referencia simple y un contraste capaz de cambiar la decisión. Reutiliza lectores, fuentes y evaluadores. Delega extracción o comprobaciones repetitivas cuando cueste menos que hacerlas dos veces. Registra el coste real disponible, incluida la intervención humana cuando sea relevante.
- **Conserva las condiciones de aceptación.** Fija las reglas fuera del candidato. Si un fallo revela un hueco en la prueba, conserva el resultado original y añade el caso que lo reproduce. Valida ese caso con un oráculo independiente. Una revisión del protocolo vuelve a medir la misma base antes de juzgar el candidato. Si cambia el objetivo, abre una comparación distinta y conserva la decisión anterior.

## Cierra con una acción

Usa **adoptar en un dominio**, **ofrecer como opción explícita**, **conservar
como experimento**, **descartar** o **bloqueado por evidencia faltante**. Registra
qué cambio procede y qué dato podría reabrir la pregunta. Si un criterio falla
o el coste se agota, deja un resultado negativo reproducible. El siguiente
estudio necesita una decisión nueva o evidencia que pueda cambiar la anterior.
Para incorporar una corrección, enlaza la prueba que falla sin el arreglo y
el contrato actualizado en el PR.

```markdown
# Nombre del estudio

## Antes de puntuar
- Decisión, responsable y efecto mínimo útil
- Método actual, referencia simple y cambio propuesto
- Fuente, permiso, identidad, unidades, versiones al corte y seguimiento
- Solapamiento previo por identidad, grupo y fecha. Reserva que se mantiene cerrada
- Huellas de candidato, evaluador y datos. Métrica, pérdidas toleradas y tratamiento de ausencias
- Límite de intentos y coste. Condición de parada

## Al cerrar
- Resultado emparejado, cobertura, peor deterioro y dominio
- Verificación independiente y comando de reproducción
- Coste observado y diferencias frente al plan
- Decisión, corrección, evidencia pendiente y condición para reabrir
```

Guarda los errores, objetivos, archivos de terceros y variantes en el
laboratorio local. Comparte la decisión y el caso sintético que permite
revisarla según las [reglas de exportación](README.es.md#interpretar-y-compartir).
