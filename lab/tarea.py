import json,os,sys,time,re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from multiprocessing import Pool
from pathlib import Path
import numpy as np,pandas as pd,urllib3
sys.path.insert(0,str(Path(__file__).parent)); from puntos import TODOS
S=Path("salida"); S.mkdir(exist_ok=True); LEADS=list(range(12,385,12)); LA=np.array([p[1] for p in TODOS]); LO=np.array([p[2] for p in TODOS])%360
H=None
def http():
    global H
    if H is None: H=urllib3.PoolManager(maxsize=40,block=True,retries=False,timeout=urllib3.Timeout(10,40),headers={"User-Agent":"radar-energia (estudio personal)"})
    return H
def pide(u,r=None):
    for i in range(4):
        try:
            x=http().request("GET",u,headers={"Range":r} if r else None)
            if x.status in(200,206): return x.data
            if x.status in(403,404): return None
        except Exception: pass
        time.sleep(.5*(i+1)**2)
    return None
IDX={}
def interp(ni,nj,paso):
    if (ni,nj) not in IDX:
        y=(90-LA)/paso; x=LO/paso; i0=np.floor(y).astype(int); j0=np.floor(x).astype(int); fy,fx=y-i0,x-j0; i1=np.minimum(i0+1,nj-1); j1=(j0+1)%ni
        IDX[ni,nj]=(np.c_[i0*ni+j0,i0*ni+j1,i1*ni+j0,i1*ni+j1],np.c_[(1-fy)*(1-fx),(1-fy)*fx,fy*(1-fx),fy*fx])
    return IDX[ni,nj]
def decodifica(b):
    import eccodes as e
    h=e.codes_new_from_message(b)
    try:
        ni,nj=e.codes_get(h,"Ni"),e.codes_get(h,"Nj"); assert e.codes_get(h,"latitudeOfFirstGridPointInDegrees")==90 and e.codes_get(h,"longitudeOfFirstGridPointInDegrees") in(0,180,-180); v=e.codes_get_values(h); of=e.codes_get(h,"longitudeOfFirstGridPointInDegrees")
    finally: e.codes_release(h)
    if of: v=np.roll(v.reshape(nj,ni),ni//2,axis=1).ravel()
    k,w=interp(ni,nj,360/ni); return (v[k]*w).sum(1)-273.15
def url(m,d,c,f):
    ds=d.strftime("%Y%m%d")
    if m=="gefs": return f"https://noaa-gefs-pds.s3.amazonaws.com/gefs.{ds}/{c:02d}/atmos/pgrb2ap5/geavg.t{c:02d}z.pgrb2a.0p50.f{f:03d}"
    return f"https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{ds}/{c:02d}/"+("atmos/" if ds>="20210323" or (ds=="20210322" and c>=12) else "")+f"gfs.t{c:02d}z.pgrb2.1p00.f{f:03d}"
def pieza(a):
    m,d,c,f=a; u=url(m,d,c,f); t=pide(u+".idx")
    if not t: return None
    l=t.decode("utf8","replace").split("\n")
    for i,x in enumerate(l):
        if ":TMP:2 m above ground:" in x:
            ini=int(x.split(":")[1]); fin=int(l[i+1].split(":")[1])-1 if i+1<len(l) and l[i+1] else ""; b=pide(u,f"bytes={ini}-{fin}")
            try: return decodifica(b) if b else None
            except Exception as e: print("mal",a,repr(e)[:80]); return None
def bloque(a):
    m,ds,c=a; T=[(m,d,c,f) for d in ds for f in LEADS]
    with ThreadPoolExecutor(36) as ex: r=list(ex.map(pieza,T))
    o=np.full((len(T),len(TODOS)),np.nan,np.float32)
    for i,x in enumerate(r):
        if x is not None: o[i]=x
    return o.reshape(len(ds),len(LEADS),len(TODOS))
def modelo(m,ini,ciclos,fin):
    t0=time.time(); ds=[d.to_pydatetime() for d in pd.date_range(ini,fin)]; tr=[ds[i:i+12] for i in range(0,len(ds),12)]; R={}
    with Pool(6) as p:
        for c in ciclos: R[c]=np.concatenate(p.map(bloque,[(m,x,c) for x in tr],chunksize=1)); print(m,c,R[c].shape,"faltan",round(float(np.isnan(R[c][:,:,0]).mean()),4),f"{time.time()-t0:.0f}s",flush=True)
    np.savez_compressed(S/f"tiempo_{m}.npz",dias=np.array([d.strftime("%Y-%m-%d") for d in ds]),leads=LEADS,ciclos=ciclos,t=np.stack([np.where(np.isnan(R[c]),-32000,np.round(R[c]*100)).astype(np.int16) for c in ciclos]))
Y="https://query1.finance.yahoo.com/v8/finance/chart/"
def yahoo(s,r,i):
    for k in range(3):
        try:
            x=http().request("GET",f"{Y}{s}?range={r}&interval={i}&events=split",headers={"User-Agent":"Mozilla/5.0"})
            if x.status==404: return None
            j=json.loads(x.data)["chart"]["result"][0]; q=j["indicators"]["quote"][0]; z=j["meta"].get("gmtoffset",0)
            return pd.DataFrame(dict(s=s,t=j["timestamp"],o=q["open"],h=q["high"],l=q["low"],c=q["close"],v=q["volume"])).dropna(subset=["c"])
        except Exception as e: err=e; time.sleep(2+3*k)
    print("yahoo",s,i,repr(err)[:100])
def precios():
    dd=[]; hh=[]
    for s in "NG=F TTF=F UNG BOIL KOLD EQT AR RRC CTRA EXE LNG XLE SPY XOM CVX EQNR.OL RWE.DE ENGI.PA CL=F BZ=F ^VIX".split():
        x=yahoo(s,"10y","1d"); 
        if x is not None: dd.append(x)
    for s in "NG=F TTF=F UNG BOIL KOLD EQT AR RRC CTRA EXE LNG XLE EQNR.OL RWE.DE".split():
        x=yahoo(s,"730d","1h")
        if x is not None: hh.append(x)
    n=0
    for a in range(20,29):
        for m in "FGHJKMNQUVXZ":
            x=yahoo(f"NG{m}{a}.NYM","10y","1d")
            if x is not None and len(x): dd.append(x); n+=1
    print("contratos sueltos",n); pd.concat(dd).to_csv(S/"diario.csv.gz",index=False); pd.concat(hh).to_csv(S/"horario.csv.gz",index=False); print(pd.concat(dd).groupby("s").t.agg(["min","max","size"]).to_string()); print(pd.concat(hh).groupby("s").t.agg(["min","max","size"]).to_string())
def publicacion(ini):
    """Hora a la que NOAA publicó cada archivo (LastModified en su almacén público)"""
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date
    def uno(a):
        m,d,c=a; ds=d.strftime("%Y%m%d"); f=[]
        if m=="gefs": b,pre="noaa-gefs-pds",f"gefs.{ds}/{c:02d}/atmos/pgrb2ap5/geavg.t{c:02d}z.pgrb2a.0p50.f"
        else: b,pre="noaa-gfs-bdp-pds",f"gfs.{ds}/{c:02d}/atmos/gfs.t{c:02d}z.pgrb2.1p00.f"
        x=pide(f"https://{b}.s3.amazonaws.com/?list-type=2&max-keys=1000&prefix={pre}")
        if x:
            for k,t in re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified>",x.decode()):
                if k.endswith(".idx"): continue
                l=k.rsplit(".f",1)[-1]
                if l.isdigit() and int(l)%12==0: f.append((m,ds,c,int(l),t[:19]))
        return f
    T=[(m,d,c) for m in("gefs","gfs") for d in pd.date_range(ini,datetime.now(timezone.utc).date()) for c in(0,6,12,18)]
    with ThreadPoolExecutor(24) as ex: r=[y for x in ex.map(uno,T) for y in x]
    p=pd.DataFrame(r,columns=["m","dia","ciclo","lead","t"]); p.to_csv(S/"publicacion.csv.gz",index=False); print("publicación",len(p)); print(p[p.dia==p.dia.max()].groupby(["m","ciclo"]).t.agg(["min","max","size"]))
def minutos():
    ah=int(time.time()); o=[]
    for s in ("NG=F","UNG","TTF=F","EQT","BOIL"):
        for i,dias,paso in(("5m",59,20),("1m",28,7)):
            for k in range(0,dias,paso):
                b=ah-86400*k; a=max(b-86400*paso,ah-86400*dias)
                for e in range(3):
                    try:
                        x=http().request("GET",f"{Y}{s}?period1={a}&period2={b}&interval={i}",headers={"User-Agent":"Mozilla/5.0"}); j=json.loads(x.data)["chart"]["result"][0]; q=j["indicators"]["quote"][0]; o.append(pd.DataFrame(dict(s=s,i=i,t=j["timestamp"],o=q["open"],h=q["high"],l=q["low"],c=q["close"],v=q["volume"])).dropna(subset=["c"])); break
                    except Exception as e_: err=e_; time.sleep(2)
                else: print("minutos",s,i,k,repr(err)[:90])
    p=pd.concat(o).drop_duplicates(["s","i","t"]); p.to_csv(S/"minutos.csv.gz",index=False); print(p.groupby(["s","i"]).t.agg(["min","max","size"]))
def dukascopy(ini,s="GASCMDUSD"):
    """Velas de un minuto (compra y venta) del archivo histórico gratuito de Dukascopy"""
    import lzma,struct
    H=urllib3.PoolManager(maxsize=8,block=True,retries=False,timeout=urllib3.Timeout(10,40)); cod={}
    def uno(a):
        d,l=a
        for i in range(5):
            try:
                x=H.request("GET",f"https://datafeed.dukascopy.com/datafeed/{s}/{d.year}/{d.month-1:02d}/{d.day:02d}/{l}_candles_min_1.bi5"); cod[x.status]=cod.get(x.status,0)+1
                if x.status==404 or (x.status==200 and not x.data): return None
                if x.status==200:
                    b=lzma.decompress(x.data); r=np.frombuffer(b,dtype=np.dtype([("t",">i4"),("o",">i4"),("c",">i4"),("l",">i4"),("h",">i4"),("v",">f4")])); t0=int(datetime(d.year,d.month,d.day,tzinfo=timezone.utc).timestamp())
                    return pd.DataFrame({"t":t0+r["t"].astype(np.int64),"l":l,"o":r["o"].astype(np.int32),"h":r["h"].astype(np.int32),"lo":r["l"].astype(np.int32),"c":r["c"].astype(np.int32),"v":r["v"].astype(np.float32)})
                if x.status in(401,403): return None
            except Exception as e: cod[type(e).__name__]=cod.get(type(e).__name__,0)+1
            time.sleep(2*(i+1))
        return None
    T=[(d,l) for d in pd.date_range(ini,datetime.now(timezone.utc).date()) if d.dayofweek!=5 for l in("BID","ASK")]; t0=time.time()
    with ThreadPoolExecutor(8) as ex: r=[x for x in ex.map(uno,T) if x is not None]
    print("dukascopy",s,"respuestas",cod,"archivos",len(r),"de",len(T),f"{time.time()-t0:.0f}s")
    if r:
        q=pd.concat(r); q=q[q.v>0]; q.to_parquet(S/f"{s}.parquet",index=False,compression="zstd"); print(q.groupby("l").t.agg(["min","max","size"])); print(q.head(3).to_string()); print(q.tail(3).to_string())
def baja(s,**k):
    q="&".join(f"{a}={b}" for a,b in k.items())
    for e in range(3):
        try:
            x=http().request("GET",f"{Y}{s}?{q}",headers={"User-Agent":"Mozilla/5.0"}); j=json.loads(x.data)["chart"]["result"][0]; q_=j["indicators"]["quote"][0]; return pd.DataFrame(dict(s=s,t=j["timestamp"],o=q_["open"],h=q_["high"],l=q_["low"],c=q_["close"],v=q_["volume"])).dropna(subset=["c"])
        except Exception as e_: err=e_; time.sleep(2)
    print("sin datos",s,k,repr(err)[:80])
def otras():
    ah=int(time.time()); L=[]
    for s in "USO BNO COP EOG OXY DVN APA FANG XOP XOM CVX GLD NEM B AEM KGC GDX SLV PAAS AG HL CPER FCX SCCO SPY".split():
        x=baja(s,period1=0,period2=ah,interval="1d")
        if x is not None: L.append(x)
    x=pd.concat(L); x.to_csv(S/"otras_diario.csv.gz",index=False); print(x.groupby("s").t.agg(["min","max","size"])); M=[]
    for s in "BZ=F CL=F NG=F SHEL.L BP.L TTE.PA EQNR.OL REP.MC ENI.MI AKRBP.OL VAR.OL GALP.LS OMV.VI ENG.MC NTGY.MC ^STOXX50E".split():
        x=baja(s,range="730d",interval="1h")
        if x is not None: M.append(x)
    x=pd.concat(M).drop_duplicates(["s","t"]); x.to_csv(S/"europa_horas.csv.gz",index=False); print(x.groupby("s").t.agg(["min","max","size"]))
def sonda():
    H=urllib3.PoolManager(retries=False,timeout=urllib3.Timeout(10,30)); n=0
    for s in("GASCMDUSD","EQTUSUSD","ARUSUSD","RRCUSUSD"):
        for d,l in((datetime(2026,12,14),"BID"),(datetime(2026,12,14),"ASK"),(datetime(2025,1,15),"BID"),(datetime(2022,1,19),"BID")):
            t=time.time()
            try: x=H.request("GET",f"https://datafeed.dukascopy.com/datafeed/{s}/{d.year}/{d.month-1:02d}/{d.day:02d}/{l}_candles_min_1.bi5"); print(s,d.date(),l,x.status,len(x.data),f"{time.time()-t:.1f}s",dict(x.headers).get("Retry-After"),flush=True)
            except Exception as e: print(s,d.date(),l,"ERROR",repr(e)[:120],f"{time.time()-t:.1f}s",flush=True)
            time.sleep(1)
if __name__=="__main__": sonda()
