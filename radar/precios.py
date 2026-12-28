"""Precios diarios (apertura, máximo, mínimo, cierre) de Yahoo Finance. Interfaz no oficial: puede cambiar."""
import json,time,urllib.request,urllib.parse
import pandas as pd
from .config import DATOS,WEB,EMPRESAS
F=DATOS/"precios.csv"
def uno(s,rango="3y"):
    u=f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range={rango}&interval=1d"
    for i in range(4):
        try:
            j=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=40))["chart"]["result"][0]
            q=j["indicators"]["quote"][0]; z=j["meta"]["exchangeTimezoneName"]
            d=pd.DataFrame(dict(fecha=pd.to_datetime(j["timestamp"],unit="s",utc=True).tz_convert(z).strftime("%Y-%m-%d"),o=q["open"],h=q["high"],l=q["low"],c=q["close"]))
            d["s"]=s
            # la sesión en curso no está cerrada: fuera
            fin=j["meta"].get("currentTradingPeriod",{}).get("regular",{}).get("end",0)
            if fin and time.time()<fin: d=d[d.fecha<pd.Timestamp(fin,unit="s",tz="UTC").tz_convert(z).strftime("%Y-%m-%d")]
            return d.dropna().drop_duplicates("fecha",keep="last")
        except Exception as e: err=e; time.sleep(3*(i+1))
    print("sin precio:",s,err)
def actualizar():
    ds=[d for s in [*EMPRESAS,"BZ=F"] if (d:=uno(s)) is not None]
    if not ds: raise SystemExit("Yahoo no responde; se conservan los precios anteriores")
    t=pd.concat(ds)
    if F.exists():
        v=pd.read_csv(F); t=pd.concat([v[~v.s.isin(t.s.unique())],t])
    t.to_csv(F,index=False); web(t); print(t.s.nunique(),"valores hasta",t.fecha.max())
def web(t):
    WEB.joinpath("precios.json").write_text(json.dumps({s:dict(f=g.fecha.tolist()[-520:],c=g.c.round(3).tolist()[-520:]) for s,g in t.groupby("s")}))
def leer(): return pd.read_csv(F)
def vivo():
    """Último precio de cada valor (con el retraso que aplique cada bolsa). Lo usa la pestaña Bolsa."""
    out={}
    for s in [*EMPRESAS,"BZ=F"]:
        u=f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range=1d&interval=5m"
        try:
            m=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=20))["chart"]["result"][0]["meta"]
            out[s]=dict(p=m["regularMarketPrice"],pc=m.get("previousClose") or m.get("chartPreviousClose"),t=m["regularMarketTime"],m=m.get("currency"))
        except Exception as e: print("sin precio reciente:",s,e)
    if out: WEB.joinpath("vivo.json").write_text(json.dumps(out))
    return len(out)
