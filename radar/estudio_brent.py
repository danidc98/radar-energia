"""Estudio de sucesos sobre el Brent al contado (EIA). Separa lo que se movió el día de la noticia
de lo que quedaba por ganar entrando DESPUÉS, y contrasta con una regla sin selección a posteriori."""
import json,sys,urllib.request
from pathlib import Path
import numpy as np,pandas as pd
BASE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(BASE/"datos"))
URL="https://raw.githubusercontent.com/datasets/oil-prices/main/data/brent-daily.csv"
COSTE=0.10   # % ida y vuelta (horquilla + deslizamiento), supuesto
INICIO="2024-12-20"

def cargar(actualizar=False):
    f=BASE/"datos/brent.csv"
    if actualizar:
        try: f.write_bytes(urllib.request.urlopen(URL,timeout=60).read())
        except Exception as e: print("Brent sin actualizar:",e)
    d=pd.read_csv(f); d.columns=["d","p"]; d.d=pd.to_datetime(d.d)
    s=d.set_index("d").p.astype(float).sort_index()
    return s[s>0]

def ic(x,n=5000,seed=7):
    x=np.asarray(x,float); x=x[~np.isnan(x)]
    if len(x)<4: return None
    m=np.random.default_rng(seed).choice(x,(n,len(x))).mean(1)
    return [round(float(v),2) for v in np.percentile(m,[2.5,97.5])]

def regla(s,desde,hasta=None,k=2.0):
    """Sin selección: TODOS los días con |rendimiento|>k·vol(60 sesiones previas). ¿Sigue al día siguiente?"""
    r=s.pct_change()*100; vol=r.rolling(60).std().shift(1)
    sig=np.sign(r).where(r.abs()>k*vol,0)
    out={}
    for h in (1,5):
        f=(s.shift(-h)/s-1)*100
        x=(sig*f)[sig!=0].loc[desde:hasta].dropna()
        out[f"h{h}"]=dict(n=len(x),media_bruta=round(x.mean(),2),media_neta=round(x.mean()-COSTE,2),
          aciertos=round((x>0).mean()*100),ic95=ic(x))
    return out

def estudiar(s):
    from catalogo import SUCESOS
    ix=s.index; filas=[]
    for f,tipo,pais,g,tit,url in SUCESOS:
        i=ix.searchsorted(pd.Timestamp(f))
        if i>=len(ix): continue
        c=lambda a,b: round((s.iloc[b]/s.iloc[a]-1)*100,2) if b<len(s) else None
        filas.append(dict(fecha=f,sesion=str(ix[i].date()),tipo=tipo,pais=pais,gravedad=g,titulo=tit,url=url,
          precio=s.iloc[i],dia0=c(i-1,i),d1=c(i,i+1),d5=c(i,i+5),d20=c(i,i+20)))
    t=pd.DataFrame(filas); res=[]
    for k,g in t.groupby("tipo"):
        a={c:g[c].astype(float) for c in("dia0","d1","d5","d20")}
        res.append(dict(tipo=k,n=len(g),**{c:round(v.mean(),2) for c,v in a.items()},
          sube0=int((a["dia0"]>0).sum()),sube1=int((a["d1"]>0).sum()),n1=int(a["d1"].notna().sum()),
          ic0=ic(a["dia0"]),ic1=ic(a["d1"]),ic5=ic(a["d5"])))
    grav=[dict(gravedad=int(k),n=len(g),abs0=round(g.dia0.abs().mean(),2)) for k,g in t.groupby("gravedad")]
    r=s.pct_change()*100; v=s[INICIO:]
    normal=round(r[INICIO:].drop(pd.to_datetime(t.sesion.unique())).abs().mean(),2)
    return dict(generado=str(pd.Timestamp.now().date()),hasta=str(s.index[-1].date()),coste=COSTE,
      serie=[[str(i.date()),p] for i,p in v.items()],sucesos=filas,tipos=res,gravedad=grav,abs_normal=normal,
      vol=dict(antes=round(r[INICIO:"2026-02-27"].std(),2),despues=round(r["2026-02-28":].std(),2)),
      regla=dict(dos_anios=regla(s,INICIO),antes_guerra=regla(s,INICIO,"2026-02-27"),guerra=regla(s,"2026-02-28"),historia=regla(s,"1988-01-01")))

def main(actualizar=False):
    d=estudiar(cargar(actualizar))
    (BASE/"site/data/brent.json").write_text(json.dumps(d,ensure_ascii=False,allow_nan=False).replace("NaN","null"))
    return d
if __name__=="__main__":
    d=main()
    for x in d["tipos"]: print(x)
    print(d["gravedad"],d["abs_normal"],d["vol"],d["hasta"]); print(json.dumps(d["regla"],indent=0))
    for x in d["sucesos"]: print(x["sesion"],x["tipo"],x["dia0"],x["d1"],x["d5"])
