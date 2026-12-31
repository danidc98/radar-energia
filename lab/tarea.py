"""Sonda: ¿responden las fuentes y con qué formato?"""
import requests,json,re
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 radar-energia"
def p(n,u,r=None,k=300):
    try: x=S.get(u,headers={"Range":r} if r else {},timeout=40); t=x.content; print(f"\n## {n} {x.status_code} {len(t)} B {x.headers.get('content-type')}\n",(t[:k] if isinstance(t,bytes) else t)); return x
    except Exception as e: print("\n##",n,"ERROR",repr(e)[:200])
G="https://noaa-gefs-pds.s3.amazonaws.com/"
for d,h,f in(("20201001","00","024"),("20210115","12","240"),("20261230","00","384")):
    x=p(f"GEFS media {d} {h} f{f}",f"{G}gefs.{d}/{h}/atmos/pgrb2ap5/geavg.t{h}z.pgrb2a.0p50.f{f}.idx",k=120)
    if x is not None and x.ok: print([l for l in x.text.split("\n") if "TMP:2 m" in l])
F="https://noaa-gfs-bdp-pds.s3.amazonaws.com/"
for d,pa in(("20210115",""),("20210401","atmos/"),("20230110","atmos/"),("20261230","atmos/")):
    x=p(f"GFS {d}",f"{F}gfs.{d}/00/{pa}gfs.t00z.pgrb2.1p00.f240.idx",k=80)
    if x is not None and x.ok: print([l for l in x.text.split("\n") if "TMP:2 m" in l])
E_="https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/"
for u in("20230201/00z/0p4-beta/oper/20230201000000-24h-oper-fc.index","20240205/00z/0p25/oper/20240205000000-24h-oper-fc.index","20240401/00z/ifs/0p25/oper/20240401000000-240h-oper-fc.index","20261229/12z/ifs/0p25/oper/20261229120000-240h-oper-fc.index","20261229/00z/aifs-single/0p25/oper/20261229000000-240h-oper-fc.index","20240401/00z/aifs/0p25/oper/20240401000000-240h-oper-fc.index"):
    x=p("ECMWF "+u,E_+u,k=60)
    if x is not None and x.ok: print([l for l in x.text.split("\n") if '"2t"' in l][:1])
x=p("ECMWF ens",E_+"?list-type=2&prefix=20261229/00z/ifs/0p25/enfo/20261229000000-240h&max-keys=10",k=1200)
Y="https://query1.finance.yahoo.com/v8/finance/chart/"
for s,r,i in(("NG=F","10y","1d"),("NG=F","730d","1h"),("TTF=F","10y","1d"),("TTF=F","730d","1h"),("UNG","10y","1d"),("UNG","730d","1h"),("NGG27.NYM","2y","1d"),("EQT","730d","1h")):
    try:
        j=S.get(f"{Y}{s}?range={r}&interval={i}",timeout=40).json()["chart"]["result"][0]; q=j["indicators"]["quote"][0]; print(s,r,i,len(j["timestamp"]),j["timestamp"][0],j["timestamp"][-1],q["close"][-2:],j["meta"].get("exchangeTimezoneName"),j["meta"].get("currency"))
    except Exception as e: print(s,r,i,"ERROR",repr(e)[:150])
p("EIA historia xls","https://ir.eia.gov/ngs/ngshistory.xls",k=40); p("EIA json","https://ir.eia.gov/ngs/wngsr.json",k=400)
p("GIE IIP","https://iip.gie.eu",k=300); p("Gassco","https://umm.gassco.no/",k=300); p("ACER","https://remitportal.acer.europa.eu/portal/inside-information-access",k=300); p("Open-Meteo previa","https://previous-runs-api.open-meteo.com/v1/forecast?latitude=41.9&longitude=-87.6&hourly=temperature_2m,temperature_2m_previous_day1,temperature_2m_previous_day7&start_date=2024-03-01&end_date=2024-03-01&models=ecmwf_ifs025",k=400)
