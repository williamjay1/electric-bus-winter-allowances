"""Rebuild additional Hamburg prefixes with the same rules as the original 51 files."""
import os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace
import pandas as pd
from cohort import one,P,OUT,DATA
def main():
    roster=pd.read_csv(P/'ingest/roster.csv')
    jobs=[SimpleNamespace(**u) for u in roster.query("scope==0").to_dict("records")]
    with ProcessPoolExecutor(4) as pool:
        result=list(pool.map(one,jobs))
    d=pd.concat([x[0] for x in result],ignore_index=True)
    pd.DataFrame([x[1] for x in result]).to_csv(OUT/'additional_flow.csv',index=False)
    assert not d.duplicated(['h','bus']).any()
    assert d.t15.max()<900 and d.dur.dropna().between(2660,2740).all()
    cols='bus cap group h air km early q15 y wide t15 end dur jump rise later_km after_n'.split()
    d[cols].to_parquet(DATA/'additional.parquet',index=False)
    print('Additional observations', len(d),d.y.count())
if __name__=='__main__':main()
