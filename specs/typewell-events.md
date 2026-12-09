# Relleno de eventos numéricos: evidencia pendiente

## Estado

La capacidad de TODO.md línea 27 en la base
`ccf407d892ef1231eb63a18408c25ac2774be57e` permanece abierta:
`- [ ] Relleno de eventos numéricos en el alcance mensual documentado.`
No se añade events.py ni una API provisional. El bloqueo es de definición de
contrato, no de acceso al motor de pronóstico independiente.

## Cotejo y alcance que no puede afirmarse

El repositorio no contiene una guía ni contrato identificable de DATE-AND-FILL.
La búsqueda de ese término exacto y variantes en web tampoco permitió localizar
una fuente verificable que defina sus entradas, reglas y salidas. La búsqueda en
historial visible del usuario no aportó una referencia. No se considera una
búsqueda sin resultados como prueba de que la guía no existe.

Se consultó [OFM User Guides, Tutorials, and Examples (2014), copia accesible](https://studylib.net/doc/25217442/338983112-261734700-userguides-tutorials-examples-ofm-201...)
(sección Stacked Graphics, páginas 259–261). Esa sección distingue interpolación
lineal entre puntos de arrastre del último valor. No identifica ni define un
contrato DATE-AND-FILL ni basta para atribuirle reglas de eventos numéricos.
No se copian código, tablas ni datos del proveedor.

Interpolación entre dos observaciones, arrastre de un estado anterior, búsqueda
de un estado siguiente, sustitución por constante y generación de filas de
calendario son operaciones distintas. Su coincidencia en un caso no establece
paridad general. Tampoco hay evidencia para convertir a cero un valor
condicional, desconocido o fuera de vigencia. No se implementa ninguna de esas
operaciones bajo el nombre DATE-AND-FILL por inferencia.

## Evidencia necesaria para continuar

Hace falta una guía/URL o contrato verificable que identifique el producto,
versión y sección DATE-AND-FILL y delimite, al menos: representación de eventos
numéricos y completaciones; vigencia; fechas de evento intramensuales; método(s)
de relleno; extremos; null/condicionales/cero; duplicados y orden de eventos;
resolución mensual y unidades. Los casos de aceptación serán nuevos y
sintéticos, derivados solo del alcance fundamentado. Hasta entonces no se marca
la capacidad completa ni se prueba un comportamiento inventado.
