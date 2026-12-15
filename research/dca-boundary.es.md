# DCA-007 · ¿Cuándo importa la frontera exterior?

[English](dca-boundary.md) · [Referencia](../evaluation/dca_boundary.py) · [Volúmenes finitos](../evaluation/check_dca_boundary.py) · [Pruebas](../tests/test_dca_boundary.py)

Este banco sintético separa dos preguntas. ¿Cuándo se distingue un yacimiento cerrado de uno infinito? ¿Cuándo basta una exponencial para describir la tasa y su declinación? La respuesta depende de la resolución. Un buen pronóstico de [DCA-005](dca-selection.es.md) por sí solo no acredita el régimen físico.

## Reproducción

Usa el entorno nuevo del wheel con Python 3.11 de la [guía del laboratorio](dca.es.md) desde el repositorio de confianza. Solo este estudio necesita SciPy y NumPy. Guarda la salida en un directorio local nuevo.

```sh
py="$work/env/bin/python"
uv pip install --python "$py" scipy==1.15.3 numpy==2.2.6 pytest==9.2.0
"$py" -I -m pytest -q -W error --import-mode=importlib evaluation/check_dca_boundary.py tests/test_dca_boundary.py
"$py" -I evaluation/dca_boundary.py > "$work/boundary.json"
```

Conserva la huella del wheel, versiones, revisión y verificaciones junto al informe. La suite habitual comprueba la aritmética de los diagnósticos. Ejecuta el comando explícito para la simulación independiente. El protocolo `wellkit-dca-boundary-v1` usa controles sintéticos.

## Problema físico y derivación

Anillo horizontal homogéneo, fluido monofásico ligeramente compresible, flujo de Darcy, presión inicial uniforme y propiedades constantes. Desde el instante cero se impone una presión de fondo menor y constante en un pozo de radio finito. Se excluyen daño, almacenamiento de pozo, inyección, gravedad y cambios de fase. Véanse [Van Everdingen y Hurst, sección VII](https://doi.org/10.2118/949305-G) y [Fetkovich](https://doi.org/10.2118/4629-PA). Con entradas coherentes en SI, los resultados siguientes son adimensionales.

- r = radio / r_w, R = r_e/r_w, t = kT/(φ μ c_t r_w²), x = t/(R−1)². T es el tiempo transcurrido en segundos. Se escala con el cuadrado del ancho del anillo para comparar la difusión entre radios.
- u = (p−p_wf)/(p_i−p_wf). Se resuelve u_t = (r u_r)_r/r con u(r,0)=1, u(1,t)=0 y u_r(R,t)=0. Esta variable es el complemento del [abatimiento de Wellkit](../specs/pvt-aquifer-finite-sealed.md). La referencia infinita conserva u→1 al infinito.
- q = u_r(1,t), C = (R²−1)/2 y W = ∫₁ᴿ r(1−u)dr. Por conservación W′=q y W→C. Son tasa instantánea y extracción acumulada adimensionales en condiciones de yacimiento.

Para cada raíz positiva a de Y₀(a)J₁(aR)−J₀(a)Y₁(aR)=0 se toman λ=a² y F(r)=π[J₀(a)Y₀(ar)−Y₀(a)J₀(ar)]/2. El [wronskiano](https://dlmf.nist.gov/10.5.E2) da F′(1)=1. Al integrar la ecuación de autovalores se obtiene ∫rF dr=1/λ sobre el anillo. La [integral del producto de Bessel](https://dlmf.nist.gov/10.22.E5) da ∫rF² dr=(R²F(R)²−1/λ)/2. Proyectar la condición inicial u=1 da A=2/[(aRF(R))²−1].

Así q=Σ A exp(−λt) y W=C−Σ A exp(−λt)/λ. Se recorre a(R−1) en incrementos de π/8, se refinan los cambios de signo con el método de Brent y se retienen 48 modos. Se comparan 24 y 48 modos en nueve tiempos con tolerancia relativa 10⁻⁸. La comprobación se limita a la malla fijada y no acota uniformemente la singularidad inicial de la tasa.

## Dos diagnósticos

Usa R en {10,30,100,300}, 0,01 ≤ x ≤ 10. El tiempo t queda dentro del [dominio radial infinito público](../specs/fetkovich-radial.md). Se comprueba el orden en los puntos muestreados y se resuelven ambos cruces por separado. Un cruce nulo indica que el intervalo no encerró el umbral.

1. El efecto es detectable cuando E = 1−q/q∞ alcanza ε. La referencia infinita es un contrafactual conocido en el experimento.
2. La aproximación tardía se admite cuando L = max(1−q₁/q, (−d ln q/dt)/λ₁−1) cae hasta ε. Aquí q₁ es el término más lento. La declinación logarítmica instantánea promedia las constantes de decaimiento ponderadas por tasa. Los modos rápidos pueden alterar la pendiente incluso cuando aportan poco caudal.

Se usa 1 % como resolución sintética y 0,5 %, 2 % y 5 % para sensibilidad. Al 1 % se detecta primero la frontera en los cuatro radios. Al 5 % se invierte el orden. Si ambas aproximaciones son admisibles, informa el solapamiento. Los umbrales no fechan una transición física única.

## Controles y límites

El cálculo independiente integra conservación local mediante Radau con 64, 128 y 256 celdas logarítmicas. El flujo usa el gradiente en coordenada logarítmica. La media celda interior duplica la conductancia y la cara exterior está sellada. Se integra el flujo interior como estado adicional y se compara con el almacenamiento perdido con tolerancia 10⁻⁸ de C. Se estrechan tolerancias temporales relativa/absoluta de 10⁻¹⁰/10⁻¹² a 10⁻¹²/10⁻¹⁴ y se exigen cambios relativos inferiores a 10⁻⁵. En cada radio los errores relativos máximos de q y W deben disminuir con cada refinamiento y caer por debajo de 5×10⁻⁴, diez veces menor que la resolución más exigente. Son controles de los puntos de malla. No acotan la incertidumbre de los tiempos de cruce.

Por separado se contrasta W con la API pública instalada en nueve puntos de R=1,5–3 usando su tolerancia absoluta más relativa por defecto. El dominio público permanece intacto. [Ehlig-Economides, tabla B.2, p. 88](https://pangea.stanford.edu/ERE/pdf/pereports/PhD/Ehlig-Economides79.pdf#page=96) permite contrastar tasa y acumulado sin daño. [Pywaterflood](https://github.com/frank1010111/pywaterflood/blob/e782366e7dbb9737dc42dce80c69f1ba774a0b1d/python/pywaterflood/aquifer.py#L124) (BSD-2-Clause) comparte el espectro radial finito. La [aproximación de PyReservoir](https://github.com/yohanesnuwara/pyreservoir/blob/66b3aefe37413c19761598b8b7eefcd4debbb47e/welltest/wellflo.py#L48) (MIT) carece del comportamiento tardío de almacenamiento finito. Se revisó su código sin importarlo ni usarlo como evidencia de campo.
