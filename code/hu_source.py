"""Read a verified export of the public Hungarian bus tables."""
import argparse, csv, hashlib, html, json, re, statistics
from pathlib import Path
from collections import defaultdict
PDF="https://kimittud.hu/request/25660/response/36441/attach/9/Mercedes%20Benz%20eCitaro%20frsz%20fogy%20km.pdf?cookie_passthrough=1"
HTML="https://kimittud.hu/request/25660/response/36441/attach/html/9/Mercedes%20Benz%20eCitaro%20frsz%20fogy%20km.pdf.html"
LANDING="https://kimittud.hu/request/budapesten_kozlekedo_mercedes_e"
SEMANTIC_DIGEST='9c125bb6968ae682a8c06993fc0a20ede7cc39c8f97c44857c9c54b9f4544707'
MONTHS=list(range(202205,202213))+list(range(202301,202313))+list(range(202401,202409))
def decode(b):
    if b.startswith(b'%PDF'):
        import pymupdf
        with pymupdf.open(stream=b,filetype='pdf') as doc:
            assert len(doc)==11
            # PyMuPDF plain text follows the source order for individual text boxes.
            yield 'pymupdf', ' '.join(p.get_text('text') for p in doc)
            # Some PDF generators store each column in a separate text box.
            yield 'pymupdf_lines', ' '.join(join_words(p.get_text('words')) for p in doc)
    else:
        s=b.decode('utf-8-sig')
        if re.search(r'<(?:html|div|p)[ >]',s,re.I):
            s=html.unescape(re.sub('<[^>]+>',' ',s))
        yield 'utf8_text', s
def join_words(words):
    rows=[]
    for w in sorted(words,key=lambda v:v[1]):
        if not rows or w[1]-rows[-1][0]>2.0:
            rows.append((w[1],[]))
        rows[-1][1].append((w[0],w[4]))
    return ' '.join(t for _,items in rows for _,t in sorted(items))
def extract(b):
    p=re.compile(r'STZ\s*[-]?\s*(\d{3})\s*(20\d\d)\.(\d{2})\.\s*(\d+),(\d{2})\s*(\d{1,3}(?:\s?\d{3})*),(\d)')
    for method,s in decode(b):
        s=' '.join(s.split())
        data={}
        for plate,year,month,a,c,k,t in p.findall(s):
            key=(int(plate),int(year)*100+int(month))
            if key in data:break
            data[key]=(int(a+c),int(k.replace(' ','')+t)) # centi-kWh per km and deci-km as printed
        else:
            if set(data)=={(i,m) for i in range(835,875) for m in MONTHS}: break
    else:
        raise ValueError(f'Could parse {len(data)} of the required 1120 bus months. Try the linked HTML rendition saved as UTF-8 text.')
    digest=hashlib.sha256(''.join(f'{i},{m},{r},{k}\n' for (i,m),(r,k) in sorted(data.items())).encode()).hexdigest()
    if SEMANTIC_DIGEST is not None and digest!=SEMANTIC_DIGEST:
        raise ValueError('Numeric data differ from verified source. Check the publication version and parser.')
    return method,digest,data
