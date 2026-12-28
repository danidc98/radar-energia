#!/usr/bin/env python3
"""Uso:
  python run.py escuchar            noticias nuevas y predicción a 2 horas (con --siempre, cada 15 minutos)
  python run.py historico [min]     descarga dos años de noticias; retomable
  python run.py precios             actualiza cotizaciones
  python run.py estudiar            estudio de dos años y validación del modelo
  python run.py aprender            el motor de Claude reaprende sus pesos
  python run.py predecir            predicción de hoy (solo antes de abrir) y puntuación de las anteriores
  python run.py servir              abre la app en http://localhost:8000
"""
import sys,json,time
from radar import config
def exporta():
    config.WEB.joinpath("empresas.json").write_text(json.dumps(dict(empresas=config.EMPRESAS,riesgo=config.RIESGO,critico=config.CRITICO),ensure_ascii=False))
def main(a):
    exporta(); o=a[0] if a else ""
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
        from radar import modelo,intradia,motor,estudio_brent; estudio_brent.main(True); 
        for n,f in(("diario",modelo.estudiar),("intradía",intradia.estudiar),("motor de Claude",motor.aprende)):
            try: f()
            except (SystemExit,Exception) as e: print("Pendiente,",n+":",e)
    elif o=="aprender":
        from radar import motor; motor.aprende()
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
