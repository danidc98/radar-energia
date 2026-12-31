"""Regla «productoras con retraso». Si el gas de EE. UU. se mueve mucho de noche, sus productoras tardan horas en ajustarse:
se entra en la apertura en la dirección del gas y se sale en el cierre. Se fijó con 2017-2024 y se examinó una sola vez con 2025-2026 y
otra con 2007-2016 (estudios/gas.md). Los números de abajo no se tocan: si se cambian, los exámenes dejan de valer."""
import json,time
from datetime import datetime,timedelta,timezone
import numpy as np,pandas as pd
from .config import DATOS,WEB,RIESGO
from . import precios,tiempo
GAS="UNG"; PROD={"EQT":"EQT","AR":"Antero Resources","RRC":"Range Resources","EXE":"Expand Energy"}
VENTANA,UMBRAL,COSTE,INICIO=90,1.,RIESGO["coste"]*100,"2026-12-31"      # INICIO: primera sesión posterior a cerrar la regla
PERIODOS=(("2007-2016","2007-01-01","2016-12-31","examen"),("2017-2024","2017-01-01","2024-12-31","ajuste"),("2025-2026","2025-01-01","2026-12-29","examen"))
EXAMEN=DATOS/"gas_examen.json"; REG=DATOS/"gas_vivo.json"; NY="America/New_York"
def tabla(d):
    """Una fila por sesión: movimiento nocturno del gas (%), su tamaño frente a lo habitual (z) y lo que hizo la cesta de apertura a cierre (%)."""
    p=d.pivot_table(index="fecha",columns="s",values=["o","c"],aggfunc="last"); o,c=p["o"],p["c"]; ix=c.index[(c[GAS]>0)&(o[GAS]>0)]; t=pd.DataFrame(index=ix)
    t["cierre"]=c[GAS].reindex(ix); t["noche"]=np.log(o[GAS].reindex(ix)/t.cierre.shift())*100; t["sd"]=t.noche.rolling(VENTANA,min_periods=30).std().shift(1); t["z"]=t.noche/t.sd
    t["dia"]=pd.DataFrame({s:(c[s]/o[s]-1).reindex(ix)*100 for s in PROD if s in c}).mean(axis=1); return t
def operaciones(t):
    k=t[(t.z.abs()>UMBRAL)&t.dia.notna()]; l=np.sign(k.z); return pd.DataFrame(dict(z=k.z,lado=l.astype(int),bruta=l*k.dia,neta=l*k.dia-COSTE))
def niveles(t):
    """Precios de UNG que activan la regla en la próxima sesión. Se conocen desde el cierre anterior."""
    sd=float(t.noche.tail(VENTANA).std()); c=float(t.cierre.iloc[-1]); return dict(fecha=t.index[-1],cierre=round(c,3),sd=round(sd,3),sube=round(c*np.exp(UMBRAL*sd/100),2),baja=round(c*np.exp(-UMBRAL*sd/100),2))
def nota(t,a,b):
    """Resultado de un periodo: operaciones, aciertos, ganancia neta, margen del 95 %, sin los 5 mejores días y frente a fechas cambiadas."""
    v=t[(t.index>=a)&(t.index<=b)&t.z.notna()&t.dia.notna()]; g=operaciones(v).neta.values
    if len(g)<20: return None
    r=np.random.default_rng(1); m=g[r.integers(0,len(g),(5000,len(g)))].mean(1); z,y=v.z.values,v.dia.values; pl=[]
    for k in range(20,len(z)-20,max(1,len(z)//400)): q=np.roll(z,k); w=np.abs(q)>UMBRAL; pl.append((np.sign(q)*y)[w].mean()-COSTE)
    ic=np.quantile(m,[.025,.975]); s5=np.sort(g)[:-5].mean(); mejor=float(np.mean(np.array(pl)<g.mean())*100)
    return dict(n=len(g),aciertos=round(float((g>0).mean()*100)),neta=round(float(g.mean()),2),ic=[round(float(x),2) for x in ic],sin5=round(float(s5),2),placebos=round(mejor),aprueba=bool(len(g)>=100 and ic[0]>0 and s5>0 and mejor>=95))
def historia():
    d=[x for s in(GAS,*PROD) if (x:=precios.uno(s,desde="2007-01-01")) is not None]
    if len(d)<=len(PROD): raise SystemExit("Faltan precios para repasar la regla del gas; se conserva el estudio anterior")
    return pd.concat(d)
def estudia(d=None):
    t=tabla(historia() if d is None else d); op=operaciones(t); g=op.neta; ac=g.cumsum(); ca=ac-ac.cummax().clip(lower=0); per=[]
    for n,a,b,q in PERIODOS:
        if r:=nota(t,a,b): per.append(dict(periodo=n,uso=q,**r))
    o=dict(periodos=per,años=[[int(y),len(x),round(float(x.mean()),2)] for y,x in g.groupby(g.index.str[:4])],peor=round(float(g.min()),1),peor_fecha=g.idxmin(),racha=round(float(ca.min()),1),desv=round(float(g.std()),1),ultimas60=round(float(g.tail(60).mean()),2),
        por_año=round(len(g)/max(1,len(set(t.index.str[:4])))),valida=bool(len(per)==len(PERIODOS) and all(p["aprueba"] for p in per if p["uso"]=="examen")),fecha=t.index[-1])
    EXAMEN.write_text(json.dumps(o,ensure_ascii=False)); print("Regla del gas:",*(f"{p['periodo']} ({p['uso']}): {p['n']} operaciones, neta {p['neta']:+.2f} % {p['ic']}, {'aprueba' if p['aprueba'] else 'suspende'} |" for p in per)); return o
def recientes(s):
    """Sesiones ya cerradas de los últimos días, sacadas de velas de una hora: el diario de Yahoo a veces tarda en publicar la última."""
    j=precios.grafica(s,"range=5d&interval=60m",2)
    if not j or "timestamp" not in j: return None
    q=j["indicators"]["quote"][0]; h=pd.DataFrame(dict(t=j["timestamp"],o=q["open"],h=q["high"],l=q["low"],c=q["close"])).dropna(); h["fecha"]=pd.to_datetime(h.t,unit="s",utc=True).dt.tz_convert(NY).dt.strftime("%Y-%m-%d"); m=j["meta"]
    x=h.groupby("fecha").agg(o=("o","first"),h=("h","max"),l=("l","min"),c=("c","last"),n=("o","size")).reset_index(); x["s"]=s; fin=m["currentTradingPeriod"]["regular"]["end"]; hoy=pd.Timestamp(fin,unit="s",tz="UTC").tz_convert(NY).strftime("%Y-%m-%d")
    if time.time()<fin: x=x[x.fecha<hoy]
    elif len(x) and pd.Timestamp(m["regularMarketTime"],unit="s",tz="UTC").tz_convert(NY).strftime("%Y-%m-%d")==x.fecha.iloc[-1]: x.loc[x.index[-1],"c"]=m["regularMarketPrice"]
    return x[x.n>=3].drop(columns="n")          # con menos de 3 velas la sesión no está completa
def ahora(n):
    """Fase del mercado y señal: con la preapertura es provisional; con el precio de apertura, definitiva."""
    def pre(s):
        j=precios.grafica(s,"range=1d&interval=5m&includePrePost=true",2)
        if not j or "timestamp" not in j: return None
        q=j["indicators"]["quote"][0]; b=[(t,o,c) for t,o,c in zip(j["timestamp"],q["open"],q["close"]) if o and c]; r=j["meta"]["currentTradingPeriod"]["regular"]; den=[x for x in b if r["start"]<=x[0]<r["end"]]
        return dict(ini=r["start"],fin=r["end"],t=b[-1][0],p=b[-1][2],o=den[0][1] if den else None,u=den[-1][2] if den else None) if b else None
    g=pre(GAS); t=time.time(); o=dict(fase="cerrada",z=None,lado=0,p=None,t=None,dia=None)
    if not g or t>=g["fin"] or t<g["ini"]-5.5*3600 or g["t"]<g["ini"]-5.5*3600: return o
    p=g["o"] if g["o"] else g["p"]; z=float(np.log(p/n["cierre"])*100/n["sd"]); o.update(fase="abierta" if g["o"] else "previa",z=round(z,2),lado=int(np.sign(z)) if abs(z)>UMBRAL else 0,p=round(p,3),t=g["ini"] if g["o"] else g["t"])
    if g["o"] and o["lado"]:
        v=[x["u"]/x["o"]-1 for s in PROD if (x:=pre(s)) and x["o"]]; o["dia"]=round(100*float(np.mean(v))*o["lado"],2) if v else None
    return o
def en_vivo(t):
    """Marcador con dinero ficticio. Cada operación se anota una vez y no se reescribe."""
    r=json.loads(REG.read_text()) if REG.exists() else []; ya={x["fecha"] for x in r}
    for f,x in operaciones(t[t.index>=INICIO]).iterrows():
        if f not in ya: r.append(dict(fecha=f,z=round(float(x.z),2),lado=int(x.lado),neta=round(float(x.neta),2)))
    r.sort(key=lambda x:x["fecha"]); REG.write_text(json.dumps(r)); g=[x["neta"] for x in r]
    return dict(desde=INICIO,sesiones=int((t.index>=INICIO).sum()),n=len(g),aciertos=round(100*np.mean([x>0 for x in g])) if g else None,media=round(float(np.mean(g)),2) if g else None,suma=round(float(np.sum(g)),2),lista=r[-40:][::-1])
def confirma(R,n,ah):
    """Cambio de la previsión del tiempo desde el último cierre, en veces lo habitual (+: más demanda de gas)."""
    o=datetime.fromisoformat(n["fecha"]).replace(hour=12,tzinfo=timezone.utc); u=max((r for r in R if r>o and not(r.hour==12 and r.date()==ah.date())),default=None); x=tiempo.cambio(R,u,o) if u else None
    return None if x is None else round(x/json.loads(tiempo.NORMAL.read_text())["sd_noche"][u.month-1],2)
def actualizar():
    ah=datetime.now(timezone.utc)
    try: R=tiempo.actualizar(ah)
    except Exception as e: print("Sin previsión del tiempo:",repr(e)[:200]); R=tiempo.lee()
    d=[]
    for s in(GAS,*PROD):
        x=precios.uno(s,"1y")
        if x is None: raise SystemExit("Yahoo no responde; se conserva la última lectura del gas")
        y=recientes(s); d.append(x if y is None else pd.concat([x,y[y.fecha>x.fecha.max()]]))
    t=tabla(pd.concat(d)); n=niveles(t); a=ahora(n); w=tiempo.resumen(R); ex=json.loads(EXAMEN.read_text()) if EXAMEN.exists() else None
    if w: w["confirma"]=confirma(R,n,ah)
    o=dict(t=ah.isoformat(timespec="minutes"),umbral=UMBRAL,coste=COSTE,gas=GAS,cesta=PROD,niveles=n,ahora=a,tiempo=w,examen=ex,vivo=en_vivo(t)); WEB.joinpath("gas.json").write_text(json.dumps(o,ensure_ascii=False))
    print("Gas: cierre",n["fecha"],n["cierre"],"| compra desde",n["sube"],"| vende desde",n["baja"],"|",a["fase"],a["z"],"| marcador",o["vivo"]["n"]); return o
