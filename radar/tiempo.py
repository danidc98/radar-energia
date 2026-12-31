"""Cuánto gas pedirá el tiempo en EE. UU. Lee la media del conjunto GEFS (superordenador de NOAA, público y gratuito), suma los grados-día
de 42 ciudades según el gas que gasta su zona y mide cuánto cambia la previsión de una corrida a otra. Corridas de las 00 y las 12 UTC."""
import json,time,urllib.request,urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import numpy as np
from .config import DATOS,BASE
F=DATOS/"tiempo.json"; NORMAL=BASE/"modelo/gas_normal.json"; TRAMOS=list(range(12,385,12)); H12=timedelta(hours=12)
# latitud, longitud, peso de calefacción (gas anual aproximado de hogares y comercios de su zona, en Bcf) y de refrigeración (gas para luz). Estimaciones redondeadas
CIUDADES={"Boston":(42.36,-71.06,290,2),"Hartford":(41.76,-72.67,110,1),"Nueva York":(40.71,-74.01,480,5),"Buffalo":(42.89,-78.88,330,1),"Newark":(40.74,-74.17,400,3),"Filadelfia":(39.95,-75.17,220,3),"Pittsburgh":(40.44,-79.99,235,2),
"Washington":(38.90,-77.04,290,4),"Richmond":(37.54,-77.44,60,3),"Charlotte":(35.23,-80.84,185,6),"Atlanta":(33.75,-84.39,190,6),"Cleveland":(41.50,-81.69,240,1),"Columbus":(39.96,-83.00,240,3),"Detroit":(42.33,-83.05,500,3),"Indianápolis":(39.77,-86.16,230,2),
"Chicago":(41.88,-87.63,660,3),"Milwaukee":(43.04,-87.91,240,1),"Mineápolis":(44.98,-93.27,310,1),"Des Moines":(41.59,-93.62,205,1),"San Luis":(38.63,-90.20,100,2),"Kansas City":(39.10,-94.58,180,2),"Louisville":(38.25,-85.76,95,2),"Nashville":(36.16,-86.78,135,3),
"Little Rock":(34.75,-92.29,75,2),"Oklahoma City":(35.47,-97.52,110,4),"Dallas":(32.78,-96.80,220,8),"Houston":(29.76,-95.37,170,8),"San Antonio":(29.42,-98.49,60,5),"Nueva Orleans":(29.95,-90.07,70,5),"Birmingham":(33.52,-86.80,110,6),"Denver":(39.74,-104.99,235,1),
"Salt Lake City":(40.76,-111.89,180,1),"Phoenix":(33.45,-112.07,75,6),"Albuquerque":(35.08,-106.65,60,1),"Las Vegas":(36.17,-115.14,85,3),"Los Ángeles":(34.05,-118.24,400,5),"Sacramento":(38.58,-121.49,280,3),"Portland":(45.52,-122.68,80,1),"Seattle":(47.61,-122.33,160,0),
"Billings":(45.78,-108.50,45,0),"Miami":(25.76,-80.19,30,8),"Tampa":(27.95,-82.46,50,9)}
P=np.array(list(CIUDADES.values()),float); WH,WC=P[:,2]/P[:,2].sum(),P[:,3]/P[:,3].sum()
KH,KC=1.7,1.2   # Bcf al día por grado Fahrenheit de calefacción y de refrigeración: aproximación
def grados(temp):
    """Temperaturas en °C por ciudad -> (grados-día de calefacción, de refrigeración), ponderados por gas. Base 65 °F."""
    f=np.asarray(temp)*1.8+32; return np.clip(65-f,0,None)@WH,np.clip(f-65,0,None)@WC
def interpola(v,ni,nj,lon0=0.):
    """Valor en cada ciudad a partir de la malla global (de norte a sur, de oeste a este desde lon0)."""
    p=360/ni; y=(90-P[:,0])/p; x=((P[:,1]-lon0)%360)/p; i,j=np.floor(y).astype(int),np.floor(x).astype(int); a,b=y-i,x-j; i1,j1=np.minimum(i+1,nj-1),(j+1)%ni; m=np.asarray(v).reshape(nj,ni)
    return m[i,j]*(1-a)*(1-b)+m[i,j1]*(1-a)*b+m[i1,j]*a*(1-b)+m[i1,j1]*a*b
def _pide(u,r=None):
    for i in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"radar-energia",**({"Range":r} if r else {})}),timeout=30).read()
        except urllib.error.HTTPError as e:
            if e.code in(403,404): return None
        except Exception: pass
        time.sleep(1+2*i)
def _tramo(a):
    r,h=a; u=f"https://noaa-gefs-pds.s3.amazonaws.com/gefs.{r:%Y%m%d}/{r:%H}/atmos/pgrb2ap5/geavg.t{r:%H}z.pgrb2a.0p50.f{h:03d}"; t=_pide(u+".idx")
    if not t: return None
    l=t.decode().split("\n"); k=next((i for i,x in enumerate(l) if ":TMP:2 m above ground:" in x),None)
    if k is None: return None
    b=_pide(u,f"bytes={l[k].split(':')[1]}-{int(l[k+1].split(':')[1])-1 if k+1<len(l) and l[k+1] else ''}")
    if not b: return None
    import eccodes as e
    m=e.codes_new_from_message(b)
    try: return grados(interpola(e.codes_get_values(m),e.codes_get(m,"Ni"),e.codes_get(m,"Nj"),e.codes_get(m,"longitudeOfFirstGridPointInDegrees"))-273.15)
    finally: e.codes_release(m)
def corrida(r):
    """{"h":[32],"c":[32]} de una corrida completa, o None si NOAA aún no la ha terminado."""
    if not _pide(f"https://noaa-gefs-pds.s3.amazonaws.com/gefs.{r:%Y%m%d}/{r:%H}/atmos/pgrb2ap5/geavg.t{r:%H}z.pgrb2a.0p50.f384.idx"): return None
    with ThreadPoolExecutor(16) as ex: v=list(ex.map(_tramo,[(r,h) for h in TRAMOS]))
    return None if any(x is None for x in v) else dict(h=[round(float(x[0]),2) for x in v],c=[round(float(x[1]),2) for x in v])
def lee(): return {datetime.fromisoformat(k):v for k,v in json.loads(F.read_text()).items()} if F.exists() else {}
def actualizar(ahora=None,dias=12):
    ahora=ahora or datetime.now(timezone.utc); R=lee(); r=ahora.replace(hour=ahora.hour//12*12,minute=0,second=0,microsecond=0); fin=r-timedelta(days=dias)
    while r>=fin:
        if r not in R and (ahora-r).total_seconds()>5*3600 and (x:=corrida(r)): R[r]=x
        r-=H12
    R={k:v for k,v in sorted(R.items()) if k>=fin}
    if R: F.write_text(json.dumps({k.isoformat():v for k,v in R.items()}))
    print("Tiempo:",len(R),"corridas, la última",max(R).isoformat(timespec="minutes") if R else "ninguna"); return R
def demanda(v): return KH*np.array(v["h"])+KC*np.array(v["c"])
def cambio(R,n,o):
    """Bcf que suma o resta la corrida n respecto a la o, en las horas que cubren las dos."""
    k=int((n-o)/H12)
    if n not in R or o not in R or not 0<k<32: return None
    return float((demanda(R[n])[:32-k]-demanda(R[o])[k:]).sum()/2)
def normal(t,q=None):
    q=q or json.loads(NORMAL.read_text()); d=t.timetuple().tm_yday-1; return q[f"h{t.hour}"][d],q[f"c{t.hour}"][d]
def resumen(R=None):
    R=R or lee()
    if not R: return None
    q=json.loads(NORMAL.read_text()); u=max(R); v=R[u]; dem=demanda(v); no=[normal(u+H12*(i+1),q) for i in range(32)]; nd=np.array([KH*a+KC*b for a,b in no]); ay=cambio(R,u,u-2*H12); sd=q["sd24"][u.month-1]
    dias=[dict(f=(u+H12*(i+1)).strftime("%Y-%m-%d"),d=round(float(dem[i:i+2].mean()),1),n=round(float(nd[i:i+2].mean()),1)) for i in range(0,28,2)]   # 14 días, dos muestras por día
    s14=lambda w: round(float(sum(w["h"][:28])/2)); hist=[dict(t=k.isoformat(timespec="minutes"),g=s14(w)) for k,w in sorted(R.items())]
    return dict(t=u.isoformat(timespec="minutes"),dias=dias,total=round(float(dem[:28].sum()/2)),normal=round(float(nd[:28].sum()/2)),frente=round(100*float(dem[:28].sum()/nd[:28].sum()-1),1),cambio=None if ay is None else round(ay,1),z=None if ay is None else round(ay/sd,2),grados=s14(v),grados_normal=round(sum(a for a,_ in no[:28])/2),historia=hist,efecto=q["efecto"])
