"""Reproduce the selection from the public TUM repository.
Supply --raw with the parent directory for Hamburg and Hamburg_extended.
Never replace or delete an existing input. Main CSV files only.
"""
import argparse,requests,tempfile,hashlib,stat,shutil,re,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import csv
BASE='https://dataserv.ub.tum.de/public.php/dav/files/m1717359/'
DATA='0_Data/0_Raw_Data/'
HEAD={'X-Requested-With':'XMLHttpRequest'}
P=Path(__file__).resolve().parent
THERM={2111:"2022-01-01",2114:"2021-06-02",2123:"2021-12-16",2151:"2021-12-31"}
PILOT={2111,2114,2123,2151,2110,2113,2122,2124,2027,2028}
MATCH={('EVOBUS','LMP',397),('EVOBUS','NMC',309),('Solaris','NMC',316)}
def checksum(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha512').hexdigest()
def save(name,sha=None):
    f=ori/Path(name).name
    alternate=ext/f.name
    split=re.fullmatch(r'busdata_(\d+)\.csv',f.name)
    if not f.exists() and (alternate.exists() or (split and int(split[1]) not in PILOT)):
        f=alternate
    if not f.exists():
        with tempfile.TemporaryFile(dir=temp) as tmp:
            with requests.get(BASE+name,headers=HEAD,timeout=70,stream=True) as resp:
                resp.raise_for_status()
                for b in resp.iter_content(2**19):
                    tmp.write(b)
            tmp.seek(0)
            if sha is not None and hashlib.file_digest(tmp,'sha512').hexdigest()!=sha:
                raise RuntimeError('Unverified download '+name)
            tmp.seek(0)
            with f.open('xb') as out:shutil.copyfileobj(tmp,out,2**20)
            f.chmod(stat.S_IREAD)
    if sha is not None and checksum(f)!=sha:raise RuntimeError('Hash mismatch for '+f.name)
    return f
def header(name):
    f=ori/Path(name).name
    if not f.exists():f=ext/f.name
    if f.exists():
        with f.open('rb') as stream:txt=stream.read(1024)
        sz=f.stat().st_size
    else:
        with requests.get(BASE+name,headers={**HEAD,'Range':'bytes=0-1023'},stream=True,timeout=25) as resp:
            resp.raise_for_status()
            txt=next(resp.iter_content(1024))
            sz=int(resp.headers.get('Content-Range','/0').split('/')[-1]) if resp.status_code==206 else int(resp.headers['Content-Length'])
    header=txt.decode('utf-8-sig',errors='replace').split('"""')[1]
    d={k:v.strip() for k,v in re.findall(r'# ([^:\n]+):\s+([^\n]+)',header)}
    b=int(d['Busnumber'])
    assert name==f'{DATA}busdata_{b}.csv'
    k=(d['Bus manufacturer'],d['Battery type'],int(d['Battery usable capacity in kWh']))
    return dict(bus=b,manufacturer=k[0],chemistry=k[1],usable_kWh=k[2],articulated_by_code=int(b>=3000),scope=int(k in MATCH and b<3000),
        cutoff=THERM.get(b,''),pilot=int(b in PILOT),start=d['Start time'],end=d['End time'],size=sz,url=BASE+name,source_sha512=checks[name])
def fetch(d):
    f=save(d['url'][len(BASE):],d['source_sha512'])
    if f.stat().st_size!=d['size']:raise RuntimeError(f.name+' size')
    print('VERIFIED',d['bus'],d['size'],flush=True)
    return dict(**d,raw=f.relative_to(raw).as_posix(),verified_utc=datetime.now(timezone.utc).isoformat())
def retry(func,arg):
    for i in range(5):
        try:return func(arg)
        except Exception as e:
            print('retry',i,str(e)[:99],flush=True)
            if i>=4:raise
            time.sleep(2**i)
def write(path,rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--raw',type=Path,required=True)
    a.add_argument('--jobs',type=int,default=5)
    opts=a.parse_args()
    raw=opts.raw.resolve()
    ori=raw/'Hamburg';ext=raw/'Hamburg_extended';temp=P/'temp'
    for folder in (ori,ext,temp):folder.mkdir(parents=True,exist_ok=True)
    cfile=save('checksums.sha512')
    checks={}
    for line in cfile.read_text(encoding='utf-8-sig',errors='ignore').splitlines():
        m=re.match(r'([a-fA-F0-9]{128})\s+\*?(.+)',line)
        if m:checks[m[2].replace('\\','/').lstrip('./')]=m[1].lower()
    utility='1_Evaluation_and_Plotting/General_Utility.py'
    save(utility,checks[utility])
    files=[f for f in checks if re.fullmatch(DATA+r'busdata_\d+\.csv',f)]
    assert len(files)==101
    with ThreadPoolExecutor(max(8,opts.jobs)) as pool:
        roster=list(pool.map(lambda f:retry(header,f),files))
    write(P/'roster.csv',roster)
    matched=[r for r in roster if r['scope']]
    print('All matched',len(matched),[d['bus'] for d in matched],flush=True)
    budget=sum(d['size'] for d in matched if not (ori/Path(d['url']).name).exists())
    print('New byte upper limit',budget,flush=True)
    assert 0<budget<9e9 and budget<shutil.disk_usage(raw).free and shutil.disk_usage(temp).free>max(d['size'] for d in matched)*opts.jobs
    with ThreadPoolExecutor(opts.jobs) as pool:
        out=list(pool.map(lambda d:retry(fetch,d),sorted(matched,key=lambda x:(-x['pilot'],x['size']))))
    write(P/'verified.csv',sorted(out,key=lambda d:d['bus']))
