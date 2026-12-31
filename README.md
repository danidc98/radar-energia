# Radar energía

Mapa mundial de noticias de energía, análisis propio con dinero ficticio y un modelo que solo da señales si demuestra ventaja con datos que no ha visto. No conecta con ningún bróker y no es asesoramiento financiero.

## Ponerla en marcha en GitHub (gratis en un repositorio público)
1. Sube esta carpeta a un repositorio.
2. **Settings → Pages → Source: GitHub Actions**.
3. **Actions → Radar → Run workflow → `historico`**. Descarga dos años de noticias (unos 70.000 ficheros). Tiene un límite de unas 5 horas; si queda algo pendiente, vuelve a lanzarlo y continúa donde lo dejó. Al terminar entrena y valida el modelo.
4. Desde entonces **predice cada vez que Claude sube una lectura** (de lunes a viernes, cada hora). El horario propio de GitHub es solo un refuerzo: está puesto cada 15 minutos, pero se salta la mayoría. Además hace una predicción diaria a las 06 UTC de lunes a viernes, puntúa tras el cierre y repite la validación cada domingo.

## El motor de Claude (predictor principal)
`noticia → categoría → intensidad (0-3) → pesos → % esperado de cada empresa en 2 horas`

1. **Categorías y pesos iniciales:** `modelo/categorias.json`, escrito por Claude. Cada categoría tiene un patrón de texto, un peso sobre petróleo, gas y activos propios, una duda y una vida en horas.
2. **Aprendizaje:** `radar/motor.py` corrige esos pesos con regresión bayesiana sobre dos años de noticias y bolsa. Con pocos casos manda Claude; con muchos, el mercado. Reaprende cada noche a las 22 UTC y da más peso a lo reciente.
3. **Lectura:** Claude puntúa las noticias (categoría, país, gravedad y sorpresa) y deja `lectura.json` en la rama `claude`. Sustituye al recuento automático en las categorías que ha leído. Caduca a las 12 horas.
4. **Revisión:** Claude estudia `site/data/aprendizaje.json` de la rama `datos` (fallos, titulares sin categoría, pesos) y propone `candidata.json` en la rama `claude`, con un número de versión nuevo. Solo se adopta si mejora a la actual en el examen con datos no vistos. Todos los intentos quedan anotados.

Formato de la lectura:

    {"t": "2026-12-29T07:40:00+00:00", "resumen": "…", "noticias": [{"titular": "…", "pais": "IRQ", "categoria": "ataque_buque", "gravedad": 4, "sorpresa": 0.6}]}

**Resultado del 29-12-2026 (dos años reales):** sin ventaja. +0,013 % por operación (entre −0,20 % y +0,25 %), peor que mirar solo el precio e igual que con noticias de otra semana. Una versión anterior parecía ganar un 0,23 % por operación, pero venía de aperturas falsas de Yahoo en Shell y BP; `intradia.limpia` las descarta.

Las categorías y los pesos iniciales se escribieron conociendo parte de 2025-2026, así que el examen histórico es algo optimista. El juez definitivo es el marcador en vivo.

**Lectura por API (opcional, se cobra aparte):** guarda `ANTHROPIC_API_KEY` en Settings → Secrets and variables → Actions. Lee de lunes a viernes, de 05 a 20 UTC, si hay noticias de gravedad 3 o más, hasta 24 veces al día (`MAX_CONSULTAS_DIA`).

## Gas: del tiempo a la bolsa (la única regla de dirección que ha aprobado)
`superordenador de NOAA → demanda de gas → precio del gas → productoras`

- **Tiempo (`radar/tiempo.py`):** baja la media del conjunto GEFS a las 00 y las 12 UTC, calcula los grados-día de 42 ciudades según el gas que gastan y compara cada previsión con la anterior. En invierno, ese cambio explica el 22 % de lo que se mueve el gas de un día a otro.
- **Regla (`radar/gas.py`):** si UNG abre a más de una desviación típica de su cierre anterior, se entra en EQT, AR, RRC y EXE en la dirección del gas y se sale en el cierre. Neto por operación: +0,41 % (examen 2007-2016) y +0,37 % (examen 2025-2026). Los límites de cada sesión se conocen desde el cierre anterior.
- **Marcador:** `datos/gas_vivo.json`, con dinero ficticio desde el 31-12-2026. Cada operación se anota una vez y no se reescribe.
- **No toques sus números** (90 sesiones, 1 desviación, cuatro empresas, apertura y cierre): si los cambias, los exámenes dejan de valer.

Todo lo probado, también lo que suspendió, está en [estudios/gas.md](estudios/gas.md).

## Por qué no acertaba la dirección con noticias, y qué sí predice
- **La fuente llega tarde.** Un modelo de texto entrenado con los titulares de GDELT sabe qué hizo el Brent 6-12 horas ANTES (correlación 0,09 en desarrollo, t=7; 0,14 en el examen final, t=6) y nada de las 2 horas siguientes (−0,01 y 0,02).
- **Recorrido (`radar/recorrido.py`):** cuánto se moverá cada acción en 2 horas. R² 0,53 con datos no vistos, frente a 0,29 de la media reciente. Usa solo precios: las noticias no lo mejoran.
- **Primeros minutos (`radar/minutos.py`):** estudio con noticias de hora exacta y velas de un minuto. Guarda `ALPACA_KEY` y `ALPACA_SECRET` en Settings → Secrets and variables → Actions y lanza Radar en modo `minutos`. Las reglas de aprobado están escritas en el archivo y se fijaron antes de ver los datos.

## Bolsa en directo
En la pestaña **Bolsa**, pega una clave gratuita de https://finnhub.io/register. Se queda en tu navegador; **no la guardes en el repositorio**. Da en directo las acciones de EE. UU. y las cotizaciones en Nueva York de Shell, BP, TotalEnergies, Eni y Equinor. El resto llega con retraso: cada 15 minutos en GitHub, cada minuto con `python run.py servir`. El plan gratuito es para uso personal.

El directo sirve para seguir precios y tus análisis; no alimenta al modelo.

## En tu ordenador
    pip install -r requirements.txt
    python run.py historico && python run.py precios && python run.py estudiar
    python run.py gas
    python run.py escuchar --siempre     # en otra terminal, cada 15 minutos
    python run.py servir                 # http://localhost:8000

## Piezas
| Archivo | Qué hace |
|---|---|
| `radar/config.py` | Empresas, exposición por país, sensibilidad a petróleo y gas, y reglas de riesgo. **Son estimaciones de partida: revísalas.** `parada_total=True` detiene todas las señales |
| `radar/gdelt.py` | Escucha e histórico de GDELT 2.0 |
| `radar/analisis.py` | Filtro de energía, tipo, gravedad 1-5 y dirección |
| `radar/lector_ia.py` | Relectura opcional con IA (nunca toca el histórico) |
| `radar/modelo.py` | LightGBM con validación hacia delante, comparado con «solo precios» y «comprar siempre» |
| `radar/motor.py`, `modelo/categorias.json` | El motor de Claude |
| `radar/intradia.py` | Registra y puntúa cada actualización, e incluye dos métodos de comparación: modelo intradía y reglas. Aprende de las noticias en bloques de 30 min, las velas de una hora (hasta 730 días) y el histórico diario (3 años), y publica la reacción media de cada empresa por tipo de noticia y los días cubiertos |
| `radar/tiempo.py`, `radar/gas.py`, `modelo/gas_normal.json` | Previsión del tiempo, regla de las productoras de gas y demanda normal por fecha |
| `radar/simulador.py` | Stop, objetivo, cierre del día, tamaño, límites y costes |
| `radar/estudio_brent.py`, `datos/catalogo.py` | Estudio de 42 sucesos sobre el Brent |
| `tests/test_radar.py` | Pruebas con datos sintéticos, incluida la de no mirar al futuro |

## Cómo se evita el autoengaño
- La jornada de noticias se cierra a las 06:00 UTC, antes de abrir Europa. Se predice de apertura a cierre.
- Si en un día se tocan stop y objetivo, cuenta como stop. Todo lleva un coste del 0,12 %.
- Solo se activan señales con 100 operaciones o más, beneficio neto, intervalo del 95 % por encima de cero y mejor resultado que ambos comparadores.
- Si pruebas muchas variantes hasta que una «pase», la validación deja de valer.

## Límites
- La cotización llega de una interfaz no oficial de Yahoo Finance, que puede fallar o cambiar. Revisa sus condiciones antes de cualquier uso público o comercial.
- GDELT mide cuánto y cómo se publica, no la verdad de lo publicado. Su cobertura favorece al inglés y el histórico usa el fichero en inglés.
- Los titulares históricos se deducen de la dirección web.
- Reacciona en minutos, no en segundos: entre GDELT, GitHub y el cálculo pueden pasar 15-45 minutos.
- GitHub puede retrasar tareas; si se pierde la hora de las 06 UTC, ese día no hay predicción. También desactiva las programadas tras 60 días sin actividad en el repositorio.
