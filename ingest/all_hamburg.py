"""Download only additional Hamburg measurements. All published checksums are from the inventory."""
import csv,os,hashlib,time,shutil,stat,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
P=Path(__file__).resolve().parents[1]
dst=Path(os.environ.get("HAMBURG_RAW","raw"))/'Hamburg_all'
tmp=P/'ingest/temp'
def get(row):
    path=dst/('busdata_'+row['bus']+'.csv')
    for i in range(5):
        try:
            if not path.exists():
                with tempfile.TemporaryFile(dir=tmp) as file:
                    with requests.get(row['url'],headers={'X-Requested-With':'XMLHttpRequest'},timeout=90,stream=True) as resp:
                        resp.raise_for_status()
                        for piece in resp.iter_content(2**19):
                            file.write(piece)
                    assert file.tell()==int(row['size']),file.tell()
                    file.seek(0)
                    assert hashlib.file_digest(file,"sha512").hexdigest()==row['source_sha512']
                    file.seek(0)
                    with path.open('xb') as out:shutil.copyfileobj(file,out,2**20)
                    path.chmod(stat.S_IREAD)
            with path.open('rb') as f:assert hashlib.file_digest(f,'sha512').hexdigest()==row['source_sha512']
            print("verified",path.name,flush=True)
            return True
        except Exception as e:
            print("retry",path.name,str(e)[:95],flush=True)
            if i<4:time.sleep(2**i)
    return False
if __name__=='__main__':
    dst.mkdir(parents=True,exist_ok=True)
    tmp.mkdir(parents=True,exist_ok=True)
    a=[t for t in csv.DictReader((P/'ingest/roster.csv').open(encoding='utf-8-sig')) if t['scope']=='0']
    assert len(a)==50 and shutil.disk_usage(dst).free>sum(int(t['size']) for t in a) and shutil.disk_usage(tmp).free>1e9
    with ThreadPoolExecutor(5) as pool:
        flags=list(pool.map(get,sorted(a,key=lambda x:int(x['size']))))
    print(sum(flags),"sources verified")
    assert all(flags)
