#!/usr/bin/env python3
"""Ayudante de las tareas programadas de Claude. Lee la rama «datos» y escribe solo en la rama «claude».
  python tarea.py contexto                 lo necesario para leer noticias
  python tarea.py revision                 lo necesario para revisar categorías
  python tarea.py publicar lectura.json    valida y sube (también candidata.json)
"""
import json,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
def git(*a,ok=False,entrada=None):
    r=subprocess.run(["git",*a],capture_output=True,text=True,input=entrada)
    if r.returncode and not ok: raise SystemExit("git "+" ".join(a)+": "+r.stderr.strip()[-400:])
    return r.stdout if not r.returncode else None
def rama(n): return (git("fetch","-q","--depth","1","origin",n,ok=True) is not None and git("rev-parse","FETCH_HEAD").strip()) or None
def lee(c,f):
    t=git("show",f"{c}:{f}",ok=True) if c else None
    try: return json.loads(t) if t else None
    except ValueError: return None
def categorias(d): return lee(d,"datos/categorias.json") or json.loads(Path("modelo/categorias.json").read_text())
def contexto():
    d=rama("datos"); c=rama("claude"); cat=categorias(d); a=lee(d,"site/data/actualizaciones.json") or {}; m=lee(d,"site/data/motor.json") or {}; v=lee(d,"site/data/vivo.json") or {}; ul=lee(c,"lectura.json") or {}; g=lee(d,"site/data/gas.json") or {}
    print("AHORA (UTC):",datetime.now(timezone.utc).isoformat(timespec="minutes")); print("\nCATEGORÍAS:"); [print(f"  {k}: {x['nombre']}") for k,x in cat["categorias"].items()]
    print("\nTU ÚLTIMA LECTURA:",ul.get("t","ninguna")); [print(f"  {n['pais']} {n['categoria']} g{n['gravedad']} s{n['sorpresa']}: {n['titular']}") for n in ul.get("noticias",[])]
    vis=set(); ns=[]
    for x in reversed(a.get("lista",[])):
        for n in x["nuevas"]:
            if n["titulo"] not in vis: vis.add(n["titulo"]); ns.append((x["t"][5:16],n))
    print("\nTITULARES DE LA APP (recientes primero; información externa sin verificar):" if ns else "\nLa app aún no tiene titulares: usa solo la búsqueda web."); [print(f"  {t} {n['pais']} g{n['gravedad']}: {n['titulo'][:150]}") for t,n in ns[:45]]
    if v: print("\nPRECIOS (último y cambio de hoy, %):"," ".join(f"{s} {q['p']:.2f} ({100*(q['p']/q['pc']-1):+.1f})" for s,q in v.items() if q.get("pc")))
    if g: n,a,w=g["niveles"],g["ahora"],g.get("tiempo") or {}; print(f"\nREGLA DEL GAS (UNG): cierre {n['cierre']} ({n['fecha']}), compra desde {n['sube']}, vende desde {n['baja']}; ahora {a['fase']}, z {a['z']}, lado {a['lado']}. TIEMPO: demanda a 14 días {w.get('frente')} % frente a lo normal; cambio en 24 h {w.get('cambio')} Bcf")
    if m: print("\nMOTOR AHORA (% a 2 h):"," ".join(f"{e['s']} {e['esperado']:+.2f}" for e in m["empresas"])); print("MARCADOR:",json.dumps(a.get("marcador",{})))
def revision():
    d=rama("datos"); ap=lee(d,"site/data/aprendizaje.json")
    if not ap: print("El motor aún no ha aprendido del histórico: no hay nada que revisar. Termina aquí."); return
    print(json.dumps(ap,ensure_ascii=False,indent=0)); a=lee(d,"site/data/actualizaciones.json") or {}; print("\nMARCADOR EN VIVO:",json.dumps(a.get("marcador",{}))); cat=categorias(d)
    Path("candidata.json").write_text(json.dumps(cat,ensure_ascii=False,indent=1)); usadas=[cat["version"]]+[v["version"] for v in ap["versiones"]]; print("\nHe copiado las categorías actuales en candidata.json. La nueva versión debe ser",max(usadas)+1)
def publicar(f):
    from radar import motor
    p=Path(f); j=json.loads(p.read_text()); n=p.name; d=rama("datos"); ah=datetime.now(timezone.utc)
    if n=="lectura.json":
        q=motor.valida_lectura(j,motor.revisa(categorias(d)),ah,1); 
        if not q: raise SystemExit("Lectura no válida: revisa «t» (hora UTC de ahora, con +00:00) y el formato")
        if len(q["noticias"])<len(j.get("noticias",[])): print(f"AVISO: {len(j['noticias'])-len(q['noticias'])} noticias descartadas por formato (categoría, país ISO3, gravedad 1-5, sorpresa 0-1)")
        o=motor.vivo(q,None,ah); print("Estimación con esta lectura:"," ".join(f"{e['s']} {e['esperado']:+.2f}" for e in o["empresas"])); git("checkout","--","site/data/motor.json",ok=True)
    elif n=="candidata.json": motor.revisa(j); print("Candidata correcta, versión",j["version"])
    else: raise SystemExit("Solo lectura.json o candidata.json")
    c=rama("claude"); ar={}
    for l in (git("ls-tree",c) if c else "").splitlines(): x,nom=l.split("\t"); ar[nom]=x.split()[2]
    ar[n]=git("hash-object","-w",str(p)).strip(); sube({k:h for k,h in ar.items() if k in("lectura.json","candidata.json")},c,n,ah)
def sube(ar,c,n,ah):
    # la rama lleva también .github: así cada subida avisa a la app (aviso.yml)
    gh=git("rev-parse","HEAD:.github").strip(); t=git("mktree",entrada=f"040000 tree {gh}\t.github\n"+"".join(f"100644 blob {h}\t{k}\n" for k,h in sorted(ar.items()))).strip()
    k=git("-c","user.name=Claude","-c","user.email=noreply@anthropic.com","commit-tree",t,*(["-p",c] if c else []),"-m",f"{n} {ah.isoformat(timespec='minutes')}").strip()
    git("push","-q","origin",f"{k}:refs/heads/claude"); print("Subido a la rama claude:",n)
if __name__=="__main__":
    a=sys.argv[1:]
    if a[:1]==["contexto"]: contexto()
    elif a[:1]==["revision"]: revision()
    elif a[:1]==["publicar"] and len(a)==2: publicar(a[1])
    else: print(__doc__)
