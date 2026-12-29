"""Motor de Claude: noticia → categoría → intensidad → pesos → % esperado de cada empresa en las próximas 2 horas.

  %(empresa) = Σ categorías  intensidad·(peso_petróleo·sens_petróleo + peso_gas·sens_gas) + intensidad_en_sus_países·peso_directo + inercia del precio

Claude escribe las categorías y los pesos INICIALES con su duda (modelo/categorias.json). Los datos los corrigen con
regresión bayesiana: con pocos casos manda la opinión de Claude; con muchos, lo que hizo el mercado."""
import gzip,json,re
from datetime import datetime,timezone,timedelta
from math import log1p,erf,sqrt
import numpy as np,pandas as pd
from .config import BASE,DATOS,WEB,EMPRESAS,CRITICO,RIESGO
from . import analisis as A,intradia as I,recorrido
UTC=timezone.utc; TIT=DATOS/"titulares"; ESTADO=DATOS/"motor.npz"; EMP=list(EMPRESAS); PAIS=sorted(set(CRITICO)|{p for e in EMPRESAS.values() for p in e["paises"]})
IP={p:i for i,p in enumerate(PAIS)}; SO=np.array([e["petroleo"] for e in EMPRESAS.values()]); SG=np.array([e["gas"] for e in EMPRESAS.values()])
EXP=np.array([[e["paises"].get(p,0) for p in PAIS] for e in EMPRESAS.values()]); CR=np.array([CRITICO.get(p,.1) for p in PAIS])
CTR=["const","r1h","rdia","br1h"]; TEMPLE=.06   # 20 empresas a la misma hora y ventanas solapadas no son datos independientes
OLVIDO=250      # sesiones: lo antiguo pesa la mitad cada 250
UMBRAL=RIESGO["coste"]*100*1.25                  # por debajo de esto el movimiento no paga los costes

# ---------- titulares con hora, para poder recategorizar sin volver a descargar ----------
def anota(dia,trozos):
    TIT.mkdir(parents=True,exist_ok=True); f=TIT/f"{dia}.json.gz"; d=json.loads(gzip.decompress(f.read_bytes())) if f.exists() else {}
    for t,ev in trozos:
        b=d.setdefault(I.bloque(t),[]); v={x[1] for x in b}
        for en,n in((True,20),(False,8)):
            for e in sorted((e for e in ev if e["energia"]==en and e["titulo"]),key=lambda e:-e["m"])[:n]:
                if e["titulo"] not in v: v.add(e["titulo"]); b.append([e["pais"],e["titulo"][:140],e["m"],e["gs"]])
    f.write_bytes(gzip.compress(json.dumps(d,ensure_ascii=False).encode(),mtime=0))
def lee(dias=None):
    fs=sorted(TIT.glob("*.json.gz")); d={}
    for f in fs[-dias:] if dias else fs: d.update(json.loads(gzip.decompress(f.read_bytes())))
    return d

# ---------- categorías ----------
def carga(f=None):
    f=f or (DATOS/"categorias.json" if (DATOS/"categorias.json").exists() else BASE/"modelo/categorias.json"); return revisa(json.loads(f.read_text()))
def revisa(c):
    """Comprueba una versión de categorías antes de usarla."""
    assert 5<=len(c["categorias"])<=60
    for k,x in c["categorias"].items():
        assert re.fullmatch(r"[a-z_]{3,30}",k) and len(x["patron"])<900 and .5<=x["vida_h"]<=72 and .01<=x["duda"]<=.5 and all(abs(x[z])<=.5 for z in("petroleo","gas","directo")),k
        re.compile(x["patron"])
    for z in (c.get("filtro") or {}).values(): assert len(z)<2500; re.compile(z)
    return c
def clasificador(c):
    """Categoría de un titular: -1 si es relevante pero no encaja en ninguna, -2 si no tiene que ver con la energía."""
    ks=list(c["categorias"]); ps=[re.compile(r"\b(?:"+c["categorias"][k]["patron"]+")") for k in ks]; memo={}; fi=c.get("filtro") or {}
    si,no=(re.compile(r"\b(?:"+fi[z]+")") if fi.get(z) else None for z in("si","no"))
    def f(t):
        if t not in memo:
            l=A.llano(t); memo[t]=-2 if (si and not si.search(l)) or (no and no.search(l)) else next((i for i,p in enumerate(ps) if p.search(l)),-1)
        return memo[t]
    return ks,f

# ---------- intensidades ----------
def intensidades(d,c):
    """(bloques, mundo[T,K], directo[T,E,K]) en unidades 0-3: cuánto se sale cada categoría de sus 20 días anteriores."""
    ks,cl=clasificador(c); K=len(ks); ix=pd.to_datetime(sorted(d),utc=True); g=pd.date_range(ix[0],ix[-1],freq="30min"); T=len(g); pos={t:i for i,t in enumerate(g)}
    M=np.zeros((T,1+len(EMP),K),np.float32); tot=np.zeros(T,np.float32); hay=np.zeros(T,bool)
    for h,l in d.items():
        i=pos.get(pd.Timestamp(h).tz_convert("UTC")); 
        if i is None: continue
        hay[i]=True
        for p,t,m,gs in l:
            k=cl(t)
            if k==-2: continue
            w=min(1.5,log1p(m)/3)*(1.3 if gs<=-9 else 1); tot[i]+=w
            if k>=0: j=IP.get(p); M[i,0,k]+=w*(CR[j] if j is not None else .1); 
            if k>=0 and j is not None: M[i,1:,k]+=w*EXP[:,j]
    M[~hay]=np.nan; tot[~hay]=np.nan; X=np.zeros_like(M)
    for k,n in enumerate(ks):
        hl=c["categorias"][n]["vida_h"]*2; nt=pd.Series(tot).ewm(halflife=hl,ignore_na=True).mean()
        q=pd.DataFrame(M[:,:,k]).ewm(halflife=hl,ignore_na=True).mean().div(nt+1e-6,axis=0)      # vida_h: horas en que una noticia pierde la mitad de su peso
        me=q.rolling(960,min_periods=200).mean().shift(8); ds=q.rolling(960,min_periods=200).std().shift(8)
        X[:,:,k]=((q-me)/(ds+.3*me+2e-3)/2).clip(0,3).fillna(0).values
    return g,X[:,0],X[:,1:]
def filas(t,g,W,D):
    """Matriz de factores para cada fila (empresa, hora de entrada)."""
    b=(pd.to_datetime(t.t,unit="s",utc=True).dt.floor("30min")-pd.Timedelta(minutes=30*(1+I.RETRASO))); i=g.get_indexer(b); e=t.s.map({s:j for j,s in enumerate(EMP)}).values
    ok=(i>=0)[:,None]; w=np.where(ok,W[i],0); d=np.where(ok,D[i,e],0)
    c=np.c_[np.ones(len(t)),t.r1h.fillna(0)*100,t.rdia.fillna(0)*100,t.br1h.fillna(0)*100*SO[e]]
    return np.c_[w*SO[e][:,None],w*SG[e][:,None],d,c]
def previa(c):
    x=c["categorias"].values(); du=np.array([z["duda"] for z in x]); mu=np.r_[[z["petroleo"] for z in x],[z["gas"] for z in x],[z["directo"] for z in x],0,0,0,0]
    return mu,1/np.r_[du,du,du,.03,.05,.05,.1]**2
def ajusta(X,y,var,edad,c):
    """Pesos posteriores (media y covarianza)."""
    mu,L=previa(c); w=TEMPLE*.5**(edad/OLVIDO)/var; H=np.diag(L)+(X*w[:,None]).T@X; V=np.linalg.inv(H); return V@(L*mu+X.T@(w*y)),V

# ---------- examen y aprendizaje ----------
def datos(v,d,c,diario=None,bloques=None):
    t=I.tabla(I.limpia(v,diario),bloques if bloques is not None else I.lee_bloques(),diario=diario).dropna(subset=["y","vol"]); t=t[t.t>=pd.Timestamp(min(d)).timestamp()+25*86400].reset_index(drop=True); g,W,D=intensidades(d,c)   # solo desde que hay noticias con que comparar
    X=filas(t,g,W,D); y=np.clip(t.y.values*100,-8,8); var=np.maximum(t.vol.values*100,.15)**2*I.VELAS; return t,X,y,var,(g,W,D)
def examina(t,X,y,var,c):
    """Aprende con el pasado, predice el mes siguiente, avanza."""
    dias=np.sort(t.d.unique()); nd=np.searchsorted(dias,t.d.values); pa=np.full(len(t),np.nan); mu=previa(c)[0]
    for i in range(60,len(dias),21):
        tr=nd<i-1; te=(nd>=i)&(nd<i+21); m,_=ajusta(X[tr],y[tr],var[tr],i-nd[tr],c); pa[te]=X[te]@m
    ok=~np.isnan(pa); z=t[ok].assign(p=pa[ok],yy=y[ok],p0=X[ok]@mu)
    def nota(p):
        z["lado"]=np.where(abs(p)>=UMBRAL,np.sign(p),0).astype(int); r=I.resumen(z)
        r["mejora"]=round(float(1-((z.yy-p)**2).sum()/(z.yy**2).sum())*100,3); r["relacion"]=round(float(np.corrcoef(p,z.yy)[0,1]),3) if p.std()>0 else 0; return r
    ap=nota(z.p); ini=nota(z.p0); siempre=I.resumen(z.assign(lado=1))
    return dict(aprendido=ap,inicial=ini,siempre=siempre,desde=str(z.d.min()),hasta=str(z.d.max())),z
def controles(r,z,t,X,y,var,c,fx,semanas=(5,8,11,14,17,20)):
    """Intenta desmontar el resultado: sin noticias, con las noticias de otra fecha y sin sus 5 mejores días."""
    K=len(c["categorias"]); X0=X.copy(); X0[:,:3*K]=0; r["solo_precio"]=examina(t,X0,y,var,c)[0]["aprendido"]; g,W,D=fx
    r["placebos"]=[float(examina(t,filas(t,g,np.roll(W,s*336,0),np.roll(D,s*336,0)),y,var,c)[0]["aprendido"]["media"]) for s in semanas]
    o=I.sin_solape(z.assign(lado=np.where(abs(z.p)>=UMBRAL,np.sign(z.p),0).astype(int))).copy(); o["neto"]=(o.lado*o.y-RIESGO["coste"])*100
    dias=o.groupby("d").neto.sum().sort_values(ascending=False).index[:5] if len(o) else []; q=o[~o.d.isin(dias)]; r["sin5"]=round(float(q.neto.mean()),3) if len(q) else 0.; return r
def requisitos(r):
    a=r["aprendido"]; return [["Al menos 200 operaciones con datos no vistos",a["operaciones"]>=200],["Gana dinero después de costes",a["media"]>0],["No se explica por azar",bool(a["ic"] and a["ic"][0]>0)],
      ["Acierta el % mejor que decir «no se moverá»",a["mejora"]>0],["Mejora a comprar siempre",a["media"]>r["siempre"]["media"]],
      ["Las noticias aportan: gana más que mirando solo el precio",a["media"]>r["solo_precio"]["media"]],["Importa la fecha: gana más que con noticias de otra semana",a["media"]>max(r["placebos"])],["No depende de sus 5 mejores días",r["sin5"]>0]]
def aprende(v=None):
    """Reaprende con todo el histórico y, si Claude ha propuesto otra versión de categorías, la enfrenta a la actual."""
    from . import precios
    d=lee()
    if not d: raise SystemExit("Aún no hay titulares históricos")
    v=v if v is not None else I.actualiza_velas(); dia=precios.leer() if precios.F.exists() else None; blo=I.lee_bloques(); c=carga(); t,X,y,var,fx=datos(v,d,c,dia,blo); r,z=examina(t,X,y,var,c)
    recorrido.aprende(v,dia)
    fi=DATOS/"intentos.json"; hist=json.loads(fi.read_text()) if fi.exists() else []; fc=DATOS/"candidata.json"
    if fc.exists():
        try:
            q=revisa(json.loads(fc.read_text()))
            if q["version"]!=c["version"] and not any(h["version"]==q["version"] for h in hist):
                t2,X2,y2,var2,fx2=datos(v,d,q,dia,blo); r2,z2=examina(t2,X2,y2,var2,q); a,b=r["aprendido"],r2["aprendido"]; gana=b["mejora"]>a["mejora"]+.02 and b["media"]>=a["media"]
                hist.append(dict(version=q["version"],fecha=str(datetime.now(UTC).date()),nota=str(q.get("nota",""))[:300],mejora=b["mejora"],antes=a["mejora"],adoptada=bool(gana)))
                if gana: (DATOS/"categorias.json").write_text(json.dumps(q,ensure_ascii=False)); c,t,X,y,var,fx,r,z=q,t2,X2,y2,var2,fx2,r2,z2
        except Exception as e: print("Candidata descartada:",repr(e))
    r=controles(r,z,t,X,y,var,c,fx); fi.write_text(json.dumps(hist,ensure_ascii=False)); dias=np.sort(t.d.unique()); m,V=ajusta(X,y,var,len(dias)-np.searchsorted(dias,t.d.values),c); mu,_=previa(c); ks=list(c["categorias"]); K=len(ks); sd=np.sqrt(np.diag(V))
    vol=t.groupby("s").vol.last().reindex(EMP)*100*sqrt(I.VELAS); req=requisitos(r); val=all(q[1] for q in req)
    np.savez(ESTADO,m=m,V=V,vol=vol.fillna(1).values,version=c["version"],val=val); g,W,D=fx; cat=[]; ej={}; otros={}; cl=clasificador(c)[1]
    for h in sorted(d)[-48*30:]:
        for p,ti,me,gs in d[h]:
            k=cl(ti)
            if k>-2: (ej.setdefault(k,{}) if k>=0 else otros)[ti]=me
    dd=pd.Series(g.strftime("%Y-%m-%d"))
    for k,n in enumerate(ks): cat.append(dict(k=n,nombre=c["categorias"][n]["nombre"],inicial=[round(float(mu[k+j*K]),3) for j in range(3)],peso=[round(float(m[k+j*K]),3) for j in range(3)],duda=round(float(sd[k]),3),dias=int(dd[W[:,k]>1].nunique()),ejemplos=[a for a,_ in sorted(ej.get(k,{}).items(),key=lambda q:-q[1])[:3]]))
    # fallos gordos: para que Claude los estudie en su revisión
    z["err"]=z.yy-z.p; f=z[z.petroleo>=.6].groupby("t").agg(d=("d","first"),real=("yy","mean"),pred=("p","mean")); f["e"]=(f.real-f.pred).abs(); fal=[]
    for tt,q in f.sort_values("e",ascending=False).drop_duplicates("d").head(15).iterrows():
        h0=datetime.fromtimestamp(tt,UTC); w=[x for k in range(2,8) for x in d.get(I.bloque(h0-timedelta(minutes=30*k)),[])]; fal.append(dict(t=h0.isoformat(),real=round(q.real,2),esperado=round(q.pred,2),titulares=[x[1] for x in sorted(w,key=lambda x:-x[2])[:6]]))
    out=dict(generado=str(datetime.now(UTC).date()),version=c["version"],nota=c.get("nota",""),validado=val,requisitos=[[a,bool(b)] for a,b in req],examen=r,categorias=cat,fallos=fal,sin_categoria=[a for a,_ in sorted(otros.items(),key=lambda q:-q[1])[:40]],versiones=hist[-20:])
    WEB.joinpath("aprendizaje.json").write_text(json.dumps(out,ensure_ascii=False,default=float)); print("Motor v",c["version"],"validado:",val,r["aprendido"],"inicial:",r["inicial"]); return out

# ---------- en vivo ----------
def valida_lectura(j,c,ahora,horas=12):
    """Comprueba lo que ha leído Claude. Devuelve None si está caducado o mal hecho."""
    try:
        t=datetime.fromisoformat(j["t"]); 
        if t.tzinfo is None or not -600<(ahora-t).total_seconds()<horas*3600: return None
        ns=[]
        for n in j.get("noticias") or []:
            try: q=dict(titular=str(n["titular"])[:220],pais=n["pais"],categoria=n["categoria"],gravedad=int(n["gravedad"]),sorpresa=float(n["sorpresa"]))
            except (KeyError,TypeError,ValueError): continue
            if q["categoria"] in c["categorias"] and re.fullmatch("[A-Z]{3}",str(q["pais"])) and 1<=q["gravedad"]<=5 and 0<=q["sorpresa"]<=1: ns.append(q)
        return dict(t=j["t"],resumen=str(j.get("resumen",""))[:500],noticias=ns[:40])
    except Exception as e: print("Lectura descartada:",repr(e)); return None
def vivo(lectura=None,precio=None,ahora=None,rec=None):
    """Estado actual del motor: % esperado por empresa y de dónde sale. precio: fila de I.tabla con lo último de cada bolsa abierta."""
    ahora=ahora or datetime.now(UTC); c=carga(); ks=list(c["categorias"]); K=len(ks); mu,_=previa(c); m=mu; vol=np.full(len(EMP),1.1); V=None; ent=val=False
    if ESTADO.exists():
        z=np.load(ESTADO)
        if int(z["version"])==c["version"] and len(z["m"])==len(mu): m,V,vol,ent,val=z["m"],z["V"],z["vol"],True,bool(z["val"])
    W=np.zeros(K); D=np.zeros((len(EMP),K)); tit={k:[] for k in range(K)}; d=lee(35)
    if len(d)>400:                                             # hace falta contexto para saber qué es «más de lo normal»
        g,w,dd=intensidades(d,c)
        if (ahora-g[-1].to_pydatetime()).total_seconds()<3*3600: W,D=w[-1].astype(float).copy(),dd[-1].astype(float).copy()
        cl=clasificador(c)[1]
        for h in sorted(d)[-8:]:
            for p,t,me,gs in sorted(d[h],key=lambda x:-x[2]):
                k=cl(t)
                if k>=0 and len(tit[k])<3 and t not in tit[k]: tit[k].append(t)
    if lectura:                                                # lo que Claude ha leído sustituye al recuento automático de esa categoría
        h=max(0,(ahora-datetime.fromisoformat(lectura["t"])).total_seconds()/3600)
        for k in {ks.index(n["categoria"]) for n in lectura["noticias"]}:
            N=[n for n in lectura["noticias"] if ks.index(n["categoria"])==k]; f=.5**(h/c["categorias"][ks[k]]["vida_h"]); I3=lambda n:3*n["gravedad"]/5*n["sorpresa"]*f
            W[k]=max(I3(n)*CRITICO.get(n["pais"],.1) for n in N); D[:,k]=np.max([I3(n)*(EXP[:,IP[n["pais"]]] if n["pais"] in IP else np.zeros(len(EMP))) for n in N],axis=0)
            tit[k]=[n["titular"] for n in sorted(N,key=I3,reverse=True)][:3]
    emp=[]
    for j,s in enumerate(EMP):
        co=np.zeros(4)
        if precio is not None and s in precio.index:
            r=precio.loc[s]; co=np.nan_to_num(np.array([1,r.r1h*100,r.rdia*100,r.br1h*100*SO[j]],float))
        x=np.r_[W*SO[j],W*SG[j],D[j],co]; e=float(x@m); sd=sqrt(vol[j]**2+(float(x@V@x) if V is not None else 0)); ap=[(k,float(W[k]*SO[j]*m[k]+W[k]*SG[j]*m[K+k]+D[j,k]*m[2*K+k])) for k in range(K)]
        emp.append(dict(s=s,esperado=round(e,2),bajo=round(e-1.28*sd,2),alto=round(e+1.28*sd,2),prob=round(50*(1+erf(e/sd/sqrt(2)))),inercia=round(float(co@m[3*K:]),2),aporta=[dict(k=ks[k],v=round(q,2)) for k,q in sorted(ap,key=lambda q:-abs(q[1]))[:4] if abs(q)>=.01]))
    rx,rk=rec or ({},None)
    for e in emp:
        if e["s"] in rx: e["recorrido"]=rx[e["s"]]
    out=dict(recorrido={k:rk[k] for k in("r2","r2_simple","n","dentro80","valido","ruido","tabla")} if rk else None,t=ahora.isoformat(timespec="seconds"),version=c["version"],entrenado=ent,validado=val,umbral=round(UMBRAL,2),resumen=(lectura or {}).get("resumen",""),lectura=(lectura or {}).get("t"),
      activas=[dict(k=ks[k],nombre=c["categorias"][ks[k]]["nombre"],intensidad=round(float(max(W[k],D[:,k].max())),2),peso=[round(float(m[k+q*K]),3) for q in range(3)],titulares=tit[k]) for k in np.argsort(-np.maximum(W,D.max(0))) if max(W[k],D[:,k].max())>=.2],empresas=sorted(emp,key=lambda e:-e["esperado"]),
      categorias=[dict(k=n,nombre=c["categorias"][n]["nombre"],inicial=[round(float(mu[k+q*K]),3) for q in range(3)],peso=[round(float(m[k+q*K]),3) for q in range(3)],vida=c["categorias"][n]["vida_h"]) for k,n in enumerate(ks)])
    WEB.joinpath("motor.json").write_text(json.dumps(out,ensure_ascii=False)); return out
def predicciones(o):
    n={a["k"]:a for a in o["activas"]}; return [dict(s=e["s"],metodo="claude",lado=1 if e["esperado"]>0 else -1,esperado=e["esperado"],fuerza=max(e["prob"],100-e["prob"]),por=[],titulares=[t for a in e["aporta"] if a["v"]*e["esperado"]>0 for t in n.get(a["k"],{}).get("titulares",[])[:1]][:2],neto=None) for e in o["empresas"] if abs(e["esperado"])>=UMBRAL and e["aporta"]]
