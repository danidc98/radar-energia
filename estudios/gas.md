# Del tiempo a la bolsa: qué se probó con el gas

Estudio del 31-12-2026. Cada regla se escribió antes de abrir su examen y cada examen se pasó una sola vez.
Se aprueba solo con 100 operaciones o más, media neta positiva, margen del 95 % por encima de cero, positiva sin sus 5 mejores días y mejor que el 95 % de fechas cambiadas. Coste: 0,12 % por operación.

**Datos:** previsiones de NOAA (media del conjunto GEFS y GFS, cuatro corridas al día, 42 ciudades de EE. UU., octubre de 2020 a diciembre de 2026) con su hora real de publicación, y precios de Yahoo Finance.

## 1. El tiempo mueve el gas (control: tenía que salir)
| Cambio de la previsión de cierre a cierre, frente a UNG | Sesiones | Correlación |
|---|---|---|
| Invierno 2020-2024 | 455 | +0,49 (t = 11,8) |
| Invierno 2025-2026 | 202 | +0,43 (t = 6,7) |
| Todo el año, 2020-2026 | 1.566 | +0,36 (t = 15,0) |

El precio lo recoge mientras NOAA publica: la corrida de las 12 UTC, antes de que esté completa; la de las 00 UTC, entre las 4 y las 7 UTC.

## 2. Operar el gas con la previsión: suspende
| Regla | Ajuste | Examen |
|---|---|---|
| Seguir la previsión de la noche desde las 07 UTC hasta las 10 h de Nueva York | +0,70 % neto, 119 operaciones | **−0,23 %**, 220 operaciones |
| Cambio de la noche, de apertura a cierre de UNG | correlación 0,03 | no se examina |
| Cambio del mediodía, a la sesión siguiente | correlación −0,03 | no se examina |
| Predecir la próxima previsión con las anteriores | acierta la previsión (0,22), no el precio (0,02) | no se examina |
| Regla publicada: comprar 5 sesiones con frío extremo a 14 días (datos 1990-2019) | – | 2020-2026: −0,42 % al día con UNG, 158 días |

La regla publicada usa la diferencia entre el primer y el segundo vencimiento; aquí se probó solo con UNG.

## 3. Las productoras se ajustan tarde: aprueba
Si UNG abre a más de una desviación típica (90 sesiones) de su cierre anterior, entrar en EQT, AR, RRC y EXE a partes iguales, en la dirección del gas, de apertura a cierre.

| Periodo | Operaciones | Aciertos | Media neta | Margen 95 % | Sin 5 mejores |
|---|---|---|---|---|---|
| 2017-2024 (ajuste) | 582 | 60 % | +0,59 % | +0,35 a +0,83 | +0,49 % |
| 2025-2026 (examen) | 138 | 58 % | +0,37 % | +0,09 a +0,65 | +0,18 % |
| 2007-2016 (examen) | 731 | 57 % | +0,41 % | +0,24 a +0,57 | +0,34 % |

**Intentos de desmontarla**
- *¿Aperturas falsas?* La apertura coincide con el cierre anterior en un 1-6 % de los días, y la ganancia no depende de cuánto saltó la acción al abrir. Una orden limitada al precio de apertura se habría llenado el 93 % de las veces en la primera hora (2024-2026).
- *¿Se puede saber antes de abrir?* Con el último precio de UNG antes de las 9:30 queda +0,29 % neto (2024-2026).
- *¿Y si llego tarde?* En 2025-2026: +0,20 % entrando al precio medio de la primera hora; +0,08 % una hora después de abrir.
- *¿Es solo la bolsa?* Descontando el S&P 500 también aprueba (+0,31 %, de +0,04 a +0,59).
- *¿Solo en esas cuatro?* No. En empresas que no se usaron para fijarla (brutas, 2025-2026): CRK +0,65 %, GPOR +0,55 %, CNX +0,28 %, NFG +0,23 %. Gasoductos, +0,22 %. Bolsa entera, +0,06 %. Cuanto más depende la empresa del gas, mayor es el efecto.
- *¿Lo confirma el tiempo?* Cuando la previsión cambió en la misma dirección: +0,62 % bruto en 2025-2026; cuando fue la contraria: +0,20 %. Es orientativo: no tiene examen propio.

**Riesgos**
- Peor día: −19 % (12-3-2020). Peor racha: −37 %. Desviación por operación: 2,5 %.
- 2026 deja +0,17 % por operación, y el último trimestre, casi nada.
- La misma regla en petróleo, oro, plata y cobre ganaba hasta 2016 y ya no: en 2025-2026 todas pierden. Puede pasarle al gas.
- En Europa (Brent o gas de la noche frente a las petroleras) no funciona.

## Sin hacer
- **Inventarios semanales de la EIA:** su web rechazó la descarga automática. La vía oficial es su API, con clave gratuita.
- **Ejecución por minutos y «leer mientras se publica»:** el archivo público de Dukascopy limita las peticiones. Con Alpaca se puede.
