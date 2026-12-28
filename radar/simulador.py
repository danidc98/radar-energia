"""Reglas de operación. Entrada en la apertura; salida por stop, objetivo o cierre de la sesión."""
from .config import RIESGO
def operar(o,h,l,c,lado,rango,r=RIESGO):
    """Devuelve (rendimiento bruto, motivo). Si en el día se tocan stop y objetivo, se supone lo peor: stop."""
    s=o-lado*r["stop_atr"]*rango; t=o+lado*r["objetivo_atr"]*rango
    if (l<=s if lado>0 else h>=s): return lado*(s/o-1),"stop"
    if (h>=t if lado>0 else l<=t): return lado*(t/o-1),"objetivo"
    return lado*(c/o-1),"cierre"
def tamano(o,rango,r=RIESGO):
    """Exposición como múltiplo del capital: arriesga lo fijado, sin pasar del apalancamiento máximo por posición."""
    return min(r["apalancamiento_max"]/r["max_posiciones"],r["riesgo_operacion"]/max(1e-6,r["stop_atr"]*rango/o))
def jornada(ops,capital,r=RIESGO):
    """ops: dicts con o,h,l,c,lado,rango,conf. La pérdida diaria máxima limita cuántas se abren a la vez."""
    if r["parada_total"]: return capital,[]
    ops=sorted(ops,key=lambda x:-x["conf"])[:r["max_posiciones"]]
    n=max(1,int(r["perdida_diaria"]/r["riesgo_operacion"])); res=[]
    for x in ops[:n]:
        b,m=operar(x["o"],x["h"],x["l"],x["c"],x["lado"],x["rango"],r); e=tamano(x["o"],x["rango"],r)
        res.append({**x,"bruto":b,"neto":b-r["coste"],"exposicion":e,"motivo":m,"pnl":capital*e*(b-r["coste"])})
    return capital+sum(x["pnl"] for x in res),res
