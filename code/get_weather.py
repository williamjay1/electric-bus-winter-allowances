from pathlib import Path
import requests,hashlib,stat,zipfile,io,os,json
BASE=Path(__file__).resolve().parents[1]
P=Path(os.environ.get("HAMBURG_RAW",'raw'))/'DWD'
P.mkdir(exist_ok=True,parents=True)
url='https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/air_temperature/historical/stundenwerte_TU_01975_19490101_20251231_hist.zip'
f=P/url.split('/')[-1]
if not f.exists():
    r=requests.get(url,timeout=60)
    r.raise_for_status()
    assert zipfile.ZipFile(io.BytesIO(r.content)).testzip() is None
    with f.open('xb') as o:o.write(r.content)
    f.chmod(stat.S_IREAD)
meta={'url':url,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()}
print(meta)
(BASE/'results/weather_source.json').write_text(json.dumps(meta,indent=2))
with zipfile.ZipFile(f) as z:
    print(z.namelist()[-4:])
    print(z.open(next(i for i in z.namelist() if i.startswith("produkt_"))).readline())
