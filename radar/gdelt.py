"""Escucha continua y archivo histórico de GDELT 2.0 (gratis, un fichero cada 15 minutos).
La misma fuente sirve para pasado y presente, así que el modelo entrena con lo mismo que verá en vivo."""
import csv,gzip,html,io,json,re,time,zipfile,urllib.request,urllib.error,hashlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from math import log1p
from .config import DATOS,WEB,CRITICO,TIPOS
from . import analisis as A,intradia,motor
csv.field_size_limit(10**8)
RAIZ="http://data.gdeltproject.org/gdeltv2/"
FIPS=json.loads((DATOS/"fips.json").read_text())
CORTE_UTC=6    # la «jornada» D va de 06:00 UTC del día anterior a 06:00 UTC de D: siempre antes de abrir Europa
UTC=timezone.utc

def baja(nombre,intentos=3):
    for i in range(intentos):
        try:
            q=urllib.request.Request(RAIZ+nombre,headers={"User-Agent":"radar-energia/1.0"})
            z=zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(q,timeout=60).read()))
            return z.read(z.namelist()[0]).decode("utf-8","replace")
        except urllib.error.HTTPError as e:
            if e.code==404: return ""      # GDELT tiene huecos reales
        except Exception: pass
        time.sleep(1.5*(i+1))
    return None                            # fallo de red: se reintentará otro día

def marcas(desde,hasta):
    t=desde.replace(minute=desde.minute//15*15,second=0,microsecond=0)
    while t<hasta: yield t; t+=timedelta(minutes=15)
def jornada(t): return (t+timedelta(hours=24-CORTE_UTC)).date().isoformat()

def eventos(texto):
    """Filtra el fichero export (61 columnas) y deja un registro por artículo y país."""
    vistos={}
    for l in texto.split("\n"):
        c=l.split("\t")
        if len(c)<61: continue
        pais=FIPS.get(c[53]) ; url=c[60].strip()
        if not pais or not url.startswith("http"): continue
        raiz=c[28]; tit=A.titulo_url(url); en=A.es_energia(tit)
        if not en and not(raiz in("18","19","20") and CRITICO.get(pais,0)>=.5): continue
        try: gs,m=float(c[30] or 0),int(c[31] or 1); tono=float(c[34] or 0)
        except ValueError: continue
        k=(url,pais); v=vistos.get(k)
        if v: v["m"]=max(v["m"],m); continue
        tp=A.tipo_de(tit,raiz) if en else "guerra"
        if en and c[26].startswith("163"): tp="sanciones"
        vistos[k]=dict(pais=pais,url=url,titulo=tit,tipo=tp,energia=en,m=m,gs=gs,tono=tono)
    return list(vistos.values())

GKGT=re.compile(r"ENV_(?:OIL|NATURALGAS|COAL|NUCLEARPOWER|SOLAR|WINDPOWER)|ECON_(?:OILPRICE|GASOLINEPRICE)|FUELPRICES|OIL_AND_GAS|PIPELINE_INCIDENT|WB_507_|POWER_OUTAGE")
def titulares(texto,traducido=False):
    """Fichero GKG: titular real, país más citado, temas y tono."""
    out=[]
    for l in texto.split("\n"):
        c=l.split("\t")
        if len(c)<27 or not GKGT.search(c[7]): continue
        m=re.search(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>",c[26],re.S)
        if not m or not c[4].startswith("http"): continue
        tit=re.sub(r"\s+"," ",html.unescape(m[1])).strip(); n=defaultdict(int)
        for b in c[9].split(";"):
            p=b.split("#")
            if len(p)>2 and p[2] in FIPS: n[FIPS[p[2]]]+=1
        if not n or len(tit)<20: continue
        en=A.es_energia(tit)
        if not en and not(traducido and len(GKGT.findall(c[7]))>=2): continue
        pais=max(n,key=lambda k:(n[k],CRITICO.get(k,0))); tp=A.tipo_de(tit)
        if tp=="otros":
            for pat,k in(("CEASEFIRE","desescalada"),("SANCTIONS","sanciones"),("ARMEDCONFLICT","guerra"),("STRIKE","protesta")):
                if pat in c[7]: tp=k; break
        out.append(dict(pais=pais,url=c[4],titulo=tit[:220],medio=c[3],tipo=tp,hora=c[1]))
    return out

def huella(t): return " ".join(sorted(set(w for w in re.findall(r"\w{4,}",A.llano(t))))[:9])
def agrupar(ns):
    """Une la misma noticia repetida en varios medios; cuántos la publican cuenta para la gravedad."""
    g=[]
    for n in ns:
        w=set(re.findall(r"\w{4,}",A.llano(n["titulo"])))
        for x in g:
            if x["pais"]==n["pais"] and w and x["_w"] and len(w&x["_w"])/len(w|x["_w"])>.5:
                x["medios"]+=n.get("medios",1); break
        else: g.append({**n,"_w":w,"medios":n.get("medios",1)})
    for x in g: x.pop("_w")
    return g

def ficha(n,fecha):
    g=A.gravedad(n["tipo"],n["pais"],n["medios"]*4)
    return dict(id=hashlib.md5(n["url"].encode()).hexdigest()[:10],pais=n["pais"],titulo=n["titulo"],medio=n.get("medio") or n["url"].split("/")[2].removeprefix("www."),
      url=n["url"],fecha=fecha,tipo=n["tipo"],gravedad=g,dir=A.direccion(n["tipo"],n["titulo"]),medios=n["medios"])

# ---------- persistencia ----------
AGR=DATOS/"agregados"; ESTADO=DATOS/"estado.json"
def estado(): return json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
def acumula(ag,ev):
    for e in ev:
        a=ag[(e["pais"],e["tipo"])]; a[0]+=1; a[1]+=log1p(e["m"]); a[2]+=e["gs"]; a[3]+=e["tono"]; a[4]+=e["energia"]
def guarda_agr(dia,ag):
    AGR.mkdir(parents=True,exist_ok=True)
    (AGR/f"{dia}.json").write_text(json.dumps([[*k,*[round(x,2) for x in v]] for k,v in sorted(ag.items())]))
def guarda_dia(dia,noticias,origen):
    (WEB/"dias").mkdir(parents=True,exist_ok=True)
    noticias=sorted(noticias,key=lambda n:(-n["gravedad"],-n["medios"]))
    por=defaultdict(int); sel=[]
    for n in noticias:                      # máximo 12 por país para que uno solo no lo llene todo
        if por[n["pais"]]<12: por[n["pais"]]+=1; sel.append(n)
    (WEB/f"dias/{dia}.json").write_text(json.dumps(dict(dia=dia,origen=origen,noticias=sel[:300]),ensure_ascii=False))
    dias=sorted(p.stem for p in (WEB/"dias").glob("*.json"))
    (WEB/"indice.json").write_text(json.dumps(dict(dias=dias,actualizado=datetime.now(UTC).isoformat(timespec="minutes"))))

def historico(anios=2,minutos=300,hilos=24):
    """Descarga y resume dos años. Se puede interrumpir: retoma donde lo dejó."""
    fin=time.time()+minutos*60; hoy=datetime.now(UTC)
    d=datetime.fromisoformat(jornada(hoy)).date()-timedelta(days=1); primero=hoy.date()-timedelta(days=int(anios*365.25)); hechos=0
    with ThreadPoolExecutor(hilos) as ex:
        while d>=primero and time.time()<fin:
            dia=d.isoformat()
            if not (AGR/f"{dia}.json").exists() or not (DATOS/f"titulares/{dia}.json.gz").exists():
                fin_j=datetime(d.year,d.month,d.day,CORTE_UTC,tzinfo=UTC)
                tx=list(ex.map(lambda t:baja(t.strftime("%Y%m%d%H%M%S")+".export.CSV.zip"),ms:=list(marcas(fin_j-timedelta(days=1),fin_j))))
                if sum(x is None for x in tx)>10: print(dia,"incompleto, se reintentará"); d-=timedelta(days=1); continue
                ag=defaultdict(lambda:[0,0.,0.,0.,0]); todos={}; tro=[]
                for t,x in zip(ms,tx):
                    ev=eventos(x or ""); acumula(ag,ev)
                    if x: tro.append((t,ev))
                    for e in ev:
                        if e["energia"] and e["titulo"]: todos.setdefault(e["url"],e)
                top=sorted(todos.values(),key=lambda e:-e["m"])[:400]
                (DATOS/f"bloques/{dia}.json.gz").unlink(missing_ok=True); (DATOS/f"titulares/{dia}.json.gz").unlink(missing_ok=True); intradia.anota(dia,tro); motor.anota(dia,tro); guarda_agr(dia,ag)
                if not (WEB/f"dias/{dia}.json").exists():
                    guarda_dia(dia,[ficha(n,dia) for n in agrupar([{**e,"medios":max(1,e["m"]//4)} for e in top])],"historico")
                hechos+=1; print(dia,len(todos),"artículos",flush=True)
            d-=timedelta(days=1)
    print("Jornadas nuevas:",hechos,"| pendientes:",sum(not (AGR/f"{(primero+timedelta(days=i))}.json").exists() for i in range((hoy.date()-primero).days)))

def escuchar(max_gkg=4):
    """Una pasada: procesa lo publicado desde la última vez."""
    e=estado(); ahora=datetime.now(UTC)-timedelta(minutes=5)
    ini=datetime.fromisoformat(e["ultimo"])+timedelta(minutes=15) if e.get("ultimo") else datetime.fromisoformat(jornada(ahora)).replace(hour=CORTE_UTC,tzinfo=UTC)-timedelta(days=1)   # la primera vez, la jornada entera
    ini=max(ini,ahora-timedelta(days=3)); vivos=defaultdict(lambda:defaultdict(lambda:[0,0.,0.,0.,0]))
    for d,l in e.get("vivos",{}).items():
        for p,t,*v in l: vivos[d][(p,t)]=v
    ms=list(marcas(ini,ahora)); fallo=None; tro=defaultdict(list)
    for t in ms:
        x=baja(t.strftime("%Y%m%d%H%M%S")+".export.CSV.zip")
        if x is None: fallo=t; break
        ev=eventos(x); acumula(vivos[jornada(t)],ev); e["ultimo"]=t.isoformat()
        if x: tro[jornada(t)].append((t,ev))
    for d,l in tro.items(): intradia.anota(d,l); motor.anota(d,l)
    hechas=[t for t in ms if fallo is None or t<fallo]; nuevos=[]
    for t in hechas[-max_gkg:]:
        for suf in("",".translation"):
            for n in titulares(baja(t.strftime("%Y%m%d%H%M%S")+suf+".gkg.csv.zip") or "",bool(suf)): nuevos.append((t.date().isoformat(),n))
    for dia in sorted({d for d,_ in nuevos}):
        f=WEB/f"dias/{dia}.json"; prev=json.loads(f.read_text())["noticias"] if f.exists() else []
        guarda_dia(dia,[ficha(n,dia) for n in agrupar(prev+[n for d,n in nuevos if d==dia])],"escucha")
    act=jornada(datetime.now(UTC))
    for d in list(vivos):
        if d<act: guarda_agr(d,vivos.pop(d))
    e["vivos"]={d:[[*k,*v] for k,v in a.items()] for d,a in vivos.items()}
    ESTADO.write_text(json.dumps(e)); print(f"{len(hechas)} ficheros, {len(nuevos)} titulares, último {e.get('ultimo')}")
    recien=agrupar([n for _,n in nuevos]); return [ficha(n,datetime.now(UTC).date().isoformat()) for n in recien]
