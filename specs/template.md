# <identificador de capacidad>

## Estado y alcance

Indicar estado del contrato y de la implementación por separado, capacidad del inventario, objetivo y límites. Señalar explícitamente si forma parte del primer porte. Una ficha no marca la capacidad como terminada.

## Entradas

Definir cada campo, tipo, obligatoriedad, forma, unidades, dominio numérico y convenciones de orden. Para series: calendario, intervalo, huecos y fechas. Para geometría: CRS, coordenadas y orientación. No inferir unidades ni metadatos ocultos.

## Reglas

Precisar operación, parámetros, valores ausentes, ceros, extremos, igualdad o tolerancia, orden de validación y determinismo. Explicitar decisiones que cambien el resultado. No depender de estado de sesión.

## Salidas

Definir forma, metadatos conservados, unidades y precisión. Describir si el fallo es total o parcial y cómo se identifica un rechazo.

## Rechazos

Enumerar códigos estables y condiciones, incluidos datos no finitos e incompatibilidades cuando correspondan. Distinguir errores de entrada de resultados ausentes válidos.

## Casos sintéticos y aceptación

Enlazar JSON autocontenido con identificadores únicos, entradas explícitas, resultado esperado o código de rechazo. Incluir casos nominales, límites y rechazos. Declarar comparación numérica, procedimiento reproducible y qué se verificó realmente. No sustituir un resultado esperado por la misma implementación que se pretende validar.

## Fuentes y decisiones

Citar fuentes públicas si se usan y registrar las decisiones nuevas del contrato. Usar datos sintéticos; no introducir dependencias de formatos o ejecutables ajenos al proyecto.
