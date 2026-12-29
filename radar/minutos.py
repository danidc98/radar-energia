"""¿Queda algo que ganar en los primeros minutos después de una noticia? Estudio con velas de 1 minuto y noticias
con hora exacta (Alpaca, cuenta gratuita). Reglas FIJADAS el 29-12-2026, antes de ver ningún dato:

  - Desarrollo: hasta el 30-6-2025, para elegir retraso y duración. Examen final: desde el 1-7-2025, una sola vez.
  - Dos métodos: «ola» (seguir el precio si la noticia lo mueve con fuerza y volumen) y «texto» (aprende las palabras).
  - Hay ventaja solo si en el examen final: ≥100 operaciones, beneficio neto con 0,12 % de coste, intervalo del 97,5 %
    por encima de cero (son dos métodos), sin depender de sus 5 mejores días y, en «ola», mejor que saltos iguales sin noticia.
No se guardan ni se publican los datos de Alpaca: solo los resúmenes."""
import json,os,re,time,urllib.request,urllib.parse
from datetime import datetime,timezone
import numpy as np,pandas as pd
from .config import WEB,RIESGO
from .analisis import llano
SIM=["XOM","CVX","COP","EOG","OXY","SLB","HAL","VLO","LNG","FRO","FSLR","SHEL","BP","TTE","E","EQNR","USO","XLE"]
DESDE="2022-01-01"; CORTE="2025-07-01"; RETRASOS=(1,2,5,15); DURACION=(15,30,60,120); COSTE=RIESGO["coste"]*100; M=390; KSIGMA=3; KVOL=3
# titulares que solo cuentan que la acción ya se ha movido: no son noticia
ECO=re.compile(r"(?:shares?|stocks?) (?:are |is )?(?:trading|moving|up|down|higher|lower|rall|fall|ris|surg|plung|slid)|movers|why .{0,40}(?:shares|stock)|52.week|premarket|after.hours|stocks? (?:to watch|that)|options? (?:activity|alert|trad)|whale|short interest|if you invested|here'?s how much")
def _pide(ruta,**p):
    """Recorre todas las páginas respetando el límite de 200 consultas por minuto."""
    k,s=os.environ.get("ALPACA_KEY"),os.environ.get("ALPACA_SECRET")
    if not k or not s: raise SystemExit("Faltan los secretos ALPACA_KEY y ALPACA_SECRET")
    tok=None
    while True:
        u="https://data.alpaca.markets/"+ruta+"?"+urllib.parse.urlencode({**p,**({"page_token":tok} if tok else {})})
        for i in range(6):
            try: j=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"APCA-API-KEY-ID":k,"APCA-API-SECRET-KEY":s}),timeout=60)); break
            except urllib.error.HTTPError as e:
                if e.code in(401,403): raise SystemExit(f"Alpaca rechaza la consulta ({e.code}): {e.read()[:200].decode('utf8','replace')}")
                time.sleep(5*(i+1))
            except Exception: time.sleep(5*(i+1))
        else: raise SystemExit("Alpaca no responde")
        yield j; tok=j.get("next_page_token"); time.sleep(.32)
        if not tok: return
def baja(fin):
    vel=[]
    for s in SIM:
        n=0
        for j in _pide("v2/stocks/bars",symbols=s,timeframe="1Min",start=DESDE,end=fin,limit=10000,feed="sip",adjustment="split"):
            for z in (j.get("bars") or {}).get(s,[]): vel.append((s,z["t"],z["o"],z["c"],z["v"])); n+=1
        print(s,n,"velas",flush=True)
    v=pd.DataFrame(vel,columns=["s","t","o","c","v"]); v["t"]=pd.to_datetime(v.t,utc=True); no=[]
    for j in _pide("v1beta1/news",symbols=",".join(SIM),start=DESDE,end=fin,limit=50,sort="asc",include_content="false"): no+=[(z["created_at"],z["headline"],z["symbols"]) for z in j.get("news") or []]
    print(len(no),"noticias",flush=True); return v,pd.DataFrame(no,columns=["t","titular","simbolos"]).assign(t=lambda x:pd.to_datetime(x.t,utc=True))
def rejilla(v):
    """Por empresa y sesión regular: apertura, cierre y volumen de los 390 minutos."""
    e=v.t.dt.tz_convert("America/New_York"); m=e.dt.hour*60+e.dt.minute-570; v=v.assign(m=m,d=e.dt.strftime("%Y-%m-%d"))[(m>=0)&(m<M)]; R={}
    for (s,d),g in v.groupby(["s","d"]):
        if len(g)<200: continue
        c=np.full(M,np.nan); o=c.copy(); q=np.zeros(M); c[g.m]=g.c; o[g.m]=g.o; q[g.m]=g.v; c=pd.Series(c).ffill().bfill().values; an=np.r_[c[0],c[:-1]]; R[s,d]=(np.where(np.isnan(o),an,o),c,q)
    return R
def sucesos(n,R):
    """Primera noticia de cada empresa en una hora, con sesión abierta y sin titulares que solo cuentan el movimiento."""
    e=n.t.dt.tz_convert("America/New_York"); n=n.assign(m=e.dt.hour*60+e.dt.minute-570,d=e.dt.strftime("%Y-%m-%d")).sort_values("t"); ult={}; f=[]
    for r in n.itertuples():
        l=llano(r.titular)
        if not 5<=r.m<M-20 or ECO.search(l): continue
        ss=[s for s in r.simbolos if s in SIM]
        if len(r.simbolos)>4 and not {"USO","XLE"}&set(ss): continue
        for s in ss:
            if (s,r.d) not in R or r.m-ult.get((s,r.d),-99)<60: continue
            ult[s,r.d]=r.m; f.append((s,r.d,r.m,l))
    return pd.DataFrame(f,columns=["s","d","m","l"])
def mide(ev,R):
    """Para cada suceso: salto hasta decidir, fuerza, volumen y resultado posterior. Se entra en la apertura del minuto SIGUIENTE a decidir."""
    out=[]
    for r in ev.itertuples():
        o,c,q=R[r.s,r.d]; a=c[r.m-1]; ini=max(1,r.m-60); sg=np.std(np.diff(np.log(c[ini-1:r.m])))+1e-5 if r.m-ini>=4 else np.nan; vm=np.median(q[ini:r.m])+1; z={}
        for k in RETRASOS:
            i=r.m+k
            if i+1>=M: continue
            z[f"x{k}"]=np.log(c[i]/a); z[f"f{k}"]=abs(z[f"x{k}"])/(sg*(k+1)**.5); z[f"q{k}"]=q[r.m:i+1].mean()/vm
            for h in DURACION: z[f"y{k}_{h}"]=(c[min(M-1,i+h)]/o[i+1]-1)*100
        i=min(M-1,r.m+30); z["reac"]=np.log(c[i]/a)/(sg*31**.5); out.append(z)
    return pd.concat([ev.reset_index(drop=True),pd.DataFrame(out)],axis=1)
def nota(d,y,lado,conf=97.5):
    x=pd.DataFrame(dict(d=d.values,n=lado*y-COSTE)).dropna(); 
    if len(x)<20: return dict(n=len(x),neta=None,bruta=None,aciertos=None,ic=None,sin5=None,t=-9.)
    g=x.groupby("d").n.agg(["sum","count"]).values; i=np.random.default_rng(5).integers(0,len(g),(3000,len(g))); s=g[i].sum(1); b=s[:,0]/s[:,1]; w=x.groupby("d").n.sum().sort_values(ascending=False).index[:5]; r=x[~x.d.isin(w)].n
    return dict(n=len(x),neta=round(x.n.mean(),3),bruta=round(x.n.mean()+COSTE,3),aciertos=round((x.n>0).mean()*100),ic=[round(float(q),3) for q in np.percentile(b,[(100-conf)/2,(100+conf)/2])],sin5=round(float(r.mean()),3) if len(r) else 0.,t=round(float(x.n.mean()/(b.std()+1e-9)),2))
def ola(e,k): return np.where((e[f"f{k}"]>=KSIGMA)&(e[f"q{k}"]>=KVOL),np.sign(e[f"x{k}"]),0)
def texto(e):
    """Predicción por texto, entrenada cada trimestre solo con noticias anteriores."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import Ridge
    tr=pd.to_datetime(e.d).dt.to_period("Q").astype(str).values; p=np.zeros(len(e)); y=e.reac.clip(-6,6).fillna(0).values
    for q in sorted(set(tr))[3:]:
        a,b=tr<q,tr==q; V=TfidfVectorizer(ngram_range=(1,2),min_df=5,max_features=30000,sublinear_tf=True); X=V.fit_transform(e.l[a]); r=Ridge(alpha=10).fit(X,y[a]); u=np.quantile(np.abs(r.predict(X)),.8); z=r.predict(V.transform(e.l[b])); p[b]=np.where(np.abs(z)>=u*.5,np.sign(z),0)
    return p
def saltos_sin_noticia(ev,R,n=40000,seed=11):
    """Mismos saltos de precio y volumen, pero sin noticia en la hora anterior ni posterior."""
    g=np.random.default_rng(seed); ks=list(R); con={}; f=[]
    for r in ev.itertuples(): con.setdefault((r.s,r.d),[]).append(r.m)
    for i in g.integers(0,len(ks),n):
        m=int(g.integers(5,M-20)); k=ks[i]
        if all(abs(m-z)>60 for z in con.get(k,[])): f.append((*k,m,""))
    return pd.DataFrame(f,columns=["s","d","m","l"])
def analiza(v,n):
    R=rejilla(v); ev=sucesos(n,R); e=mide(ev,R); p=mide(saltos_sin_noticia(ev,R),R); dev=(e.d<CORTE).values; fin=~dev; tx=texto(e); met={}; tab=[]
    for nom in("ola","texto"):
        op=[]
        for k in RETRASOS:
            l=ola(e,k) if nom=="ola" else tx
            for h in DURACION:
                a=dev&(l!=0); r=nota(e.d[a],e[f"y{k}_{h}"][a],l[a]); op.append((r["t"] if r["n"]>=200 else -9,k,h,r)); tab.append(dict(metodo=nom,retraso=k,duracion=h,n=r["n"],bruta=r["bruta"],neta=r["neta"]))
        t,k,h,r=max(op,key=lambda q:q[0]); l=ola(e,k) if nom=="ola" else tx; b=fin&(l!=0); f=nota(e.d[b],e[f"y{k}_{h}"][b],l[b]); x=dict(retraso=k,duracion=h,desarrollo=r,final=f)
        req=[["Al menos 100 operaciones en el examen final",f["n"]>=100],["Gana dinero después de costes",bool(f["neta"] and f["neta"]>0)],["No se explica por azar",bool(f["ic"] and f["ic"][0]>0)],["No depende de sus 5 mejores días",bool(f["sin5"] and f["sin5"]>0)]]
        if nom=="ola": lp=ola(p,k); q=(p.d>=CORTE).values&(lp!=0); x["sin_noticia"]=nota(p.d[q],p[f"y{k}_{h}"][q],lp[q]); req.append(["Gana más que los saltos sin noticia",bool(f["neta"] is not None and f["neta"]>(x["sin_noticia"]["neta"] if x["sin_noticia"]["neta"] is not None else -9))])
        x["requisitos"]=req; x["superado"]=all(q[1] for q in req); met[nom]=x
    return dict(generado=str(datetime.now(timezone.utc).date()),desde=str(e.d.min()),hasta=str(e.d.max()),corte=CORTE,coste=round(COSTE,2),eventos=len(e),metodos=met,tabla=tab,superado=any(x["superado"] for x in met.values()))
def estudiar():
    fin=(pd.Timestamp.now(tz="UTC")-pd.Timedelta(days=1)).strftime("%Y-%m-%d"); r=analiza(*baja(fin)); WEB.joinpath("minutos.json").write_text(json.dumps(r,ensure_ascii=False,default=float)); print(json.dumps({k:{a:b for a,b in x.items() if a!="requisitos"} for k,x in r["metodos"].items()},ensure_ascii=False,default=float)); print("VENTAJA EN LOS PRIMEROS MINUTOS:",r["superado"])
