# Radar energía

Mapa mundial de noticias de energía, análisis propio con dinero ficticio y un modelo que solo da señales si demuestra ventaja con datos que no ha visto. No conecta con ningún bróker y no es asesoramiento financiero.

## Ponerla en marcha en GitHub (gratis en un repositorio público)
1. Sube esta carpeta a un repositorio.
2. **Settings → Pages → Source: GitHub Actions**.
3. **Actions → Radar → Run workflow → `historico`**. Descarga dos años de noticias (unos 70.000 ficheros). Tiene un límite de unas 5 horas; si queda algo pendiente, vuelve a lanzarlo y continúa donde lo dejó. Al terminar entrena y valida el modelo.
4. Desde entonces escucha y **predice cada 15 minutos con las noticias recién llegadas** (GitHub a veces se retrasa). Además hace una predicción diaria a las 06 UTC de lunes a viernes, puntúa tras el cierre y repite la validación cada domingo.

## Claude como analista, con tu suscripción
Una tarea programada de Claude lee las noticias, razona y deja `prediccion.json` en la rama `claude`. La app la recoge en su siguiente pasada, la registra con la hora de recogida y la puntúa. No necesita clave. Formato:

    {"t": "2026-12-29T07:40:00+00:00", "resumen": "…", "predicciones": [{"s": "REP.MC", "lado": 1, "confianza": 58, "motivo": "…", "titulares": ["…"]}]}

Se ignora si tiene más de 3 horas.

## Claude como analista por API (opcional, se cobra aparte)
Guarda una clave en **Settings → Secrets and variables → Actions → New repository secret**, con el nombre `ANTHROPIC_API_KEY`. Claude leerá las noticias nuevas junto a los precios y las reacciones aprendidas, y predecirá con un motivo. También traduce y reclasifica titulares.
- Consulta solo de lunes a viernes, de 05 a 20 UTC, si hay noticias de gravedad 3 o más, y como máximo 24 veces al día. En **Variables** puedes cambiar `MAX_CONSULTAS_DIA` y `MODELO_ANALISTA`.
- No se prueba con el pasado: podría recordar lo que ocurrió. Su único examen válido es el marcador en vivo.

## Bolsa en directo
En la pestaña **Bolsa**, pega una clave gratuita de https://finnhub.io/register. Se queda en tu navegador; **no la guardes en el repositorio**. Da en directo las acciones de EE. UU. y las cotizaciones en Nueva York de Shell, BP, TotalEnergies, Eni y Equinor. El resto llega con retraso: cada 15 minutos en GitHub, cada minuto con `python run.py servir`. El plan gratuito es para uso personal.

El directo sirve para seguir precios y tus análisis; no alimenta al modelo.

## En tu ordenador
    pip install -r requirements.txt
    python run.py historico && python run.py precios && python run.py estudiar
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
| `radar/intradia.py` | Predicción en cada actualización, a dos horas de mercado. Tres métodos: Claude (con clave), modelo intradía (tras el histórico) y reglas (desde el primer día). Registra y puntúa los tres. Aprende de las noticias en bloques de 30 min, las velas de una hora (hasta 730 días) y el histórico diario (3 años), y publica la reacción media de cada empresa por tipo de noticia y los días cubiertos |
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
