"""Deterministic regression cases for the selected PC damage paths, in 1/100 HP."""
from dataclasses import dataclass
from pathlib import Path
import csv,hashlib,sys
from analysis.decode import lines, named, records, Reader
B=10000
W,S,T=8388608,4194304,4096
FIRE,ACID,ELEC,NORMAL=1024,512,256,2048
CRIT,HARD=1,8
ELEMENTS={NORMAL:(10000,7500,10000),FIRE:(7500,7500,15000),
          ACID:(7500,15000,7500),ELEC:(15000,7500,7500)}
@dataclass(frozen=True)
class Effect:
    add:int=0
    mul:int=0
    mask:int=0

def group(d,flags,*maps):
    # Keys replace only within a single map. Preserve insertion order.
    a=m=B
    for table in maps:
        for e in table.values():
            if e.mask and not flags&e.mask:continue
            a+=e.add
            m=m*max(0,B+e.mul)//B
    return d*max(0,a)*m//B//B

def damage(d,flags,groups=(),res=0,lucky=1,crazy=None,hard=None,
           copies=0,flow=False,inherit=False,forbid=False):
    if flags&T:return d
    for tables in groups:d=group(d,flags,*tables)
    d=d*(B-res)//B
    if lucky>1 and (not flow or inherit):d*=lucky
    part=flags&15
    if part==CRIT and crazy is not None and not forbid:d=d*crazy//B
    elif part==HARD and hard is not None:d=d*hard//B
    return max(0,min(d,3000000000 if flags&S else 999999999))*(1+copies)

def layers(d,flags,hp):
    """Default layers only. hp is (shield, armor, life). No special overrides."""
    loss=[0]*3
    for i,h in enumerate(hp):
        if h<=0:continue
        k=max((v[i] for tag,v in ELEMENTS.items() if flags&tag),default=B)
        applied=d*k//B
        if applied>h:
            loss[i]=h
            d-=d*h//applied
        else:
            loss[i]=applied
            d=0
            break
    return loss,d

def display(d):return max(1,d//100) if d>0 else 0
def cases():
    # Historical inputs are held fixed, including a 1.5 favorable matchup.
    for name,base,add,mul,shock,crit,lucky,expected in [
        ('6 楼 · 基准',53,8500,(),0,1,1,147),
        ('6 楼 · 感电',53,8500,(),1000,1,1,161),
        ('7 楼 · 暴击',53,8500,(),1000,2.5,1,404),
        ('7 楼 · 暴击和幸运',53,8500,(),1000,2.5,2,808),
        ('8 楼 · 勃勃生机',53,8500,(7500,),1000,1,1,283),
        ('9 楼 · 再加烈焰强化',53,8500,(7500,5000),1000,1,1,424),
        ('10 楼 · 拾取前',71,11500,(),0,1,1,228),
        ('12 楼 · 野蛮拳套',71,15000,(),0,1,1,266),
        ('13 楼 · 贯日者',256,14500,(),0,1,1,470),
        ('13 楼 · 野蛮拳套',256,18000,(),0,1,1,537),
        ('13 楼 · 再加聚光神剑',256,48000,(),0,1,1,1113),
        ('19 楼 · 基准',41,2500,(),0,1,1,76),
        ('20 楼 · 元素之怒',41,5500,(),1000,1,1,104),
        ('21 楼 · 旧元素大师',41,15500,(),1000,1,1,172)]:
        fire=base==256
        flags=W|(FIRE if fire else ELEC)|(CRIT if crit>1 else 2)
        a={'sum':Effect(add)}
        for i,m in enumerate(mul):a[i]=Effect(mul=m)
        side={'shock':Effect(shock)}
        d=damage(base*100,flags,[(a,),(side,),({},)],lucky=lucky,crazy=int(B*crit))
        loss,_=layers(d,flags,(0,10**9,0) if fire else (10**9,0,0))
        raw=sum(loss)
        assert display(raw)==expected,(name,raw,expected)
        yield [name,base,f'{add/100:g}%', ' × '.join(f'{1+m/B:g}' for m in mul) or '1',
               1+shock/B,crit,lucky,0.75 if fire else 1.5,d,raw,display(raw),expected]

def regression():
    for mul,expected in [(0,104),(6000,167),(9000,199)]:
        d=damage(4100,W|ELEC,[({'a':Effect(5500,mul)},),({'b':Effect(1000)},)])
        assert display(sum(layers(d,ELEC,(50000,0,0))[0]))==expected
    a={'x':Effect(12000)}
    a['x']=Effect(24000)
    assert group(10000,W,a)==34000
    assert group(10000,W,a,{'x':Effect(1000)})==35000
    assert group(10000,W,{'1':Effect(5000,0,W|S)})==15000
    assert group(10000,S,{'1':Effect(5000,0,W)})==10000
    assert group(10000,W,{'1':Effect(-12500)})==0
    assert group(10000,W,{'1':Effect(mul=-15000)})==0
    assert group(10000,W,{'1':Effect(mul=3333),'2':Effect(mul=3333)})==17776
    assert damage(101,W,[({'x':Effect(5000)},),({'y':Effect(5000)},)])==226
    assert damage(101,W,[({'x':Effect(5000),'y':Effect(5000)},)])==202
    assert damage(10000,W,flow=True,lucky=3)==10000
    assert damage(10000,W,flow=True,inherit=True,lucky=3)==30000
    assert damage(10000,W|CRIT,crazy=23000,forbid=True)==10000
    assert damage(10000,W|HARD,hard=5000)==5000
    assert damage(10**10,W,copies=1)==1999999998
    assert damage(10**10,S)==3000000000
    assert damage(10**10,T|S,res=5000,lucky=3,copies=1)==10**10
    assert layers(10000,ELEC,(6000,0,20000))==([6000,0,4500],0)
    assert layers(10000,FIRE|ACID,(0,0,20000))==([0,0,15000],0)
    assert [display(v) for v in [0,1,99,100,199,200]]==[0,1,1,1,1,2]

def verify_build(folder):
    sha=hashlib.sha256((folder/'data1.fls').read_bytes()).hexdigest()
    if sha!='0fb63aaa8bd492a328b045845f6958ad9d7f56fb2e9c571a2a309dc6970a4e20':
        raise ValueError('Build changed, review script records before using stored IDs.')
    checks={
      25248:[('CalDamage',277,['iDam','iAdd','*','iMul','*',B,'//',B,'//','iDam']),
             ('CalDamage',274,['iMul',B,'_Mul','+','*',B,'//','iMul']),
             ('CalDamage',294,['iDam',1,'iCopyTimes','+','*','iDam'])],
      25276:[('CalLuckyHitEff',1955,['iLuckyHit',100,'//',1,'+','iBaseRatio']),
             ('ChangeDamageByPartType',1966,['iDam','dDamage','CrazyEff','[]','*',B,'//','iDam'])],
      16884:[('DoCallBackAction0',27,['cl_evact','EventChangeDamFactor','oWarrior','oEventCB','OBJ_ATTACK',3500,0,0])],
      19131:[('CallBack0',20,['cl_evact','EventChangeDamFactor','oTarget','oEventCB','OBJ_ATTACK',0,7500,'DAM_TYPE_WEAPON'])],
      13835:[('DoCallBackAction0',24,['cl_evact','EventChangeDamFactor','oWarrior','oEventCB','OBJ_ATTACK',0,5000,'DAM_TYPE_WEAPON'])],
      12364:[('DoCallBackAction0',24,['cl_evact','EventChangeDamFactor','oWarrior','oEventCB','OBJ_ATTACK',0,6000,0]),
             ('DoCallBackAction0',26,['cl_evact','EventChangeDamFactor','oWarrior','oEventCB','OBJ_ATTACK',0,9000,0])]}
    for j,d in records(folder):
        if j not in checks:continue
        m=Reader(d).module()
        for fun,line,prefix in checks.pop(j):
            assert lines(named(m,fun))[line][:len(prefix)]==prefix,(j,fun,line)
    assert not checks
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    if len(sys.argv)>1: verify_build(Path(sys.argv[1]))
    regression()
    rows=list(cases())
    with (Path(__file__).resolve().parents[1]/'docs/cases.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['旧帖假设场景','基础','攻击方合计加成','攻击方乘积','受击倍率','暴击','幸运','血条倍率','血条换算前内部值','换算后内部值','复算飘字','帖子读数'])
        w.writerows(rows)
    print(len(rows),'cases passed. Build verified:',len(sys.argv)>1)
