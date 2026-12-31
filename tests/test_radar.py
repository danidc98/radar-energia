"""Pruebas con datos SINTÉTICOS (no son resultados de mercado). python tests/test_radar.py"""
import sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import numpy as np,pandas as pd
from datetime import datetime,timezone
from radar import analisis as A,simulador as S,gdelt as G,modelo as M,config as C

def test_clasificar():
    for t,k in [("Drones hit Saudi pipeline, exports halted","ataque_infra"),("US and Iran agree ceasefire","desescalada"),("EU sanctions Russian oil shippers","sanciones"),
      ("OPEC+ announces production increase","oferta"),("Hurricane shuts Gulf of Mexico oil output","clima"),("Drones contra un petrolero en Basora","ataque_infra"),("Tanker struck by missile near Hormuz","ataque_infra")]:
        assert A.tipo_de(t)==k,(t,A.tipo_de(t))
    assert A.es_energia("Brent crude climbs") and not A.es_energia("Olive oil prices climb") and not A.es_energia("Boiler room soil test")
    assert A.direccion("oferta","OPEC production cut")==[1,0] and A.direccion("desescalada","Iran truce")==[-1,-1]
    assert A.gravedad("ataque_infra","SAU",100)==5 and A.gravedad("otros","CUB",1)==1
def test_jornada():
    u=timezone.utc
    assert G.jornada(datetime(2026,3,2,5,59,tzinfo=u))=="2026-03-02" and G.jornada(datetime(2026,3,2,6,0,tzinfo=u))=="2026-03-03"
def test_ficheros():
    c=[""]*61; c[26],c[28],c[30],c[31],c[34],c[53],c[60]="190","19","-10","20","-5","IR","https://x.com/news/tanker-struck-by-missile-near-hormuz"
    e=G.eventos("\t".join(c)); assert e[0]["pais"]=="IRN" and e[0]["tipo"]=="ataque_infra" and e[0]["energia"]
    g=[""]*27; g[1],g[3],g[4],g[7],g[9],g[26]="20261228101500","x.com","https://x.com/a","ENV_OIL;","1#Iraq#IZ#IZ#33#44#IZ;1#Iraq#IZ#IZ#33#44#IZ;1#Iran#IR#IR#1#2#IR","<PAGE_TITLE>Drones hit oil tankers off Basra &amp; Umm Qasr</PAGE_TITLE>"
    t=G.titulares("\t".join(g)); assert t[0]["pais"]=="IRQ" and "&" in t[0]["titulo"]
    assert len(G.agrupar([dict(pais="IRQ",titulo="Drones hit oil tankers off Basra"),dict(pais="IRQ",titulo="Oil tankers hit by drones off Basra")]))==1
def test_simulador():
    assert S.operar(100,103,99.9,102,1,2)[1]=="objetivo" and S.operar(100,103,98,102,1,2)[1]=="stop"   # ante la duda, stop
    assert abs(S.operar(100,100.5,97,98,-1,4)[0]-.02)<1e-9
    r=dict(C.RIESGO); assert S.tamano(100,.0001)<=r["apalancamiento_max"]/r["max_posiciones"]+1e-9
    op=dict(o=100,h=101,l=90,c=95,lado=1,rango=2,conf=.6); k,res=S.jornada([op]*5,10000)
    assert len(res)==3 and 10000-k<=10000*(r["perdida_diaria"]+3*r["coste"]*r["apalancamiento_max"])
    assert S.jornada([op],10000,{**r,"parada_total":True})==(10000,[])
def mundo(senal,n=520,seed=0):
    """Dos años ficticios. senal=0: las noticias no anticipan nada."""
    g=np.random.default_rng(seed); dias=pd.date_range("2024-10-01",periods=int(n*7/5)+60); T=C.DATOS/"agregados"
    M.AGR=Path(tempfile.mkdtemp()); pico={}
    for d in dias:
        p=g.random()<.18; pico[d]=p; fil=[]
        for pa in("IRN","SAU","RUS","USA","IRQ"):
            for t in C.TIPOS: fil.append([pa,t,3,float(g.gamma(8,1)*(4 if p and t in("guerra","ataque_infra") else 1)),0,0,1])
        (M.AGR/f"{d.date()}.json").write_text(json.dumps(fil))
    ses=pd.bdate_range("2024-10-01",periods=n); filas=[]
    for s in [*C.EMPRESAS,"BZ=F"]:
        c=100.; e=C.EMPRESAS.get(s,dict(petroleo=1))
        for d in ses:
            o=c*np.exp(g.normal(0,.004)); y=g.normal(0,.012)+senal*(1 if pico[d] else 0)*e["petroleo"]; c=o*np.exp(y)
            filas.append((str(d.date()),o,max(o,c)*(1+abs(g.normal(0,.003))),min(o,c)*(1-abs(g.normal(0,.003))),c,s))
    return pd.DataFrame(filas,columns=["fecha","o","h","l","c","s"])
def test_modelo():
    for senal in(0,.02):
        pr=mundo(senal); t=M.tabla(pr,M.panel_noticias()); v=M.avanza(t,M.PRECIO+M.NOTIC); r=M.resumen(v)
        print(f"  sintético señal={senal}: {r['operaciones']} operaciones, neto {r['rent']} %, intervalo {r.get('ic')}")
        if senal: assert r["ic"][0]>0
        else: assert not(r.get("ic") and r["ic"][0]>0)
    # cambiar el futuro no puede cambiar los factores del pasado
    h=t.d.quantile(.7); p2=pr.copy(); m=pd.to_datetime(p2.fecha)>=h; p2.loc[m,["o","h","l","c"]]*=3; t2=M.tabla(p2,M.panel_noticias())
    a=t[t.d<h][M.PRECIO+M.NOTIC].reset_index(drop=True); b=t2[t2.d<h][M.PRECIO+M.NOTIC].reset_index(drop=True); pd.testing.assert_frame_equal(a,b)
    hoy=t[t.d==t.d.max()].d.iloc[0]; p3=pr.copy(); m=pd.to_datetime(p3.fecha)==hoy; p3.loc[m,["h","l","c"]]*=2
    pd.testing.assert_frame_equal(M.tabla(p3,M.panel_noticias()).query("d==@hoy")[M.PRECIO].reset_index(drop=True),t[t.d==hoy][M.PRECIO].reset_index(drop=True))
def mundo_h(senal,dias=420,seed=1):
    """Bloques de 30 min y velas horarias ficticias (sesión 14-21 UTC)."""
    from radar import intradia as I
    g=np.random.default_rng(seed); ix=pd.date_range("2025-01-01",periods=dias*48,freq="30min",tz="UTC"); cols={"*":g.gamma(40,5,len(ix))}
    pico=g.random(len(ix))<.03
    for p in("IRN","SAU","RUS","USA"):
        for t in I.FUERTES: cols[p+"|"+t]=g.gamma(4,1,len(ix))*np.where(pico&(t in("guerra","ataque_infra")),8,1)
    x=pd.DataFrame(cols,index=ix); pk=pd.Series(pico,ix); fil=[]
    for s in [*C.EMPRESAS,"BZ=F"]:
        c=100.; e=C.EMPRESAS.get(s,dict(petroleo=1))
        for d in pd.bdate_range("2025-01-01",periods=int(dias*5/7)):
            c*=np.exp(g.normal(0,.006))
            for h in range(14,21):
                b=pd.Timestamp(d,tz="UTC")+pd.Timedelta(hours=h); o=c
                hit=any(pk.get(b-pd.Timedelta(minutes=30*k),False) for k in(2,3)); c=o*np.exp(g.normal(0,.004)+(senal*e["petroleo"] if hit else 0))
                fil.append((int(b.timestamp()),o,max(o,c),min(o,c),c,str(d.date()),s))
    return pd.DataFrame(fil,columns=["t","o","h","l","c","d","s"]),x
def test_intradia():
    from radar import intradia as I
    for senal in(0,.012):
        v,x=mundo_h(senal); dia=v.groupby(["s","d"]).agg(o=("o","first"),h=("h","max"),l=("l","min"),c=("c","last")).reset_index().rename(columns={"d":"fecha"}); t=I.tabla(v,x,diario=dia); r=I.resumen(I.avanza(t,I.PREC+I.NOT)); print(f"  sintético intradía señal={senal}: {r}")
        if senal: assert r["ic"][0]>0; R=I.reacciones(t); print("  reacción aprendida:",R[0]); assert R[0]["tipo"] in("guerra","ataque_infra") and R[0]["media"]>.3
        else: assert not(r["ic"] and r["ic"][0]>0)
    assert I.cobertura(v,x,dia)["empresas"][0]["completos"]==300
    # nada posterior a la entrada puede cambiar los factores (velas ni noticias)
    k=int(v.t.iloc[(v.t-v.t.quantile(.7)).abs().argmin()]); v2=v.copy(); v2.loc[v2.t>=k,["h","l","c"]]*=2; v2.loc[v2.t>k,"o"]*=2; x2=x.copy(); x2[x2.index>=pd.Timestamp(k,unit="s",tz="UTC")-pd.Timedelta(minutes=30)]*=9
    F=I.PREC+I.NOT; pd.testing.assert_frame_equal(I.tabla(v2,x2,diario=dia.assign(c=dia.c.where(dia.fecha<v[v.t==k].d.iloc[0],dia.c*3))).query("t<=@k")[F].reset_index(drop=True),t[t.t<=k][F].reset_index(drop=True))
    # la fila «en vivo» coincide con la que se usó para entrenar
    q=t[(t.t<=k)&(t.s=="XOM")].iloc[-1]; viv=I.tabla(v[v.t<q.t],x,{"XOM":(int(q.t),q.o)},dia).iloc[0]
    for c in F: assert abs(float(viv[c])-float(q[c]))<1e-9 or (pd.isna(viv[c]) and pd.isna(q[c])),(c,viv[c],q[c])
def test_actualizacion():
    from radar import intradia as I,motor as Q
    tmp=Path(tempfile.mkdtemp()); Q.WEB=tmp; Q.DATOS=tmp; Q.TIT=tmp/"t"; Q.ESTADO=tmp/"m.npz"; I.REG,I.WEB,I.BLO,I.VEL,I.DATOS=tmp/"r.json",tmp,tmp/"b",tmp/"v.csv",tmp
    ahora=int(datetime.now(timezone.utc).timestamp()); vel=lambda n:pd.DataFrame([dict(t=ahora-3600*(40-i),o=100+i,h=101+i,l=99+i,c=100.5+i,d="x",s=s) for s in("XOM","IBE.MC") for i in range(n)])
    I.actualiza_velas=lambda completo=False:vel(40)
    n=dict(id="a1",pais="IRN",titulo="Tankers hit mines",url="https://x.com",medio="x",tipo="ataque_infra",gravedad=5,dir=[1,1])
    p=I.actualizar([n]); xom=[q for q in p if q["s"]=="XOM"]; assert xom and xom[0]["lado"]==1 and xom[0]["por"]==["a1"]
    assert I.actualizar([n])==[]                                        # la misma noticia no predice dos veces
    truce=dict(n,id="a2",tipo="desescalada",dir=[-1,-1]); p=I.actualizar([truce]); assert [q for q in p if q["s"]=="XOM"][0]["lado"]==-1   # y otra opuesta le da la vuelta
    reg=json.loads(I.REG.read_text()); reg[0]["t"]=datetime.fromtimestamp(ahora-3600*20,timezone.utc).isoformat(); I.puntua(reg,vel(40),ahora); q=next(q for q in reg[0]["pred"] if q["s"]=="XOM")
    assert q["entrada"]==120 and q["salida"]==121.5 and abs(q["neto"]-(1.25-.12))<.01,q
def test_categorias():
    from radar import motor as Q
    ks,f=Q.clasificador(Q.carga()); n=lambda t:ks[f(t)] if f(t)>=0 else None
    for t,k in [("Iran closes Strait of Hormuz to tankers","ruta_cerrada"),("Tankers resume transit as Hormuz reopens","ruta_abierta"),("Drones strike oil tanker off Basra","ataque_buque"),("Ukraine drones hit Russian oil refinery","ataque_instalacion"),
      ("US eases sanctions on Venezuelan oil","sancion_alivio"),("EU agrees new sanctions on Russian oil","sancion_nueva"),("OPEC+ agrees to increase output in May","opep_sube"),("OPEC+ extends production cuts","opep_recorta"),("US and Iran agree ceasefire","alto_fuego"),
      ("Crude inventories fall more than expected","inventario_baja"),("Libya oilfield declares force majeure","parada"),("Hurricane nears Gulf of Mexico rigs","clima")]: assert n(t)==k,(t,n(t))
def mundo_t(efecto,dias=420,seed=2):
    """Titulares ficticios cada 30 min; «efecto» = % que añade cada titular de ataque a refinerías a las petroleras."""
    v,x=mundo_h(0,dias,seed); g=np.random.default_rng(seed+9); d={}; pk=set()
    fr=["Solar farm opens in Texas","Oil demand growth strong in Asia","Energy talks continue in Vienna","Gas company names new chief","Oil workers protest over pay","Coal plant expansion approved"]
    for t in x.index:
        l=[["USA",fr[g.integers(6)]+f" {i}",int(g.integers(3,30)),0.] for i in range(6)]
        if g.random()<.012: pk.add(t); l+=[["SAU",f"Drones hit Saudi oil refinery {i}",40,-10.] for i in range(8)]
        d[t.isoformat()]=l
    if efecto:
        so={s:e["petroleo"] for s,e in C.EMPRESAS.items()}; b=pd.to_datetime(v.t,unit="s",utc=True); hit=np.zeros(len(v),bool)
        for k in(2,3): hit|=(b-pd.Timedelta(minutes=30*k)).isin(pk).values
        h=pd.Series(hit,index=v.index); hit=(h|h.groupby([v.s,v.d]).shift(1,fill_value=False)).values      # el salto se conserva en la vela siguiente
        f=1+np.where(hit,efecto*v.s.map(so).fillna(1).values/100,0); v["c"]=v.o+(v.c-v.o)+v.o*(f-1)
    return v,x,d
def test_motor():
    from radar import motor as Q,intradia as I,precios as P
    tmp=Path(tempfile.mkdtemp()); web,dat=Q.WEB,Q.DATOS; Q.WEB=tmp; Q.DATOS=tmp; Q.ESTADO=tmp/"m.npz"; P.F=tmp/"nada"; c=Q.carga(); K=list(c["categorias"]); k=K.index("ataque_instalacion"); pes={}
    for ef in(0,1.2):
        v,x,d=mundo_t(ef); t,X,y,var,fx=Q.datos(v,d,c,None,x); r,z=Q.examina(t,X,y,var,c); r=Q.controles(r,z,t,X,y,var,c,fx,(2,3,4)); m,_=Q.ajusta(X,y,var,np.zeros(len(y)),c); pes[ef]=m[k]; print(f"  sintético motor efecto={ef}: {r['aprendido']} peso {c['categorias']['ataque_instalacion']['petroleo']} → {m[k]:.3f}")
        if ef: assert r["aprendido"]["ic"][0]>0 and r["aprendido"]["mejora"]>r["inicial"]["mejora"] and all(q[1] for q in Q.requisitos(r)),Q.requisitos(r)
        else: assert not all(q[1] for q in Q.requisitos(r))
    assert pes[1.2]>.12 and pes[0]<.035                                 # los datos corrigen a Claude en los dos sentidos
    # sin mirar al futuro
    g,W,D=Q.intensidades(d,c); cut=g[int(len(g)*.7)]; d2={h:(l if pd.Timestamp(h)<=cut else [["IRN","Iran closes Strait of Hormuz",500,-10.]]*9) for h,l in d.items()}; g2,W2,D2=Q.intensidades(d2,c); n=list(g).index(cut)+1
    assert np.allclose(W[:n],W2[:n]) and np.allclose(D[:n],D2[:n])
    # aprende, guarda y rechaza una candidata peor
    Q.lee=lambda dias=None:d; I.lee_bloques=lambda dias=None:x; q=json.loads(json.dumps(c)); q["version"]=c["version"]+1; q["categorias"]["ataque_instalacion"]["patron"]="zzzz"; q["categorias"]["ataque_buque"]["patron"]="zzzz"; (tmp/"candidata.json").write_text(json.dumps(q))
    o=Q.aprende(v); assert o["version"]==c["version"] and o["versiones"][0]["adoptada"] is False and o["fallos"] and o["sin_categoria"]
    # en vivo: el % esperado es la suma de sus partes
    Q.lee=lambda dias=None:{}; a=datetime.now(timezone.utc); L=Q.valida_lectura(dict(t=a.isoformat(),resumen="r",noticias=[dict(titular="x",pais="SAU",categoria="ataque_instalacion",gravedad=5,sorpresa=1),dict(titular="y",pais="SAU",categoria="inventada",gravedad=5,sorpresa=1),dict(titular="z",pais="SAU",categoria="guerra",gravedad=9,sorpresa=1)]),c,a)
    assert len(L["noticias"])==1; w=Q.vivo(L,None,a); e={x["s"]:x for x in w["empresas"]}; assert w["entrenado"] and e["OXY"]["esperado"]>e["IBE.MC"]["esperado"] and abs(e["OXY"]["esperado"]-sum(z["v"] for z in e["OXY"]["aporta"]))<.02 and e["OXY"]["bajo"]<e["OXY"]["esperado"]<e["OXY"]["alto"]
    assert any(p["s"]=="OXY" and p["lado"]==1 for p in Q.predicciones(w)) and Q.valida_lectura(dict(t="2020-01-01T00:00:00+00:00"),c,a) is None
    v0=max(abs(x["esperado"]) for x in Q.vivo(None,None,a)["empresas"]); assert v0==0      # sin noticias no inventa movimiento
def test_precios_falsos():
    from radar import intradia as I
    v=pd.DataFrame([dict(s=s,d="2026-07-08",t=1000+3600*i,o=o,h=o+1,l=o-1,c=o) for s,l in(("SHEL.L",[85,100,101]),("XOM",[100,101,102])) for i,o in enumerate(l)]); dia=pd.DataFrame([dict(s=s,fecha="2026-07-08",o=100.,h=104.,l=80.,c=101.) for s in("SHEL.L","XOM")])
    assert set(I.limpia(v,dia).s)=={"XOM"}
    reg=[dict(t="1970-01-01T00:00:10+00:00",pred=[dict(s=s,lado=1,neto=None) for s in("SHEL.L","XOM")])]; I.puntua(reg,v,1e5,dia); a,b=reg[0]["pred"]; assert a.get("nula") and a["neto"] is None and abs(b["neto"]-.88)<.01,reg
def test_recorrido():
    from radar import recorrido as Z
    g=np.random.default_rng(4); fil=[]
    for j,s in enumerate(["XOM","IBE.MC","BZ=F"]):
        c=100.; vv=.004
        for d in pd.bdate_range("2025-01-01",periods=260):
            vv=np.exp(.9*np.log(vv)+.1*np.log(.004)+g.normal(0,.25))
            for h in range(7):
                o=c; c=o*np.exp(g.normal(0,vv)); fil.append((int((d+pd.Timedelta(hours=14+h)).timestamp()),o,max(o,c)*(1+vv/3),min(o,c)*(1-vv/3),c,str(d.date()),s))
    v=pd.DataFrame(fil,columns=["t","o","h","l","c","d","s"]); v.index=np.arange(len(v))%7; Z.F=Path(tempfile.mkdtemp())/"r.json"; k=Z.aprende(v); assert k["valido"] and 72<=k["dentro80"]<=88 and k["ruido"][0][1]>k["ruido"][-1][1]
    a,_=Z.ahora(v); assert set(a)=={"XOM","IBE.MC"} and all(l<m<h for m,l,h in a.values())
    w=Z.base(v); v2=v.copy(); m=v2.t>=v2.t.quantile(.6); v2.loc[m,["h","l","c"]]*=[1.2,.8,1.1]; w2=Z.base(v2); q=w.t<=v.t.quantile(.6); assert np.allclose(w[q][Z.NOM[:4]],w2[w2.t<=v.t.quantile(.6)][Z.NOM[:4]],equal_nan=True)   # sin futuro
def test_minutos():
    from radar import minutos as U
    U.SIM=["XOM","USO"]; g=np.random.default_rng(8); dd=pd.bdate_range("2024-01-01","2026-06-30")
    def crea(der):
        vel=[]; no=[]
        for s in U.SIM:
            for d in dd:
                r=g.normal(0,.0004,390); q=g.integers(80,120,390).astype(float); m=int(g.integers(70,250)); z=g.choice([-1,1]); r[m]+=z*.006; q[m:m+3]*=9; r[m+2:m+32]+=z*der/30; c=100*np.exp(np.cumsum(r)); t0=pd.Timestamp(f"{d.date()} 09:30",tz="America/New_York").tz_convert("UTC")
                vel.append(pd.DataFrame(dict(s=s,t=t0+pd.to_timedelta(np.arange(390),unit="min"),o=np.r_[100,c[:-1]],c=c,v=q))); no.append((t0+pd.Timedelta(minutes=m,seconds=5),("Company wins contract" if z>0 else "Refinery fire reported")+f" {m}",[s])); no.append((t0+pd.Timedelta(minutes=m+3),"Why shares are trading higher",[s]))
        return pd.concat(vel),pd.DataFrame(no,columns=["t","titular","simbolos"])
    a=U.analiza(*crea(.006)); assert a["eventos"]==2*len(dd) and a["superado"] and a["metodos"]["texto"]["superado"] and a["metodos"]["ola"]["superado"],a["metodos"]
    b=U.analiza(*crea(0)); assert not b["superado"],b["metodos"]            # si el salto ya ocurrió entero, no hay ventaja
    json.dumps(a,default=float)
def mundo_gas(der,n=1100,seed=5):
    """Gas y productoras ficticios. der = parte del movimiento nocturno del gas que las productoras recogen DESPUÉS de abrir."""
    from radar import gas as Z
    g=np.random.default_rng(seed); dd=pd.bdate_range("2021-01-01",periods=n).strftime("%Y-%m-%d"); no=g.normal(0,.025,n); fil=[]; c=10.
    for d,x in zip(dd,no): o=c*np.exp(x); c=o*np.exp(g.normal(0,.02)); fil.append((d,o,c,Z.GAS))
    for s in Z.PROD:
        c=50.
        for d,x in zip(dd,no): o=c*np.exp(.3*x+g.normal(0,.01)); c=o*np.exp(der*x+g.normal(0,.018)); fil.append((d,o,c,s))
    return pd.DataFrame(fil,columns=["fecha","o","c","s"])
def test_gas():
    from radar import gas as Z,precios as P
    tmp=Path(tempfile.mkdtemp()); Z.EXAMEN,Z.REG,Z.WEB=tmp/"e.json",tmp/"v.json",tmp
    for der in(0,.15):
        d=mundo_gas(der); t=Z.tabla(d); r=Z.nota(t,"2021-01-01","2026-12-31"); print(f"  sintético gas retraso={der}: {r}"); assert r["aprueba"]==(der>0)
    # sin futuro: cambiar lo posterior no cambia la señal de ese día, y la señal no usa el cierre del propio día
    f=t.index[700]; d2=d.copy(); m=d2.fecha>f; d2.loc[m,["o","c"]]*=3; d2.loc[d2.fecha==f,"c"]*=2; assert np.allclose(Z.tabla(d2).z.loc[:f],t.z.loc[:f],equal_nan=True)
    # los límites publicados la víspera son los que aplica la regla al día siguiente
    n=Z.niveles(Z.tabla(d[d.fecha<=f])); sig=t.index[701]
    for k,señal in((n["sube"]*1.002,1),(n["sube"]*.998,0),(n["baja"]*1.002,0),(n["baja"]*.998,-1)):
        q=d[d.fecha<=sig].copy(); q.loc[(q.fecha==sig)&(q.s==Z.GAS),"o"]=k; op=Z.operaciones(Z.tabla(q)); assert (int(op.lado.get(sig,0)))==señal,(k,señal)
    # ventas: gana si la cesta baja, siempre después de costes
    x=Z.operaciones(t); y=x.iloc[5]; assert abs(y.neta-(y.lado*t.dia[x.index[5]]-Z.COSTE))<1e-9
    # el marcador anota una vez y no reescribe
    ini,Z.INICIO=Z.INICIO,t.index[1000]; a=Z.en_vivo(t); t2=t.copy(); t2["dia"]*=-1; b=Z.en_vivo(t2); assert a["n"]>5 and a["lista"]==b["lista"] and a["sesiones"]==100; Z.INICIO=ini
    # fases del mercado: preapertura provisional, apertura definitiva
    import time; ah=time.time(); gr,P.grafica=P.grafica,None
    def falsa(ini,velas): return lambda s,q,i=1: dict(timestamp=[v[0] for v in velas],indicators=dict(quote=[dict(open=[v[1]*(1 if s==Z.GAS else 5) for v in velas],close=[v[2]*(1 if s==Z.GAS else 5) for v in velas])]),meta=dict(currentTradingPeriod=dict(regular=dict(start=ini,end=ini+23400))))
    n=dict(cierre=10.,sd=2.); P.grafica=falsa(ah+600,[(ah-900,10.,10.1),(ah-300,10.2,10.5)]); q=Z.ahora(n); assert q["fase"]=="previa" and q["lado"]==1 and q["p"]==10.5 and q["dia"] is None
    P.grafica=falsa(ah-3600,[(ah-4000,10.5,10.6),(ah-3600,9.7,9.6),(ah-300,9.5,9.4)]); q=Z.ahora(n); assert q["fase"]=="abierta" and q["lado"]==-1 and q["p"]==9.7 and abs(q["dia"]-100*(1-9.4/9.7))<.01,q
    P.grafica=falsa(ah-90000,[(ah-90000,10.,10.)]); assert Z.ahora(n)["fase"]=="cerrada"; P.grafica=lambda *a,**k:None; assert Z.ahora(n)["fase"]=="cerrada"; P.grafica=gr
def test_tiempo():
    from radar import tiempo as W
    h,c=W.grados(np.full(len(W.P),0.)); assert abs(h-33)<1e-9 and c==0; h,c=W.grados(np.full(len(W.P),30.)); assert h==0 and abs(c-21)<1e-9
    # malla de medio grado con temperatura = latitud + longitud/10: la interpolación la devuelve exacta, empiece en 0 o en 180
    la=90-np.arange(361)*.5; lo=np.arange(720)*.5; m=la[:,None]+(lo[None]/10); e=W.P[:,0]+(W.P[:,1]%360)/10; assert np.allclose(W.interpola(m,720,361),e) and np.allclose(W.interpola(np.roll(m,360,axis=1),720,361,180),e)
    # el cambio compara las mismas horas de validez
    u=timezone.utc; r0=datetime(2026,12,28,0,tzinfo=u); dem=lambda t:20+10*np.sin(t.timestamp()/2e5); corr=lambda r,x:dict(h=[(dem(r+W.H12*(i+1))+x)/W.KH for i in range(32)],c=[0.]*32); R={r0+W.H12*k:corr(r0+W.H12*k,.5*k) for k in range(6)}
    assert abs(W.cambio(R,r0+W.H12*5,r0+W.H12*3)-1.*30/2)<1e-6 and W.cambio(R,r0,r0) is None and W.cambio(R,r0+W.H12*9,r0) is None
    q=W.resumen(R); assert len(q["dias"])==14 and q["t"].startswith("2026-12-30T12") and q["grados_normal"]>300 and abs(q["cambio"]-15)<.1 and len(q["historia"])==6
def test_calendario():
    import run; tmp=Path(tempfile.mkdtemp()); C.DATOS=tmp; u=timezone.utc; run.config.DATOS=tmp
    from radar import motor as Q; Q.ESTADO=tmp/"m.npz"
    assert not run.toca("aprender",datetime(2026,12,29,15,tzinfo=u)) and run.toca("aprender",datetime(2026,12,29,22,40,tzinfo=u)) and not run.toca("aprender",datetime(2026,12,29,23,tzinfo=u))
    assert run.toca("aprender",datetime(2026,12,31,1,tzinfo=u)) and run.toca("estudiar",datetime(2027,1,3,9,tzinfo=u)) and not run.toca("estudiar",datetime(2027,1,3,10,tzinfo=u))
if __name__=="__main__":
    for k,f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok",k)
