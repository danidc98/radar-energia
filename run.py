#!/usr/bin/env python3
"""Uso:
  python run.py escuchar            noticias nuevas y predicción a 2 horas (con --siempre, cada 15 minutos)
  python run.py historico [min]     descarga dos años de noticias; retomable
  python run.py precios             actualiza cotizaciones
  python run.py estudiar            estudio de dos años y validación del modelo
  python run.py aprender            el motor de Claude reaprende sus pesos
  python run.py gas                 tiempo en EE. UU., regla de las productoras de gas y su marcador
  python run.py minutos             ¿queda algo en los primeros minutos? (necesita claves de Alpaca)
  python run.py predecir            predicción de hoy (solo antes de abrir) y puntuación de las anteriores
  python run.py servir              abre la app en http://localhost:8000
"""
import sys,json,time
from radar import config
def exporta():
    config.WEB.joinpath("empresas.json").write_text(json.dumps(dict(empresas=config.EMPRESAS,riesgo=config.RIESGO,critico=config.CRITICO),ensure_ascii=False))
def toca(que,ahora=None):
    """¿Queda pendiente la tarea periódica? No depende de que GitHub arranque puntual."""
    from datetime import datetime,timezone
    f=config.DATOS/"marcas.json"; m=json.loads(f.read_text()) if f.exists() else {}; ahora=ahora or datetime.now(timezone.utc); h=(ahora-datetime.fromisoformat(m[que])).total_seconds()/3600 if que in m else 1e9
    noche=ahora.hour>=21 or ahora.hour<8
    if que=="aprender":
        from radar import motor,recorrido
        import numpy as np
        nuevo=motor.ESTADO.exists() and (not recorrido.F.exists() or int(np.load(motor.ESTADO)["version"])!=motor.carga()["version"])      # categorías nuevas: aprende ya
        si=nuevo or (h>=12 and (ahora.hour>=22 or ahora.hour<8))
    elif que=="precios": si=h>=10 and noche or not (config.DATOS/"precios.csv").exists()
    else: si=h>=72 and ahora.weekday()==6
    if si: m[que]=ahora.isoformat(); f.write_text(json.dumps(m))
    return si
def main(a):
    exporta(); o=a[0] if a else ""
    if "--si-toca" in a and not toca(o): return
    if o=="escuchar":
        from radar import gdelt,lector_ia,precios,intradia
        while True:
            nuevas=gdelt.escuchar(); ia=lector_ia.releer(); precios.vivo(); intradia.actualizar([ia.get(n["id"],n) for n in nuevas])
            if "--siempre" not in a: break
            time.sleep(900)
    elif o=="historico":
        from radar import gdelt; gdelt.historico(minutos=int(a[1]) if len(a)>1 else 300)
    elif o=="precios":
        from radar import precios; precios.actualizar()
    elif o=="estudiar":
        from radar import modelo,intradia,motor,estudio_brent,gas; estudio_brent.main(True); 
        for n,f in(("diario",modelo.estudiar),("intradía",intradia.estudiar),("motor de Claude",motor.aprende),("gas",gas.estudia)):
            try: f()
            except (SystemExit,Exception) as e: print("Pendiente,",n+":",e)
    elif o=="aprender":
        from radar import motor; motor.aprende()
    elif o=="gas":
        from radar import gas
        if not gas.EXAMEN.exists():
            try: gas.estudia()
            except (SystemExit,Exception) as e: print("Pendiente, historia del gas:",e)
        gas.actualizar()
    elif o=="minutos":
        from radar import minutos; minutos.estudiar()
    elif o=="predecir":
        from radar import modelo; modelo.predecir()
    elif o=="servir":
        import functools,threading,http.server as h
        from radar import precios
        def bucle():
            while True: precios.vivo(); time.sleep(60)
        threading.Thread(target=bucle,daemon=True).start()
        print("Abre http://localhost:8000"); h.ThreadingHTTPServer(("127.0.0.1",8000),functools.partial(h.SimpleHTTPRequestHandler,directory=str(config.BASE/"site"))).serve_forever()
    else: print(__doc__)
if __name__=="__main__": main(sys.argv[1:])
