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
def otros():
    for n,u in(("ngshistory.xls","https://ir.eia.gov/ngs/ngshistory.xls"),("wngsr.json","https://ir.eia.gov/ngs/wngsr.json"),("RNGC1d.xls","https://www.eia.gov/dnav/ng/hist_xls/RNGC1d.xls"),("RNGC2d.xls","https://www.eia.gov/dnav/ng/hist_xls/RNGC2d.xls"),("RNGWHHDd.xls","https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls"),("iip.html","https://iip.gie.eu"),("gassco.html","https://umm.gassco.no/"),
      ("ecmwf_gcs.index","https://storage.googleapis.com/ecmwf-open-data/20240401/00z/ifs/0p25/oper/20240401000000-24h-oper-fc.index"),("ecmwf_gcs2.index","https://storage.googleapis.com/ecmwf-open-data/20230201/00z/0p4-beta/oper/20230201000000-24h-oper-fc.index")):
        b=pide(u); print(n,len(b) if b else b)
        if b: (S/n).write_bytes(b)
if __name__=="__main__":
    otros(); precios(); fin=(datetime.now(timezone.utc)-timedelta(days=1)).strftime("%Y-%m-%d")
    modelo("gefs","2020-10-01",[0,6,12],fin); modelo("gfs","2021-01-15",[0,6,12],fin)
