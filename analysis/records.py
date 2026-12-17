"""Read local game formula records as data only. No game code is executed."""
from pathlib import Path
import struct, zlib, re
from types import SimpleNamespace

def records(folder, number=1):
    raw=(folder/f'data{number}.fls').read_bytes()
    for j,m in enumerate(re.finditer(b'7R\x97\xa0',raw)):
        p=m.start()
        c,n=struct.unpack_from('<II',raw,p+10)
        if n>64*1024*1024: continue
        try: d=zlib.decompress(raw[p+18:p+18+c],-15)
        except zlib.error: continue
        if len(d)==n: yield j,d

class Code(SimpleNamespace):
    def __repr__(self):return '<'+self.name+'>'
    def walk(self):
        yield self
        for c in self.const:
            if isinstance(c,Code): yield from c.walk()

class Reader:
    def __init__(self,raw):
        self.raw=raw
        self.i=12
        self.refs=[]
    def take(self,n):
        assert 0<=n<=len(self.raw)-self.i,(self.i,n)
        p=self.i
        self.i+=n
        return self.raw[p:self.i]
    def num(self):return int.from_bytes(self.take(4),'little',signed=True)
    def get(self):
        t=self.take(1)[0]
        slot=len(self.refs)
        if t&128:self.refs.append(None)
        k=chr(t&127)
        if k=='r':v=self.refs[self.num()]
        elif k=='c':
            v=Code()
            v.argc,v.kw,v.nvars,v.depth,v.flags,v.count=struct.unpack('<6i',self.take(24))
            v.raw,v.const,v.names,v.var,v.free,v.cell,v.path,v.name=[self.get() for _ in range(8)]
            v.line=self.num()
            v.lines=self.get()
        elif k=='s':v=self.take(self.num())
        elif k in 'uAtazZ':v=self.take(self.take(1)[0] if k in 'zZ' else self.num()).decode('utf8','replace')
        elif k=='i':v=self.num()
        elif k=='l':
            n=self.num()
            v=(-1 if n<0 else 1)*sum(int.from_bytes(self.take(2),'little')<<(15*j) for j in range(abs(n)))
        elif k=='g':v=struct.unpack('<d',self.take(8))[0]
        elif k in 'NTF.':v={'N':None,'T':True,'F':False,'.':Ellipsis}[k]
        elif k in '()>[':v=tuple(self.get() for _ in range(self.take(1)[0] if k==')' else self.num()))
        else:raise ValueError((k,self.i,self.raw[self.i-12:self.i+16]))
        if t&128:self.refs[slot]=v
        return v
    def module(self):
        v=self.get()
        assert self.i==len(self.raw)
        return v
