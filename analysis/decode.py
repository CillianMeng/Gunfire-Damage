"""Decode selected operands in the local build, never import its modules."""
from analysis.records import *
def ops(c):
    a=c.raw[c.count:]
    j=ext=off=0
    line=c.line
    changes={}
    for x,y in zip(c.lines[::2],c.lines[1::2]):
        off+=x
        line+=y if y<128 else y-256
        changes[off]=line
    line=c.line
    for i,op in enumerate(c.raw[:c.count-1]):
        line=changes.get(i,line)
        n=ext*256+a[j]
        j+=1
        if op in {0xc5,0xc3,0xd0,0xb9,0x97,0xf0,0x76,0x8c,0xd9}:
            j+=1
        ext=n if op==0x76 else 0
        if op==0x76:continue
        yield line,op,n
    if j!=len(a):raise ValueError((c.name,len(a)-j))
def lines(c):
    out={}
    for line,op,n in ops(c):
        tab={0x7f:c.var,0xfa:c.var,0x6f:c.names,0xaa:c.names,0xc7:c.names,0xef:c.names,0xc4:c.names,0x7c:c.const}.get(op)
        v=tab[n] if tab is not None else {0x59:'//',0x2b:'*',0x56:'/',0x5e:'-',0x20:'+',0x55:'|',0x33:'[]',0x17:'+=',0x13:'ret',0x54:'pop'}.get(op,f'{op:02x}:{n}')
        out.setdefault(line,[]).append(v)
    return out

def named(module, name):
    return next(c for c in module.walk() if c.name==name)
