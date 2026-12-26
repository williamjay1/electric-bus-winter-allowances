"""Retrieve CC BY 4.0 ETH files and verify published digests before persistence."""
from pathlib import Path
import time,os,json,shutil,hashlib,requests,stat
P=Path(__file__).resolve().parents[1]
stage=P/'temp'
RAW=Path(os.environ.get("CROSS_RAW","raw"))/'zurich'
URL='https://www.research-collection.ethz.ch/server/api/core/bitstreams/'
keys={'README.txt':'e6220b28-da03-4fb8-9c2a-aac22a41179f','metaData.csv':'f95b9568-647e-400d-8d57-0e737a9eca7c','ZTBus_compressed.zip':'e87328e5-6133-4f2f-9074-df8d4fa1de61'}
def fetch(n,key):
    r=requests.get(URL+key,timeout=60)
    r.raise_for_status()
    a=r.json()
    assert a['name']==n and a['checkSum']['checkSumAlgorithm']=='MD5'
    h=a['checkSum']['value']
    target=RAW/n
    tmp=stage/(n+'.part')
    if not target.exists():
        for i in range(5):
            nbytes=tmp.stat().st_size if tmp.exists() else 0
            if nbytes==a['sizeBytes']:break
            try:
                with requests.get(URL+key+'/content',headers={'Range':f'bytes={nbytes}-'} if nbytes else {},stream=True,timeout=100) as t:
                    print(n,i,nbytes,t.status_code,t.headers.get('Content-Range'),t.headers.get('Content-Length'),flush=True)
                    t.raise_for_status()
                    if t.status_code==206: assert t.headers['Content-Range'].startswith(f'bytes {nbytes}-')
                    with tmp.open('ab' if t.status_code==206 else 'wb') as f:
                        for b in t.iter_content(2**19):f.write(b)
            except Exception as e:print(e,flush=True);time.sleep(i+1)
        assert tmp.stat().st_size==a['sizeBytes']
        with tmp.open('rb') as f:assert hashlib.file_digest(f,'md5').hexdigest()==h
        with tmp.open('rb') as f,target.open('xb') as w:shutil.copyfileobj(f,w,2**20)
        target.chmod(stat.S_IREAD)
    with target.open('rb') as f:assert hashlib.file_digest(f,'md5').hexdigest()==h
    return dict(name=n,size=a['sizeBytes'],md5=h,url=URL+key+'/content')
if __name__=='__main__':
    RAW.mkdir(exist_ok=True,parents=True)
    stage.mkdir(exist_ok=True,parents=True)
    (P/'results').mkdir(exist_ok=True)
    info=[fetch(n,k) for n,k in keys.items()]
    (P/'results/eth_sources.json').write_text(json.dumps(info,indent=2))
