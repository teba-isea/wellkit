# Cotejo de referencias de petróleo (#68/#73)

## Resultado y evidencia primaria

Esta revisión **no valida empíricamente** Pb/Rs/Bo/co/viscosidad. En las fuentes accesibles revisadas no se obtuvo un ejemplo de petróleo que reuniera todas esas propiedades, ambos lados de Pb, identidad de la muestra y Bg con estado/base trazables. Observaciones elegibles para un error contra laboratorio: **0**; error empírico: **no calculable**, nunca cero. No se cierra ninguna capacidad ni se ajustan coeficientes.

Fuente revisada: W. D. McCain Jr. (1991), [SPE 18571-PA](https://doi.org/10.2118/18571-PA), [copia pública TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf), SHA256 `eef2e2e679e3cf56b9c73d656164d659def29559a282bbae347fe06ecc6582dd`. Se renderizaron e inspeccionaron visualmente las siete páginas, impresas 266–272; el PDF escaneado carece de texto extraíble útil. No se distribuyen PDF, imágenes ni filas medidas.

McCain es fuente primaria de su evaluación comparativa; atribuye las correlaciones a otros autores. En p.266, ecuaciones 2–5, el límite térmico declarado es 325 °F. En p.267, ecuación 14: datos de 5–58 °API y 60–175 °F; ecuaciones 15–17: datos hasta 295 °F/5250 psig; ecuaciones 11 y 18–19: hasta 9500 psig, sin intervalo térmico informado. Advierte subestimación de co superior, hasta 50% a presiones altas, y estimaciones de viscosidad de orden de magnitud. P.268, ecuaciones 31–32, explicita gas seco y estándar 14.65 psia/60 °F; p.271 distingue °F/°R según ecuación y define p absoluta. Las tablas visibles no contienen un ejemplo de aceptación de petróleo completo; la tabla 1 es nomenclatura de agua.

También se localizaron las publicaciones originales [Beggs–Robinson, SPE 5434-PA](https://doi.org/10.2118/5434-PA) y [Vazquez–Beggs, SPE 6719-PA](https://doi.org/10.2118/6719-PA). Sus páginas públicas bibliográficas/resúmenes no resolvieron el ejemplo conjunto. No se presenta ese acceso como inspección de sus PDF completos. La búsqueda no demuestra inexistencia de ejemplos en toda la literatura. Sigue pendiente verificar directamente las bases de separación y estándar originales de Standing; no se asimila la base del gas de McCain a toda su calibración original.

## Dominio que realmente se sostiene

La intersección implementada sigue siendo una **ventana operativa**, no un nuevo rango empírico: T100–175 °F, p130–5000 psia, Pb correlacionado130–5000 psia, API16.5..<45, gravedad .59...95 y Rsb20–1425. Véanse los contratos de [equilibrio](pvt-oil-equilibrium.md) y [transporte](pvt-oil-transport.md). Que un estado pase esos límites no acredita validez para una muestra real. No se han establecido rangos conjuntos primarios de todas las ramas ni exactitud de campo.

#68 requiere co constante suministrada sobre Pb; #73 integra su co=K/p. Por ello sus Bo superiores no deben cotejarse como si fueran idénticos. Bajo Pb, co de #73 emplea la identidad de Martin con Bg, no una medida independiente. La viscosidad muerta es una referencia a temperatura del yacimiento/una atmósfera, distinta del estado vivo y del estándar volumétrico.

## Procedimiento reproducible y errores agregados

El [fixture nuevo](cases/pvt-oil-reference-checks.json) contiene exclusivamente 12 estados inventados: tres fluidos por cuatro presiones, 0.5/0.999/1.001/1.2 veces Pb. El [test](../tests/test_pvt_oil_reference_checks.py) invoca las APIs públicas de ambos módulos. Un oráculo Decimal de 80 dígitos, sin invocar esas APIs, evalúa las expresiones publicadas y la integral K/p. Las presiones del oráculo son exactamente los inputs binary64 utilizados. Para #68 superior se declara co=1e-5/psi constante; no se sustituye co(p) local.

Para los seis estados inferiores, se construye **gas ideal sintético**, Z=Zsc=1 explícitos: Bg=(T+459.67)/519.67 * 14.65/p * (1728/9702) RB/scf. La conversión exacta es 42 galones US por barril. No es un EOS de gas real, una correlación basada en gravedad ni una propiedad inferida de campo. Cada Bg lleva presión, temperatura, ambas condiciones estándar y unidad, contrastadas antes de suministrar el valor. Se prueban cinco discordancias de estado/base/unidad. Ese control pertenece al procedimiento de prueba: la API existente solo recibe valor/unidad y **no puede detectar procedencia o metadatos erróneos**. Un futuro cotejo medido debe aportar esos datos independientemente, incluidos Zsc y definición de volumen estándar.

Error relativo máximo observado frente al oráculo, 12 evaluaciones por propiedad (no error contra laboratorio):

| Propiedad/API | Máximo relativo |
| --- | ---: |
| Pb | 4.980e-16 |
| Rs transporte / equilibrio | 7.028e-16 |
| Bo transporte | 2.107e-16 |
| co transporte | 6.877e-16 |
| viscosidad muerta | 5.483e-16 |
| viscosidad viva | 8.794e-16 |
| Bo equilibrio | 1.331e-16 |

Se informan cotas redondeadas hacia arriba de la ejecución de referencia; aceptación portable 3e-12. Los resultados sostienen coherencia algebraica y precisión numérica en esos estados sintéticos, sin calibración ni garantía en toda la ventana. Reproducción: suite unittest sobre wheel instalada, desde fuera del checkout con Python -I; SHA, digest y resultado completo en el PR. No hay cambio de código productivo, infraestructura, dependencias o TODO.
