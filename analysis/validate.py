"""Offline checks for contributors. Requires no game files or third-party packages."""
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from analysis.atlas import read_notes, out, ROOT, flag
from analysis.check import regression, cases

def read(name):
    with (out/name).open(encoding='utf-8-sig',newline='') as f:
        header,*rows=csv.reader(f)
    assert all(len(r)==len(header) for r in rows),name
    return rows

def main():
    regression()
    assert list(cases()) and [[str(x) for x in row] for row in cases()]==read('cases.csv')
    notes=read_notes()
    rows=read('atlas.csv')
    raw={int(r[1]):(r[0],r[2],r[8]) for r in read('effects.csv') if r[0] in ('觉醒','秘卷','灵佑')}
    assert len(rows)==len(notes)==len(raw)==843
    assert set(notes)==set(raw)=={int(r[2]) for r in rows}
    mainrows=[r for r in rows if r[8]=='主表']
    assert Counter(r[0] for r in mainrows)=={'觉醒':288,'灵佑':106,'秘卷':216}
    heroes=Counter(r[1] for r in mainrows if r[0]=='觉醒')
    assert len(heroes)==16 and set(heroes.values())=={18}
    assert all(sum(r[1]==h and r[0]=='灵佑' for r in mainrows)==4 for h in heroes)
    traces=defaultdict(list)
    for cat,h,key,name,*line in read('writes.csv'):
        assert raw[int(key)][:2]==(cat,name) and re.search(r'\.py#\d+$',line[-1])
        traces[key].append(line)
    for r in rows:
        k=int(r[2])
        assert raw[k]==(r[0],r[3],r[13]),k
        assert notes[k]==[r[4],r[5],r[7]] and r[6]==flag(r[4],r[5]),k
        assert r[14]=='、'.join(dict.fromkeys(e[1] for e in traces[r[2]])),k
    template=(ROOT/'atlas.html').read_text(encoding='utf-8')
    first,last=template.split('__DATA__')
    page=(out/'atlas.html').read_text(encoding='utf-8')
    assert page.startswith(first) and page.endswith(last)
    embedded=json.loads(page[len(first):-len(last)])
    assert len(embedded)==len(rows)
    for a,b in zip(rows,embedded):
        assert a==list(map(str,b[:-1])) and traces[a[2]]==b[-1],a[2]
    for p in [*out.glob('*.md'),*out.parent.glob('*.md')]:
        for link in re.findall(r'\]\(([^)# ]+)',p.read_text(encoding='utf-8')):
            if '://' not in link:assert (p.parent/link).is_file(),(p,link)
    print('Passed: 14 cases, 16 heroes, 843 entries, 610 main rows, notes, evidence, HTML and links.')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    main()
