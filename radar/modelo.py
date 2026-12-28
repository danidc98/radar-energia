"""Predicción por empresa y sesión, validada SIEMPRE con datos posteriores al entrenamiento."""
import json
from datetime import datetime,timezone
import numpy as np,pandas as pd
from .config import DATOS,WEB,EMPRESAS,CRITICO,TIPOS,DIRECCION,MODELO as M,RIESGO
from . import simulador as S,precios
AGR=DATOS/"agregados"; PRED=DATOS/"predicciones.json"
FUERTES=["guerra","ataque_infra","sanciones","oferta","desescalada","protesta","clima"]

def panel_noticias(extra=None):
    """Día × (país,tipo) → intensidad. extra = jornada en curso {dia: filas}."""
    fil=[(f.stem,p,t,v[1]) for f in sorted(AGR.glob("*.json")) for p,t,*v in json.loads(f.read_text())]
    for d,l in (extra or {}).items(): fil+=[(d,p,t,v[1]) for p,t,*v in l]
    if not fil: raise SystemExit("Aún no hay histórico de noticias: ejecuta «python run.py historico»")
    x=pd.DataFrame(fil,columns=["d","p","t","i"]).pivot_table(index="d",columns=["p","t"],values="i",aggfunc="sum",fill_value=0)
    x.index=pd.to_datetime(x.index); x=x.asfreq("D")           # días sin datos quedan vacíos, no a cero
    return x
def factores(x):
    """Series por tipo ponderadas por país; cada una se compara con SUS 60 días anteriores (evita la deriva de GDELT)."""
    def z(s):
        m=s.rolling(60,min_periods=20).mean().shift(1); d=s.rolling(60,min_periods=20).std().shift(1)
        return ((s.ewm(halflife=1,ignore_na=True).mean()-m)/(d+1e-6)).clip(-5,8)
    tot=x.sum(axis=1,min_count=1).replace(0,np.nan); g={}
    cr=lambda t:sum((x[(p,t)]*w for p,w in CRITICO.items() if (p,t) in x),start=pd.Series(0.,x.index))
    for t in FUERTES: g["mundo_"+t]=z(cr(t)/tot)
    emp={}
    for s,e in EMPRESAS.items():
        f={}
        for t in("guerra","ataque_infra","sanciones","desescalada"):
            f["propia_"+t]=z(sum((x[(p,t)]*w for p,w in e["paises"].items() if (p,t) in x),start=pd.Series(0.,x.index))/tot)
        emp[s]=pd.DataFrame(f)
    return pd.DataFrame(g),emp

def tabla(pr,x,hoy=None):
    g,emp=factores(x); out=[]
    br=pr[pr.s=="BZ=F"].assign(d=lambda t:pd.to_datetime(t.fecha)).set_index("d").c
    for s,e in EMPRESAS.items():
        p=pr[pr.s==s].assign(d=lambda t:pd.to_datetime(t.fecha)).set_index("d").sort_index()[["o","h","l","c"]]
        if len(p)<80: continue
        if hoy is not None and hoy not in p.index: p.loc[hoy]=np.nan
        a=p.shift(1); r=np.log(a.c).diff()                      # todo lo de precio, hasta la sesión anterior
        ran=(pd.concat([a.h,p.c.shift(2)],axis=1).max(axis=1)-pd.concat([a.l,p.c.shift(2)],axis=1).min(axis=1)).rolling(14).mean()
        f=pd.DataFrame({"r1":r,"r5":r.rolling(5).sum(),"r20":r.rolling(20).sum(),"vol":r.rolling(20).std(),"rango":ran},index=p.index)
        b=np.log(br).diff(); b=b[~b.index.duplicated()]
        pos=np.searchsorted(b.index,p.index)-1                  # último Brent ANTERIOR a la sesión
        f["br1"]=np.where(pos>=0,b.values[np.maximum(pos,0)],np.nan)
        b5=b.rolling(5).sum().values; f["br5"]=np.where(pos>=0,b5[np.maximum(pos,0)],np.nan)
        f=f.join(g).join(emp[s])
        f["petroleo"],f["gas"]=e["petroleo"],e["gas"]
        f["choque"]=sum((f["mundo_"+t]*DIRECCION[t][0] for t in FUERTES),start=0)*e["petroleo"]
        f[["o","h","l","c"]]=p; f["s"]=s; f["d"]=p.index; out.append(f)
    t=pd.concat(out,ignore_index=True).sort_values(["d","s"]).reset_index(drop=True); t["y"]=t.c/t.o-1
    return t
PRECIO=["r1","r5","r20","vol","br1","br5","petroleo","gas"]
NOTIC=["mundo_"+t for t in FUERTES]+["propia_"+t for t in("guerra","ataque_infra","sanciones","desescalada")]+["choque"]

def entrena(t,cols):
    from lightgbm import LGBMClassifier
    m=RIESGO["coste"]*2; y=np.where(t.y>m,2,np.where(t.y<-m,0,1))
    return LGBMClassifier(n_estimators=120,learning_rate=.03,num_leaves=8,min_child_samples=150,subsample=.7,subsample_freq=1,
        colsample_bytree=.6,reg_lambda=10,random_state=1,verbose=-1).fit(t[cols],y)
def probs(m,X):
    p=np.zeros((len(X),3)); q=m.predict_proba(X)
    for i,k in enumerate(m.classes_): p[:,int(k)]=q[:,i]
    return p
def lado(p):
    d=p[:,2]-p[:,0]; mx=np.maximum(p[:,2],p[:,0])
    return np.where((mx>=M["prob_min"])&(abs(d)>=M["ventaja_min"]),np.sign(d),0).astype(int)

def avanza(t,cols):
    """Entrena con el pasado, predice el mes siguiente, avanza. Nunca ve el futuro."""
    t=t.dropna(subset=["y","rango","r20"]).copy(); dias=np.sort(t.d.unique()); ps=[]
    for i in range(M["min_entreno"],len(dias),M["reentreno"]):
        tr=t[t.d<dias[i-M["embargo"]]]; te=t[(t.d>=dias[i])&(t.d<=dias[min(len(dias),i+M["reentreno"])-1])].copy()
        te[["p0","p1","p2"]]=probs(entrena(tr,cols),te[cols]); ps.append(te)
    if not ps: raise SystemExit(f"Hacen falta más de {M['min_entreno']} sesiones; hay {len(dias)}")
    v=pd.concat(ps); v["lado"]=lado(v[["p0","p1","p2"]].values); return v

def ic_dias(x,n=2000):
    """Intervalo remuestreando sesiones completas: las empresas de un mismo día no son independientes."""
    g=x.groupby("d").neto.agg(["sum","count"]).values
    if len(g)<20: return None
    i=np.random.default_rng(3).integers(0,len(g),(n,len(g))); s=g[i].sum(1)
    return [round(float(v)*100,3) for v in np.percentile(s[:,0]/s[:,1],[2.5,97.5])]
def cartera(v):
    k=RIESGO["capital"]; curva=[]; ops=[]
    for d,g in v.groupby("d"):
        l=[dict(s=r.s,o=r.o,h=r.h,l=r.l,c=r.c,lado=r.lado,rango=r.rango,conf=max(r.p0,r.p2)) for r in g.itertuples() if r.lado]
        k,res=S.jornada(l,k,{**RIESGO,"parada_total":False}); curva.append([str(pd.Timestamp(d).date()),round(k,2)])
        ops+=[{"d":d,**x} for x in res]
    return curva,pd.DataFrame(ops)
def resumen(v):
    curva,o=cartera(v); c=np.array([RIESGO["capital"]]+[x[1] for x in curva])
    r=dict(operaciones=len(o),sesiones=v.d.nunique(),rent=round((c[-1]/c[0]-1)*100,2),caida=round(float((1-c/np.maximum.accumulate(c)).max())*100,2),curva=curva)
    if len(o): r|=dict(media=round(o.neto.mean()*100,3),aciertos=round((o.neto>0).mean()*100,1),ic=ic_dias(o),motivos=o.motivo.value_counts().to_dict())
    return r
def calibra(v):
    p=v[["p0","p2"]].max(axis=1); ok=np.where(v.p2>v.p0,v.y>RIESGO["coste"]*2,v.y<-RIESGO["coste"]*2)
    b=pd.cut(p,[0,.35,.4,.45,.5,.55,1]); g=pd.DataFrame(dict(p=p,ok=ok)).groupby(b,observed=True)
    return [dict(prob=round(a.p.mean()*100),real=round(a.ok.mean()*100),n=len(a)) for _,a in g]

def estudiar():
    x=panel_noticias(); t=tabla(precios.leer(),x)
    con=avanza(t,PRECIO+NOTIC); sin=avanza(t,PRECIO); siempre=con.assign(lado=1)
    a,b,c=resumen(con),resumen(sin),resumen(siempre)
    # Requisitos para dejar de decir «no operar»
    req=[["Al menos 100 operaciones fuera de muestra",a["operaciones"]>=100],
         ["Gana dinero después de costes",a["rent"]>0],
         ["El resultado no se explica por azar (intervalo > 0)",bool(a.get("ic") and a["ic"][0]>0)],
         ["Las noticias mejoran al modelo que solo mira precios",a["rent"]>b["rent"]],
         ["Mejora a comprar siempre",a["rent"]>c["rent"]]]
    m=entrena(t.dropna(subset=["y","rango","r20"]),PRECIO+NOTIC)
    imp=pd.Series(m.booster_.feature_importance("gain"),PRECIO+NOTIC).sort_values(ascending=False); imp=imp/imp.sum()
    # Reacción media de cada empresa a un pico (>2) de cada tipo de noticia, en la misma sesión
    reac=[]
    for tp in FUERTES:
        for s,g in t.dropna(subset=["y"]).groupby("s"):
            q=g[g["mundo_"+tp]>2].y
            if len(q)>=8: reac.append(dict(tipo=tp,s=s,n=len(q),media=round((q.mean()-g.y.mean())*100,2),t=round(float((q.mean()-g.y.mean())/(q.std()/len(q)**.5+1e-9)),1)))
    out=dict(generado=str(datetime.now(timezone.utc).date()),desde=str(con.d.min().date()),hasta=str(con.d.max().date()),jornadas_noticias=len(x.dropna(how="all")),
      requisitos=[[n,bool(v)] for n,v in req],validado=all(v for _,v in req),con=a,sin=b,siempre=c,calibracion=calibra(con),
      importancia=[[k,round(float(v)*100,1)] for k,v in imp.head(10).items()],reaccion=reac)
    WEB.joinpath("modelo.json").write_text(json.dumps(out,ensure_ascii=False,default=float))
    print("Validado:",out["validado"],{k:(d["rent"],d["operaciones"],d.get("ic")) for k,d in(("con",a),("sin",b),("siempre",c))}); return out

def predecir():
    """Una predicción por sesión, antes de abrir y sin retocar después. Luego se puntúa sola."""
    from .gdelt import estado,CORTE_UTC
    reg=json.loads(PRED.read_text()) if PRED.exists() else []; ahora=datetime.now(timezone.utc); hoy=str(ahora.date())
    pr=precios.leer(); idx=pr.set_index(["s","fecha"])
    for d in reg:
        for q in d["senales"]:
            if q.get("resultado") is None and (q["s"],d["fecha"]) in idx.index:
                z=idx.loc[(q["s"],d["fecha"])]; q["real"]=round((z.c/z.o-1)*100,2)
                q["resultado"]=round((S.operar(z.o,z.h,z.l,z.c,q["lado"],q["rango"])[0]-RIESGO["coste"])*100,2) if q["lado"] else 0
    f=WEB/"modelo.json"; val=f.exists() and json.loads(f.read_text())["validado"]
    if f.exists() and ahora.weekday()<5 and ahora.hour==CORTE_UTC and not any(d["fecha"]==hoy for d in reg):
        x=panel_noticias(estado().get("vivos")); h=pd.Timestamp(hoy); t=tabla(pr,x[:h],h); cols=PRECIO+NOTIC
        m=entrena(t[t.d<h].dropna(subset=["y","rango","r20"]),cols); n=t[t.d==h].copy(); p=probs(m,n[cols]); ld=lado(p); u=pr.groupby("s").c.last()
        reg.append(dict(fecha=hoy,hora=ahora.isoformat(timespec="minutes"),validado=val,senales=[dict(s=r.s,baja=round(q[0]*100),nada=round(q[1]*100),sube=round(q[2]*100),lado=int(k),
            ultimo=round(float(u[r.s]),3),rango=round(float(r.rango),4),stop=round(float(k*-RIESGO["stop_atr"]*r.rango/u[r.s]*100),2),objetivo=round(float(k*RIESGO["objetivo_atr"]*r.rango/u[r.s]*100),2),resultado=None) for r,q,k in zip(n.itertuples(),p,ld)]))
    PRED.write_text(json.dumps(reg)); WEB.joinpath("predicciones.json").write_text(json.dumps(dict(validado=val,parada=RIESGO["parada_total"],dias=reg[-120:])))
