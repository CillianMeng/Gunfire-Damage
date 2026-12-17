"""Build a Chinese index of PC effects, preserving unresolved records."""
from analysis.decode import Reader,records,lines,Code
from pathlib import Path
import re,csv,hashlib,sys,collections
out=Path(__file__).resolve().parents[1]/'docs'
categories=dict(relic='秘卷',talent='觉醒',benediction='灵佑',inscription='铭刻',sublime='局外天赋',relictalent='秘卷相关天赋',state='状态',weapon='武器',attack='武器攻击',commonative='主动技能',throw='投掷技能',passive='被动',herogradepf='英雄等级',rewardpf='奖励效果',careerpf='角色技能',clientactive='触发技能')
masks=dict(DAM_TYPE_WEAPON='武器',DAM_TYPE_ELEMENT='元素',DAM_TYPE_PERFORM='技能',DAM_TYPE_PERSISTENCE='持续',DAM_TYPE_THUNDER='雷',DAM_TYPE_FIRE='火',DAM_TYPE_CORRISION='腐蚀',DAM_TYPE_NORMAL='普通',DAM_TYPE_WEAKNESS='弱点',DAM_TYPE_ENEMY='敌对',DAM_MASK_CLASS='伤害类别',DAM_MASK_ELEMENT='元素类别')
def clean(v):
    s=str(v).replace('#NT#','').strip()
    return "'"+s if s.startswith(('=','+','-','@')) else s
def pct(a):
    if isinstance(a,int):return f'{a/100:+g}%'
    if not isinstance(a,Code):return '动态'
    try: tokens=list(lines(a).values())[0]
    except (ValueError,IndexError):return '动态'
    symbols={'Func404':'状态层数','Func402':'状态记录等级','Func308':'效果等级'}
    if tokens[0] in symbols and tokens[1:3]==['a','ee:0']:
        if len(tokens) in (6,8) and tokens[4]=='*' and type(tokens[3]) is int and tokens[-1]=='ret':
            if len(tokens)==8 and (type(tokens[5]) is not int or tokens[6]!='+'):return '动态'
            base=pct(tokens[5]) if len(tokens)==8 and tokens[5] else ''
            return pct(tokens[3])+'×'+symbols[tokens[0]]+base
    return '动态'
def fields(c):
    d={}
    for xs in lines(c).values():
        if len(xs)>=2 and str(xs[-1]).startswith('m_'):
            d[xs[-1]]=xs[-2]
    return d
def shorten(xs):
    result=[]
    for x in xs:
        if isinstance(x,Code):result.append(x)
        elif '<locals>' in str(x) or str(x).startswith('b7:'):continue
        elif str(x).startswith('95:'):break
        else:result.append(x)
    return result
def one(xs):
    if 'EventCBChangeLuckyHit' in xs:
        args=shorten(xs[xs.index('EventCBChangeLuckyHit')+3:])
        if len(args)==1:
            v=f'{args[0]:+d} 个百分点' if type(args[0]) is int else '动态'
            return '幸运一击','概率'+v,'须有幸运字段','EventCBChangeLuckyHit'
    if 'EventChangeDamCrazyEff' in xs:
        args=shorten(xs[xs.index('EventChangeDamCrazyEff')+3:])
        if len(args)==2 and all(type(a) is int for a in args):
            return '暴击倍率',f'原倍率×{1+args[1]/10000:g}{args[0]/10000:+g}','须有暴击倍率字段','EventChangeDamCrazyEff'
    for k in ('EventChangeDamFactor','CommonChangeBaseDamRatio','CommonChangeBaseReceiveDamageRatio','EventSetSkillDamFactor','PassiveCBChangeSkillDamFactor','StateCBChangeSkillDamFactor'):
        if k not in xs:continue
        args=shorten(xs[xs.index(k)+3:])
        group='攻击方'
        if k=='EventChangeDamFactor':
            if len(args)!=5 or args[0] not in ('OBJ_ATTACK','OBJ_VICTIM'):return
            group='攻击方' if args[0]=='OBJ_ATTACK' else '受击方'
            add,mul,mask=args[1:4]
        elif k=='CommonChangeBaseReceiveDamageRatio':
            if len(args)!=2:return
            group='受击方'
            add,mul=args
            mask=0
        else:
            if len(args)!=(4 if k.startswith(('Common','Event')) else 5):return
            add,mul,mask=args[:3]
            if k=='CommonChangeBaseDamRatio':add,mul=mul,add
            if k.startswith(('Passive','State')):group='技能记录'
        if not all(isinstance(x,(int,Code)) for x in (add,mul)):return
        if mask!=0 and not str(mask).startswith('DAM_') and not isinstance(mask,int):return
        scope=masks.get(mask,str(mask)) if mask else '未限类型'
        vals=[]
        if add: vals.append('加算'+pct(add))
        if mul: vals.append('乘算'+pct(mul))
        if vals:return (group,'、'.join(vals),scope,k)
def analyze(m,c):
    entries=[];states=[];hints=[];bad=False;levels={};events={}
    for a in m.walk():
        if a in (m,c) or a.name.startswith('<'):continue
        try:ls=lines(a)
        except (ValueError,IndexError):bad=True;continue
        for l,xs in ls.items():
            if re.fullmatch(r'Action\d+',a.name) and ('CommonListenMsgCallBack' in xs or 'CommonListenSnapshotMsg' in xs):
                for p,z in enumerate(xs):
                    if str(z).startswith('MSG_') and p+2<len(xs) and isinstance(xs[p+2],int):
                        levels.setdefault('DoCallBackAction'+str(xs[p+2]),set()).add(int(a.name[6:]))
                        events.setdefault('DoCallBackAction'+str(xs[p+2]),set()).add(z)
            hit=one(xs)
            if hit:
                cond=[v for n,ys in ls.items() if n<l for v in ys if isinstance(v,str) and re.search(r'Check|GetTargetAbnormalStateNum|GetShieldRatio',v)]
                entries.append((a.name,l,*hit,'、'.join(dict.fromkeys(cond))[:180]))
            for z in xs:
                if re.fullmatch('(?:Passive(?:CB)?AddState|CommonAddState|CommonSetStateCount|PassiveSetStateCount|PassiveAddTargetState)',str(z)):
                    p=xs.index(z)+3
                    if p<len(xs) and isinstance(xs[p],int) and xs[p]>0:states.append(xs[p])
        for x in a.names:
            if re.search('DamFactor|DamRatio|DamageRatio|LuckyHit|CrazyEff|WeaponAtt|DamResistance|ElementFactor|TargetDamage|StateReceiveDam|AddFlowDam|HitWeakness|AbnormalFactor|AddExtraDam',x):hints.append(x)
    return entries,sorted(set(states)),list(dict.fromkeys(hints)),levels,bad,events
def write(file,header,rows):
    with (out/file).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(header);w.writerows(rows)
def build(game):
    index=[];details=[];stat=collections.Counter()
    for j,d in records(game):
        if b'cl_platformdata\\pc\\' not in d:continue
        m=Reader(d).module()
        t=m.path.split('\\')[-2]
        if t not in categories:continue
        c=next((a for a in m.walk() if a.name in ('CPerform','CItem','CState','CSublimation')),None)
        if not c or len(c.const)<3:continue
        props=fields(c)
        sid=props.get('m_SID',c.const[1])
        name=clean(props.get('m_Name',c.const[2]))
        lv=props.get('m_MaxLevel','')
        path='/'.join(m.path.split('\\')[-2:])
        entries,states,hints,levels,bad,events=analyze(m,c)
        links=[]
        if t=='sublime':
            for x in lines(c).values():
                if 'VIRTUAL_ITEM_PASSIVE' in x and len(x)>1 and x[0]=='VIRTUAL_ITEM_PASSIVE' and isinstance(x[1],int):
                    links.append(str(x[1]))
        labels=[]
        for fn,l,g,v,scope,k,cond in entries:
            tier='/'.join(map(str,sorted(levels.get(fn,[])))) or (fn[6:] if re.fullmatch(r'Action\d+',fn) else '')
            labels.append(g+v+'（'+scope+'）')
            details.append([categories[t],sid,name,('等级 '+tier) if tier else '',g,v,scope,fn,k,path+'#'+str(l),'参数可追溯，触发条件另核','、'.join(sorted(events.get(fn,()))),cond])
        refs='、'.join(map(str,states))
        status='有直接写入' if entries else '待证'
        if bad:status+='·部分未解析'
        index.append([categories[t],sid,name,lv,status,'／'.join(dict.fromkeys(labels)),refs,'、'.join(hints[:8]),path,j,'、'.join(dict.fromkeys(links))])
        stat[t]+=1
    order={n:i for i,n in enumerate(categories.values())}
    for rows in (index,details):rows.sort(key=lambda r:(order[r[0]],int(r[1])))
    linked={str(r[1]):r[5] for r in index if r[0]=='状态' and r[5]}
    reward={str(r[1]):r[5] for r in index if r[0]=='奖励效果' and r[5]}
    for r in index:
        refs=[s+' → '+linked[s] for s in r[6].split('、') if s in linked]
        if refs and r[4]=='待证':r[4]='关联状态待核'
        r.append('；'.join(refs))
        r.append('；'.join(s+' → '+reward[s] for s in r[10].split('、') if s in reward))
        if r[-1] and r[4]=='待证':r[4]='关联奖励待核'
    write('effects.csv',['类别','ID','代码名称','最高等级','证据','直接写入摘要（不同条件勿相加）','关联状态ID线索','其他核对入口','PC脚本','记录序号','奖励效果ID线索','关联状态效果（触发与归属待核）','关联奖励效果（触发与归属待核）'],index)
    write('factors.csv',['类别','ID','代码名称','关联动作等级线索','所属组','写入项','类型筛选','动作或回调','写入函数','PC脚本与行号','证据','监听事件线索','同函数前置检查线索（含其他分支）'],details)
    print(stat,len(index),len(details),sum(bool(r[5]) for r in index),sum('部分' in r[4] for r in index))
    print(hashlib.sha256((game/'data1.fls').read_bytes()).hexdigest())
if __name__=='__main__':build(Path(sys.argv[1]))
