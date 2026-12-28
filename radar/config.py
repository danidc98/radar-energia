"""Parámetros. Las exposiciones y sensibilidades son estimaciones de partida: cámbialas aquí."""
from pathlib import Path
BASE=Path(__file__).resolve().parent.parent
DATOS=BASE/"datos"; WEB=BASE/"site/data"

# sens = (petróleo, gas): signo esperado de la acción si sube ese precio. pais = exposición a activos físicos (0-1).
E=lambda n,b,t,p,g,**x:dict(nombre=n,bolsa=b,clase=t,petroleo=p,gas=g,paises=x)
EMPRESAS={
"XOM":E("ExxonMobil","EE. UU.","Integrada",.7,.3,USA=.6,GUY=.6,QAT=.3,ARE=.2,KAZ=.2),
"CVX":E("Chevron","EE. UU.","Integrada",.7,.3,USA=.6,KAZ=.5,VEN=.4,ISR=.3,AUS=.3),
"COP":E("ConocoPhillips","EE. UU.","Productora",.9,.4,USA=.8,NOR=.2,QAT=.2,LBY=.2,CAN=.3),
"EOG":E("EOG Resources","EE. UU.","Productora",.9,.5,USA=1),
"OXY":E("Occidental","EE. UU.","Productora",1,.3,USA=.8,OMN=.3,ARE=.2,DZA=.2),
"SLB":E("SLB","EE. UU.","Servicios",.5,.3,SAU=.4,USA=.3,ARE=.2,IRQ=.2,MEX=.2),
"HAL":E("Halliburton","EE. UU.","Servicios",.5,.3,USA=.6,SAU=.3,IRQ=.2),
"VLO":E("Valero","EE. UU.","Refino",.1,-.3,USA=.8,GBR=.2,VEN=.2),
"LNG":E("Cheniere","EE. UU.","GNL",.1,.8,USA=1),
"FRO":E("Frontline","EE. UU.","Petroleros",.4,.1,IRN=.2,SAU=.2,ARE=.2),
"SHEL.L":E("Shell","Londres","Integrada",.6,.6,GBR=.3,QAT=.4,NGA=.3,OMN=.3,USA=.3,AUS=.3),
"BP.L":E("BP","Londres","Integrada",.7,.4,GBR=.3,USA=.4,AZE=.4,IRQ=.3,EGY=.2),
"TTE.PA":E("TotalEnergies","París","Integrada",.6,.5,FRA=.3,QAT=.3,NGA=.3,MOZ=.3,IRQ=.2,ARE=.3),
"REP.MC":E("Repsol","Madrid","Integrada",.6,.3,ESP=.6,VEN=.4,LBY=.4,USA=.3,PER=.2),
"ENI.MI":E("Eni","Milán","Integrada",.6,.4,ITA=.4,LBY=.5,EGY=.4,DZA=.4,NGA=.2,MOZ=.3),
"EQNR.OL":E("Equinor","Oslo","Productora",.7,.9,NOR=.9,USA=.2,BRA=.2),
"IBE.MC":E("Iberdrola","Madrid","Eléctrica",-.1,-.2,ESP=.5,GBR=.4,USA=.3,BRA=.3,MEX=.2),
"ENGI.PA":E("Engie","París","Eléctrica",0,.3,FRA=.6,BEL=.3,BRA=.3),
"RWE.DE":E("RWE","Fráncfort","Eléctrica",0,.3,DEU=.7,GBR=.4,NLD=.2,USA=.2),
"FSLR":E("First Solar","EE. UU.","Renovable",.1,.2,USA=.8,IND=.4,MYS=.2,VNM=.2),
}
# Peso de cada país en el suministro mundial (productores y pasos críticos)
CRITICO=dict(SAU=1,IRN=1,RUS=1,USA=.8,IRQ=.9,ARE=.8,KWT=.8,QAT=1,YEM=.8,OMN=.7,ISR=.6,LBY=.6,VEN=.6,NGA=.6,DZA=.6,
  NOR=.7,KAZ=.6,CAN=.6,BRA=.5,CHN=.6,EGY=.6,UKR=.7,AZE=.5,TUR=.5,SYR=.4,LBN=.4,GUY=.4,AGO=.4,MEX=.4,GBR=.4,AUS=.5,MOZ=.3,
  BHR=.5,DJI=.4,PAN=.4,IND=.4,DEU=.4,NLD=.4,ESP=.3,FRA=.3,ITA=.3,BEL=.3,POL=.3,CUB=.2,JPN=.3,KOR=.3,SDN=.3,SSD=.3)
TIPOS=["guerra","ataque_infra","sanciones","oferta","desescalada","protesta","clima","economia","otros"]
# Dirección habitual sobre (petróleo, gas) de cada tipo de noticia
DIRECCION=dict(guerra=(1,1),ataque_infra=(1,1),sanciones=(1,1),oferta=(-1,-1),desescalada=(-1,-1),protesta=(1,0),clima=(1,1),economia=(0,0),otros=(0,0))

RIESGO=dict(capital=10000,         # € ficticios
  riesgo_operacion=.005,           # 0,5 % del capital perdido si salta el stop
  apalancamiento_max=5,            # tope para minoristas en CFD de acciones
  max_posiciones=3, perdida_diaria=.015,
  stop_atr=.6, objetivo_atr=1.0,   # en múltiplos del rango medio diario
  coste=.0012,                     # ida y vuelta: horquilla, comisión y deslizamiento
  parada_total=False)              # True = no se abre nada
MODELO=dict(min_entreno=250,reentreno=21,embargo=1,prob_min=.45,ventaja_min=.12)
