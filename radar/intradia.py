"""Predicción en cada actualización: noticias recién llegadas → próximas 2 horas de mercado.
Tres métodos, siempre registrados y puntuados por separado (los dos últimos sirven de comparación):
  claude: el motor de radar/motor.py (categorías y pesos de Claude, corregidos por los datos). Es el predictor principal.
  reglas: lectura directa de los titulares nuevos. Funciona desde el primer minuto; NO está validada.
  modelo: LightGBM entrenado con dos años de bloques de 30 minutos. Solo da señal si supera la validación."""
import gzip,json,time,urllib.request,urllib.parse
from datetime import datetime,timezone,timedelta
from math import tanh
import numpy as np,pandas as pd
from . import precios,lector_ia
from .config import DATOS,WEB,EMPRESAS,CRITICO,DIRECCION,MODELO as M,RIESGO
BLO=DATOS/"bloques"; VEL=DATOS/"velas.csv"; REG=DATOS/"actualizaciones.json"
FUERTES=["guerra","ataque_infra","sanciones","oferta","desescalada","protesta","clima"]
RETRASO=1      # bloques de 30 min que se dejan pasar entre la noticia y la entrada (GitHub y GDELT tardan)
VELAS=2        # duración: dos velas de una hora, sin pasar de un día a otro
UMBRAL=12      # presión mínima (0-100) para que las reglas se mojen
UTC=timezone.utc

# ---------- noticias en bloques de 30 minutos ----------
def bloque(t): return t.replace(minute=t.minute//30*30,second=0,microsecond=0).isoformat()
def anota(dia,trozos):
    """trozos: [(hora del fichero, eventos)]. Suma intensidad por bloque, país y tipo."""
    from math import log1p
    BLO.mkdir(parents=True,exist_ok=True); f=BLO/f"{dia}.json.gz"; d=json.loads(gzip.decompress(f.read_bytes())) if f.exists() else {}
    for t,ev in trozos:
        b=d.setdefault(bloque(t),{}); b["*"]=b.get("*",0)
        for e in ev:
            v=log1p(e["m"]); b["*"]=round(b["*"]+v,2)
            if e["pais"] in CRITICO: k=e["pais"]+"|"+e["tipo"]; b[k]=round(b.get(k,0)+v,2)
    f.write_bytes(gzip.compress(json.dumps(d).encode(),mtime=0))
def lee_bloques(dias=None):
    fs=sorted(BLO.glob("*.json.gz")); fs=fs[-dias:] if dias else fs; d={}
    for f in fs: d.update(json.loads(gzip.decompress(f.read_bytes())))
    if not d: return None
    x=pd.DataFrame.from_dict(d,orient="index"); x.index=pd.to_datetime(x.index,utc=True); x=x.sort_index()
    # un hueco de GDELT queda vacío; un bloque descargado sin noticias de un tipo es un cero
    return x.fillna(0).asfreq("30min")
def senales(x):
    """Por bloque: cuota de cada tipo en la última hora y las últimas 4, frente a los 20 días previos."""
    tot=x["*"]
    def z(s,n):
        q=s.rolling(n,min_periods=n//2).sum()/tot.rolling(n,min_periods=n//2).sum().replace(0,np.nan)
        m=q.rolling(960,min_periods=200).mean().shift(8); d=q.rolling(960,min_periods=200).std().shift(8)
        return ((q-m)/(d+1e-6)).clip(-5,10)
    cer=pd.Series(0.,x.index); suma=lambda pesos,t:sum((x[c]*w for p,w in pesos.items() if (c:=p+"|"+t) in x),start=cer); g={}
    for t in FUERTES:
        s=suma(CRITICO,t)
        for n,h in((2,"1h"),(8,"4h")): g[f"{t}_{h}"]=z(s,n)
    emp={s:pd.DataFrame({"propia_"+t:z(suma(e["paises"],t),4) for t in("guerra","ataque_infra","sanciones","desescalada")}) for s,e in EMPRESAS.items()}
    return pd.DataFrame(g),emp

# ---------- velas de una hora ----------
def _una(s,rango):
    u=f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range={rango}&interval=1h"
    for i in range(3):
        try:
            j=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=40))["chart"]["result"][0]; q=j["indicators"]["quote"][0]
            v=pd.DataFrame(dict(t=j["timestamp"],o=q["open"],h=q["high"],l=q["low"],c=q["close"])).dropna(); v["d"]=pd.to_datetime(v.t+j["meta"].get("gmtoffset",0),unit="s").dt.strftime("%Y-%m-%d"); v["s"]=s
            return v
        except Exception as e: err=e; time.sleep(2*(i+1))
    print("sin velas:",s,err)
def actualiza_velas(completo=False):
    ant=pd.read_csv(VEL) if VEL.exists() else None
    ds=[v for s in [*EMPRESAS,"BZ=F"] if (v:=_una(s,"730d" if completo or ant is None else "5d")) is not None]
    if not ds: return ant
    t=pd.concat([x for x in(ant,*ds) if x is not None]).drop_duplicates(["s","t"],keep="last").sort_values(["s","t"]).reset_index(drop=True); t.to_csv(VEL,index=False); return t

DIAR=["d1","d5","d20","dvol","dmax"]
def contexto(diario):
    """Histórico de cada día por empresa. La fila de una fecha solo contiene sesiones ANTERIORES a ella."""
    out={}
    for s,g in diario.groupby("s"):
        g=g.sort_values("fecha"); r=np.log(g.c).diff()
        out[s]=pd.DataFrame(dict(f=pd.to_datetime(g.fecha).values,d1=r.values,d5=r.rolling(5).sum().values,d20=r.rolling(20).sum().values,dvol=r.rolling(20).std().values,dmax=(g.c/g.h.rolling(60,min_periods=20).max()-1).values))
    return out
def cobertura(v,x,diario):
    """Qué días tienen a la vez noticias, velas de una hora y cotización diaria."""
    n=set(x["*"].dropna().index.strftime("%Y-%m-%d")); out=[]
    for s in EMPRESAS:
        h=set(v[v.s==s].d); d=set(diario[diario.s==s].fecha) if diario is not None else set(); out.append(dict(s=s,horas=len(h),diario=len(d),completos=len(h&d&n),desde=min(h) if h else None))
    return dict(dias_noticias=len(n),empresas=out)
def reacciones(t):
    """Qué hizo cada empresa en las 2 horas siguientes a un pico de cada tipo de noticia, comparado con lo normal."""
    out=[]; t=t.dropna(subset=["y"])
    for tp in FUERTES:
        for s,g in t.groupby("s"):
            q=g[g[tp+"_1h"]>2].drop_duplicates("d")         # una por día: el mismo suceso no cuenta varias veces
            if len(q)>=10:
                m=q.y.mean()-g.y.mean(); out.append(dict(tipo=tp,s=s,n=len(q),media=round(m*100,2),sube=round((q.y>0).mean()*100),t=round(float(m/(q.y.std()/len(q)**.5+1e-9)),1)))
    return sorted(out,key=lambda r:-abs(r["t"]))
def limpia(v,diario):
    """Quita los días-empresa cuyas velas horarias no cuadran con el dato diario. Yahoo da a veces aperturas falsas
    (Shell, junio y julio de 2026) que crean ganancias imposibles."""
    if diario is None: return v
    q=v.merge(diario.rename(columns={"fecha":"d","o":"od","h":"hd","l":"ld"})[["s","d","od","hd","ld"]],on=["s","d"],how="left"); pri=q.t==q.groupby(["s","d"]).t.transform("min")
    malo=(pri&((q.o/q.od-1).abs()>.003))|(q.o>q.hd*1.002)|(q.o<q.ld*.998)|(q.c>q.hd*1.002)|(q.c<q.ld*.998); m=set(zip(q.s[malo&(q.s!="BZ=F")],q.d[malo&(q.s!="BZ=F")]))
    return v[[k not in m for k in zip(v.s,v.d)]] if m else v
PREC=["r1h","rdia","rayer","vol","br1h","br1d","hora","petroleo","gas"]+DIAR
NOT=[f"{t}_{h}" for t in FUERTES for h in("1h","4h")]+["propia_"+t for t in("guerra","ataque_infra","sanciones","desescalada")]+["choque"]
def tabla(v,x,vivo=None,diario=None):
    """Una fila por empresa y vela: lo que se sabía ANTES de su apertura. vivo={s:(instante,precio)} añade la fila de ahora."""
    g,emp=senales(x); out=[]; ctx=contexto(diario) if diario is not None else {}; br=v[v.s=="BZ=F"].sort_values("t")
    for s,e in EMPRESAS.items():
        p=v[v.s==s].sort_values("t").reset_index(drop=True)
        if len(p)<60: continue
        if vivo is not None:
            if s not in vivo: continue
            t0,pr=vivo[s]; p=p[p.t+3600<=t0+1800]; d0=p.d.iloc[-1] if len(p) else ""; hoy=datetime.fromtimestamp(t0,UTC).strftime("%Y-%m-%d")
            p=pd.concat([p.tail(400),pd.DataFrame([dict(t=t0,o=pr,h=np.nan,l=np.nan,c=np.nan,d=hoy,s=s)])],ignore_index=True)
        c1=p.c.shift(1); mismo=p.d.eq(p.d.shift(1)); ab=p.groupby("d").o.transform("first"); cie=p.groupby("d").c.last().shift(1)
        f=pd.DataFrame(dict(s=s,t=p.t,d=p.d,o=p.o))
        f["r1h"]=np.where(mismo,p.o/p.o.shift(1)-1,p.o/c1-1); f["rdia"]=p.o/ab-1
        ca=p.d.map(cie); f["rayer"]=ab/ca-1; f["vol"]=(p.c/p.o-1).shift(1).rolling(35,min_periods=20).std()
        f["hora"]=p.groupby("d").cumcount(); f["petroleo"],f["gas"]=e["petroleo"],e["gas"]
        if s in ctx:
            k=np.searchsorted(ctx[s].f.values,pd.to_datetime(p.d).values,side="left")-1     # última sesión anterior al día de la operación
            for c in DIAR: f[c]=np.where(k>=0,ctx[s][c].values[np.maximum(k,0)],np.nan)
        else: f[DIAR]=np.nan
        # Brent: solo velas ya cerradas al entrar
        i=np.searchsorted((br.t+3600).values,p.t.values,side="right")-1; bc=br.c.values
        for n,k in((1,"br1h"),(23,"br1d")): f[k]=np.where(i>=n,bc[np.maximum(i,0)]/bc[np.maximum(i-n,0)]-1,np.nan) if len(bc) else np.nan
        # noticias: último bloque completo, menos el retraso
        b=(pd.to_datetime(p.t,unit="s",utc=True).dt.floor("30min")-pd.Timedelta(minutes=30*(1+RETRASO)))
        for q in(g,emp[s]): f=pd.concat([f,q.reindex(b).reset_index(drop=True)],axis=1)
        f["choque"]=sum(f[t+"_1h"]*DIRECCION[t][0] for t in FUERTES)*e["petroleo"]
        fin=p.c.shift(-(VELAS-1)); f["y"]=np.where(p.d.shift(-(VELAS-1))==p.d,fin/p.o-1,np.nan); out.append(f if vivo is None else f.tail(1))
    return pd.concat(out,ignore_index=True).sort_values(["t","s"]).reset_index(drop=True) if out else pd.DataFrame()

def entrena(t,cols):
    from lightgbm import LGBMClassifier
    m=RIESGO["coste"]*1.5; y=np.where(t.y>m,2,np.where(t.y<-m,0,1))
    return LGBMClassifier(n_estimators=150,learning_rate=.03,num_leaves=10,min_child_samples=400,subsample=.7,subsample_freq=1,colsample_bytree=.6,reg_lambda=20,random_state=1,verbose=-1).fit(t[cols],y)
def avanza(t,cols):
    from .modelo import probs,lado
    t=t.dropna(subset=["y","vol"]); dias=np.sort(t.d.unique()); ps=[]
    for i in range(M["min_entreno"],len(dias),M["reentreno"]):
        tr=t[t.d<dias[i-M["embargo"]]]; te=t[(t.d>=dias[i])&(t.d<=dias[min(len(dias),i+M["reentreno"])-1])].copy()
        te[["p0","p1","p2"]]=probs(entrena(tr,cols),te[cols]); ps.append(te)
    if not ps: raise SystemExit("Faltan sesiones para el modelo intradía")
    v=pd.concat(ps); v["lado"]=lado(v[["p0","p1","p2"]].values); return v
def sin_solape(v):
    """Una operación abierta por empresa como máximo."""
    ok=[]; libre={}
    for r in v[v.lado!=0].sort_values("t").itertuples():
        if r.t>=libre.get(r.s,0): ok.append(r.Index); libre[r.s]=r.t+3600*VELAS
    return v.loc[ok]
def resumen(v):
    from .modelo import ic_dias
    o=sin_solape(v).copy(); o["neto"]=o.lado*o.y-RIESGO["coste"]
    if not len(o): return dict(operaciones=0,media=0,aciertos=0,ic=None)
    return dict(operaciones=len(o),media=round(o.neto.mean()*100,3),aciertos=round((o.neto>0).mean()*100,1),ic=ic_dias(o))
def estudiar():
    x=lee_bloques()
    if x is None: raise SystemExit("Aún no hay histórico por bloques")
    v=actualiza_velas(True); dia=precios.leer() if precios.F.exists() else None; t=tabla(limpia(v,dia),x,diario=dia); t=t[t.t>=x.index[0].timestamp()+25*86400]; con=avanza(t,PREC+NOT); a=resumen(con); b=resumen(avanza(t,PREC)); c=resumen(con.assign(lado=1))
    req=[["Al menos 200 operaciones con datos no vistos",a["operaciones"]>=200],["Gana dinero después de costes",a["media"]>0],
      ["No se explica por azar",bool(a["ic"] and a["ic"][0]>0)],["Las noticias mejoran a mirar solo el precio",a["media"]>b["media"] or b["operaciones"]==0],["Mejora a comprar siempre",a["media"]>c["media"]]]
    r=dict(generado=str(datetime.now(UTC).date()),desde=str(con.d.min()),hasta=str(con.d.max()),requisitos=[[n,bool(q)] for n,q in req],validado=all(bool(q) for _,q in req),con=a,sin=b,siempre=c,reacciones=reacciones(t)[:40],cobertura=cobertura(v,x,dia))
    WEB.joinpath("intradia.json").write_text(json.dumps(r,ensure_ascii=False,default=float))
    m=entrena(t.dropna(subset=["y","vol"]),PREC+NOT); m.booster_.save_model(str(DATOS/"intradia.txt")); print("Intradía validado:",r["validado"],a,b,c); return r

# ---------- reglas (misma fórmula que la pantalla) ----------
def reglas(ns):
    out={}
    for s,e in EMPRESAS.items():
        c=[]
        for n in ns:
            g=n["gravedad"]/5; pr=g*CRITICO.get(n["pais"],.1)*(n["dir"][0]*e["petroleo"]+n["dir"][1]*e["gas"])
            dan=-g*e["paises"].get(n["pais"],0)*1.2 if n["tipo"] in("guerra","ataque_infra","sanciones","protesta","clima") else 0
            if abs(pr+dan)>.02: c.append((pr+dan,n["id"]))
        c.sort(key=lambda q:-abs(q[0])); v=round(100*tanh(sum(q[0] for q in c)/6))
        out[s]=(v,[i for q,i in c if q*v>0][:3])
    return out

# ---------- cada actualización ----------
def puntua(reg,v,ahora,diario=None):
    if v is None: return
    ofi=diario.set_index(["s","fecha"]).o if diario is not None else None
    por={s:g.sort_values("t") for s,g in v.groupby("s")}
    for a in reg:
        t0=datetime.fromisoformat(a["t"]).timestamp()
        for q in a["pred"]:
            if q.get("neto") is not None or q.get("nula") or q["s"] not in por: continue
            g=por[q["s"]]; f=g[g.t>=t0]                       # entra en la primera vela que ABRE después de predecir
            if not len(f): continue
            e=f.iloc[0]
            if e.t==g[g.d==e.d].t.iloc[0] and ofi is not None:      # entrada en la apertura: espera al precio oficial del día y descarta los falsos
                k=(q["s"],e.d)
                if k not in ofi.index:
                    if ahora-e.t>4*86400: q["nula"]=True
                    continue
                if abs(e.o/ofi[k]-1)>.003: q["nula"]=True; continue
            q["entrada"]=round(float(e.o),3); q["t_entrada"]=int(e.t); w=f[f.d==e.d].head(VELAS); fin=e.t+3600*VELAS
            if len(w)==VELAS and ahora>=fin or ahora>e.t+3600*10:
                u=w.iloc[-1]; q["real"]=round((u.c/e.o-1)*100,2); q["salida"]=round(float(u.c),3); q["neto"]=round((q["lado"]*(u.c/e.o-1)-RIESGO["coste"])*100,2)
def actualizar(nuevas):
    """nuevas: fichas de titulares llegados en esta pasada."""
    from . import motor
    ahora=datetime.now(UTC); ts=ahora.timestamp(); reg=json.loads(REG.read_text()) if REG.exists() else []
    v=actualiza_velas(); puntua(reg,v,ts,precios.leer() if precios.F.exists() else None); f=WEB/"intradia.json"; val=f.exists() and json.loads(f.read_text())["validado"]
    abiertas={(q["metodo"],q["s"]):q["lado"] for a in reg for q in a["pred"] if q.get("neto") is None and not q.get("nula")}; pred=[]
    vistos={i for a in reg[-200:] for i in a["ids"]}; nuevas=[n for n in nuevas if n["id"] not in vistos]
    if nuevas and not RIESGO["parada_total"]:
        for s,(p,ids) in reglas(nuevas).items():
            if abs(p)>=UMBRAL and abiertas.get(("reglas",s))!=(1 if p>0 else -1): pred.append(dict(s=s,metodo="reglas",lado=1 if p>0 else -1,fuerza=abs(p),por=ids,neto=None))
    ahora_px=None
    if v is not None and not RIESGO["parada_total"]:
        x=lee_bloques(30); viv={}
        for s,g in v.groupby("s"):
            u=g.sort_values("t").iloc[-1]
            if s in EMPRESAS and ts-u.t<5400: viv[s]=(ts,float(u.c))   # solo mercados abiertos
        if viv and x is not None:
            from .modelo import lado
            # rejilla hasta ahora: si falta GDELT, los factores quedan vacíos y el modelo lo sabe
            x=x.reindex(pd.date_range(x.index[0],pd.Timestamp(ahora).floor("30min"),freq="30min")); n=tabla(v,x,viv,precios.leer() if precios.F.exists() else None)
            if len(n): ahora_px=n.set_index("s")
            if len(n) and (DATOS/"intradia.txt").exists():
                import lightgbm as lgb; p=lgb.Booster(model_file=str(DATOS/"intradia.txt")).predict(n[PREC+NOT]); ld=lado(p)
                for r,q,k in zip(n.itertuples(),p,ld):
                    if k and abiertas.get(("modelo",r.s))!=int(k): pred.append(dict(s=r.s,metodo="modelo",lado=int(k),fuerza=int(round(max(q[0],q[2])*100)),valida=bool(val),por=[],neto=None))
    # Claude lee lo llegado desde su última consulta; si falla, lo reintenta en la siguiente pasada
    extra={}; hoy=ahora.date().isoformat(); pend=[]; ctx=[]; lim24=(ahora-timedelta(hours=24)).isoformat(); leido=False
    for a in reversed(reg):
        if a["t"]<lim24: break
        leido=leido or bool(a.get("claude")); (ctx if leido else pend).extend(a["nuevas"])
    pend=sorted(nuevas+pend,key=lambda n:-n["gravedad"])[:25]
    if any(n["gravedad"]>=3 for n in pend) and not RIESGO["parada_total"] and lector_ia.toca(ahora,sum(bool(a.get("claude")) and a["t"][:10]==hoy for a in reg)):
        mer={}
        if v is not None:
            for s,g in v.groupby("s"):
                g=g.sort_values("t"); u=g.iloc[-1]; k=g[g.d==u.d]; pv=g[g.d<u.d].c
                mer[s]=dict(precio=round(float(u.c),3),abierto=bool(ts-u.t<5400),cambio_hoy_pct=round(float(u.c/pv.iloc[-1]-1)*100,2) if len(pv) else None,ultima_hora_pct=round(float(u.c/u.o-1)*100,2))
        r=lector_ia.leer(pend,sorted(ctx,key=lambda n:-n["gravedad"])[:15],mer,motor.carga()["categorias"],ahora)
        if r is not None: extra=dict(claude=True); (DATOS/"lectura.json").write_text(json.dumps(r,ensure_ascii=False))
    # motor de Claude: pesos aprendidos × intensidad de cada categoría = % esperado
    fl=DATOS/"lectura.json"; lec=motor.valida_lectura(json.loads(fl.read_text()),motor.carga(),ahora) if fl.exists() else None
    if not RIESGO["parada_total"]:
        from . import recorrido; o=motor.vivo(lec,ahora_px,ahora,recorrido.ahora(v,precios.leer() if precios.F.exists() else None)); extra["resumen"]=o["resumen"]
        pred=[q for q in motor.predicciones(o) if abiertas.get(("claude",q["s"]))!=q["lado"]]+pred
    reg.append(dict(t=ahora.isoformat(timespec="seconds"),ids=[n["id"] for n in nuevas],**extra,
        nuevas=[{k:n[k] for k in("id","pais","titulo","url","medio","tipo","gravedad","dir")} for n in sorted(nuevas,key=lambda n:-n["gravedad"])[:25]],pred=pred))
    cer=[q for a in reg for q in a["pred"] if q.get("neto") is not None]; marc={}
    for m in("claude","modelo","reglas"):
        w=[q["neto"] for q in cer if q["metodo"]==m]; marc[m]=dict(n=len(w),aciertos=round(100*sum(z>0 for z in w)/len(w)) if w else None,media=round(sum(w)/len(w),2) if w else None)
    lim=(ahora-timedelta(days=60)).isoformat(); REG.write_text(json.dumps(reg)); con=[a for a in reg if a["pred"] or a["nuevas"] or a.get("resumen")]
    WEB.joinpath("actualizaciones.json").write_text(json.dumps(dict(ultima=reg[-1]["t"],validado=bool(val),marcador=marc,lista=[{k:q for k,q in a.items() if k!="ids"} for a in con[-60:]]),ensure_ascii=False))
    print(f"Actualización: {len(nuevas)} noticias nuevas, {len(pred)} predicciones, {len(cer)} puntuadas"); return pred
