"""Clasifica cada noticia: ¿es de energía?, tipo, gravedad (1-5) y dirección sobre petróleo y gas."""
import re,unicodedata
from math import log10
from .config import CRITICO,DIRECCION
def llano(s): return unicodedata.normalize("NFKD",s or "").encode("ascii","ignore").decode().lower()
R=lambda s:re.compile(r"\b(?:"+s+")",re.I)
ENERGIA=R(r"oil(?!y)|crude|brent|opec|petrol|gasoline|gasolina|diesel|gasoil|refiner|tanker|pipeline|oleoduct|gasoduct|oleodotto|gasdotto|lng\b|gnl\b|natural.gas|gas.(?:field|price|suppl|storage|export|plant)|hormuz|ormuz|barrel|barril|power.(?:grid|plant|outage)|blackout|apagon|electricity|nuclear.(?:plant|power)|energy|energia|energie|energetic|erdol|erdgas|raffinerie|neft|coal\b|carbon\b|solar|wind.(?:farm|power)|renewable|uranium|petroleo")
NOENER=R(r"essential.oil|olive.oil|cooking.oil|palm.oil|aceite|oil.painting|solar.eclipse|hair.oil|energy.drink|gas.station.(?:robb|shoot)|tear.gas|solar.system|cbd.oil")
PAT=[
("desescalada",R(r"cease.?fire|truce|peace.(?:deal|talk|plan)|alto.el.fuego|tregua|waffenruhe|cessez.le.feu|de.?escalat|memorandum|reopen|resume[sd]?.(?:export|flow|talk)|lift(?:s|ed|ing)?.(?:the.)?(?:sanction|blockade|ban)|ease[sd]?.(?:sanction|restriction)|negotiat|talks\b|agreement|acuerdo")),
("ataque_infra",R(r"(?:attack|strike|struck|drone|missile|hit|sabotag|explo|fire|mine|ataque|dron|incendi|explos)\w*\W(?:\w+\W+){0,7}?(?:refiner|pipeline|tanker|oil|gas|terminal|port\b|power|grid|petrol|oleoduct|gasoduct|refineria)|(?:refiner|pipeline|tanker|oil|gas|terminal|power|grid|petrolero|refineria|oleoducto|gasoducto)\w*\W(?:\w+\W+){0,7}?(?:attack|strike|struck|drone|missile|\bhit|sabotag|explo|fire\b|mines?\b|ataque|dron|incendi)")),
("guerra",R(r"war\b|airstrike|air.strike|missile|bomb|invasion|invade|troops|military|offensive|houthi|guerra|misil|bombarde|krieg|guerre|attack|ataca|ataque|strikes?\b")),
("sanciones",R(r"sanction|sancion|embargo|blockade|bloqueo|price.cap|tariff|arancel|export.ban|sanktion|\bban(?:s|ned)?\b")),
("oferta",R(r"opec|output.(?:hike|increase|cut)|production.(?:hike|increase|cut)|stock.release|reserve.release|inventor|record.(?:output|production)|glut|surplus|oversuppl|discover|new.field|excedente")),
("clima",R(r"hurricane|huracan|cyclone|typhoon|freeze|cold.snap|heatwave|heat.wave|winter.storm|flood|inundac|drought|sequia|ola.de.(?:frio|calor)")),
("protesta",R(r"protest|walkout|labou?r.strike|huelga|unrest|riot|coup\b|golpe.de.estado|disturbio")),
("economia",R(r"price|demand|inflation|interest.rate|recession|precio|demanda|inflacion|earnings|imports?\b|economy")),
]
CORTE=R(r"(?:output|production).cut|cuts?.(?:output|production)|recorte|outage|shut(?:s|down)?\b|halt|suspend|disrupt|shortage|force.majeure|escasez")
CAMEO={"18":"guerra","19":"guerra","20":"guerra","14":"protesta"}
BASEG=dict(guerra=3,ataque_infra=4,sanciones=3,oferta=3,desescalada=3,protesta=2,clima=2,economia=1,otros=1)

def es_energia(t): t=llano(t); return bool(ENERGIA.search(t)) and not NOENER.search(t)
def tipo_de(texto,raiz=None):
    t=llano(texto)
    for k,p in PAT:
        if p.search(t): return k
    return CAMEO.get(raiz or "","otros")
def direccion(tipo,texto=""):
    o,g=DIRECCION[tipo]; t=llano(texto)
    if tipo in("oferta","otros","economia") and CORTE.search(t): o,g=1,1
    solo_gas=re.search(r"\b(gas|lng|gnl)",t) and not re.search(r"\b(oil|opec|crude|petrol|brent|tanker|refiner)",t)
    solo_oil=re.search(r"\b(oil|opec|crude|petrol|brent|refiner)",t) and not re.search(r"\b(gas|lng|gnl)\b",t)
    return [0 if solo_gas else o,0 if solo_oil and tipo!="guerra" else g]
def gravedad(tipo,pais,menciones=1,goldstein=0):
    g=BASEG[tipo]+min(1.5,log10(max(1,menciones))*.8)+(CRITICO.get(pais,.1)-.5)*1.6
    if tipo in("guerra","ataque_infra") and goldstein<=-9: g+=.4
    return int(max(1,min(5,round(g))))
def titulo_url(u):
    """Titular aproximado a partir de la URL (el histórico de GDELT no guarda titulares)."""
    ps=[p for p in re.split(r"[/?#]",u.split("//")[-1])[1:] if p.count("-")+p.count("_")>=3]
    if not ps: return ""
    s=re.sub(r"\.(html?|php|aspx?|amp)$","",max(ps,key=len)); s=re.sub(r"[-_]+"," ",s)
    s=re.sub(r"\b(?:[a-z]?\d{5,}|[0-9a-f]{8,}|article\w*)\b","",s,flags=re.I).strip()
    return s[:1].upper()+s[1:] if len(s)>18 else ""
