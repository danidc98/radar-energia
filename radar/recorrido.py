"""Cuánto se moverá cada acción (máximo-mínimo, en %) en las próximas 2 horas. No dice hacia dónde.
Es lo único que por ahora predice bien: sirve para poner stops con sentido, elegir tamaño y saber cuándo no hay nada que ganar."""
import json
from datetime import datetime,timezone
import numpy as np,pandas as pd
from .config import DATOS,EMPRESAS,RIESGO
from . import intradia as I
F=DATOS/"recorrido.json"; NOM=["m35","mh","m7","ult","br"]; NH=9
def base(v):
    """Una fila por vela con lo que se sabía al abrirla y, si existe, el recorrido de esas 2 horas (y)."""
    b=v[v.s=="BZ=F"].sort_values("t"); br=pd.Series((b.h.values/b.l.values-1)*100,b.t.values+3600).rolling(6,min_periods=2).mean()
    w=v[v.s!="BZ=F"].sort_values(["s","t"]).reset_index(drop=True); w["ran"]=(w.h/w.l-1)*100
    # una fila más por empresa: la próxima vela, de la que aún no se sabe nada
    u=w.groupby("s").tail(1).copy(); u["n0"]=w.groupby(["s","d"]).cumcount().loc[u.index]; u["futura"]=True; w["futura"]=False
    u["t"]+=3600; fin=u.n0>=w.groupby(["s","d"]).cumcount().groupby(w.s).max().reindex(u.s).values-1
    u.loc[fin.values,"d"]="próxima"; u[["o","h","l","c","ran"]]=np.nan; w=pd.concat([w,u.drop(columns="n0")],ignore_index=True).sort_values(["s","t"],kind="stable").reset_index(drop=True)
    gr=w.groupby(["s","d"]); w["n"]=gr.cumcount(); w["h1"],w["l1"]=gr.h.shift(-1),gr.l.shift(-1); w["y"]=(np.maximum(w.h,w.h1)/np.minimum(w.l,w.l1)-1)*100; w["ult"]=gr.ran.shift(1); g=w.groupby("s").ran
    w["m35"]=g.transform(lambda x:x.shift(1).rolling(35,min_periods=20).mean()); w["m7"]=g.transform(lambda x:x.shift(1).rolling(7,min_periods=4).mean()); w["mh"]=w.groupby(["s","n"]).ran.transform(lambda x:x.shift(1).rolling(10,min_periods=5).mean())
    i=np.searchsorted(br.index.values,w.t.values,side="right")-1; w["br"]=np.where(i>=0,br.values[np.maximum(i,0)],np.nan) if len(br) else np.nan
    w["sin_ult"]=w.ult.isna().astype(float); w["ult"]=w.ult.fillna(w.m7); w["mh"]=w.mh.fillna(w.m35); w["br"]=w.br.fillna(w.br.median() if w.br.notna().any() else 1.); return w
def X(w): return np.c_[np.log(w[NOM].clip(lower=.02)).values,w.sin_ult.values,np.eye(NH)[w.n.clip(upper=NH-1).values.astype(int)]]
def ajusta(x,y,l=300):
    mu,sd=x.mean(0),x.std(0)+1e-6; z=(x-mu)/sd; m=y.mean(); b=np.linalg.solve(z.T@z+l*np.eye(z.shape[1]),z.T@(y-m)); r=y-m-z@b; return dict(mu=mu,sd=sd,b=b,m=m,s=r.std())
def pred(k,x): return np.asarray(k["m"])+((x-np.asarray(k["mu"]))/np.asarray(k["sd"]))@np.asarray(k["b"])
def aprende(v,diario=None):
    w=base(I.limpia(v,diario)); t=w[(w.y>0)&w.m35.notna()&w.m7.notna()].reset_index(drop=True); x,y=X(t),np.log(t.y.clip(lower=.02)).values; mes=pd.to_datetime(t.d).dt.strftime("%Y-%m").values; ms=sorted(set(mes)); p=np.full(len(t),np.nan)
    for m in ms[4:]: tr=mes<m; te=mes==m; p[te]=pred(ajusta(x[tr],y[tr]),x[te])
    ok=~np.isnan(p); r2=lambda q:float(1-((y[ok]-q[ok])**2).sum()/((y[ok]-y[ok].mean())**2).sum()); ing=np.log(t.m35.clip(lower=.02)).values; ing=ing+(y-ing)[ok].mean(); a,b=r2(p),r2(ing)
    o2=t.o.values[ok]; mn=np.fmin(t.l,t.l1).values[ok]; mx=np.fmax(t.h,t.h1).values[ok]; e0=np.exp(p[ok]); con=np.r_[(o2/mn-1)*100/e0,(mx/o2-1)*100/e0]; ruido=[[f,round(float((con>=f).mean()*100))] for f in(.1,.25,.4,.5,.6,.75,1,1.25,1.5,2)]
    e=np.exp(p[ok]); q=pd.DataFrame(dict(e=e,y=t.y.values[ok])); q["k"]=pd.qcut(q.e,5,labels=False); k=ajusta(x,y); dentro=float((np.abs(y-p)[ok]<=1.28*k["s"]).mean())
    F.write_text(json.dumps({**{n:(z.tolist() if hasattr(z,"tolist") else float(z)) for n,z in k.items()},"r2":round(a,3),"r2_simple":round(b,3),"n":int(ok.sum()),"dentro80":round(dentro*100),"tabla":q.groupby("k").median().round(2).values.tolist(),"ruido":ruido,"valido":bool(a>b+.05 and a>.2),"fecha":str(datetime.now(timezone.utc).date())}))
    print("Recorrido: R²",round(a,3),"frente a",round(b,3),"| dentro del margen del 80 %:",round(dentro*100)); return json.loads(F.read_text())
def ahora(v,diario=None):
    """{empresa: (previsto, bajo, alto)} para las próximas 2 horas de mercado."""
    if not F.exists() or v is None: return {},None
    k=json.loads(F.read_text()); w=base(I.limpia(v,diario)); u=w[w.futura&w.m35.notna()&w.m7.notna()]
    if not len(u): return {},k
    p=pred(k,X(u)); return {s:(round(float(np.exp(z)),2),round(float(np.exp(z-1.28*k["s"])),2),round(float(np.exp(z+1.28*k["s"])),2)) for s,z in zip(u.s,p)},k
