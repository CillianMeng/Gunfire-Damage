"""Static PC build index. No game code or original scripts are run or exported."""
import csv, hashlib, json, re, sys
from pathlib import Path
from collections import defaultdict, Counter
from analysis.catalog import Reader, records, lines, Code, masks, pct, categories, out, write
from analysis.decode import named

ROOT = Path(__file__).resolve().parent
HASH = '0fb63aaa8bd492a328b045845f6958ad9d7f56fb2e9c571a2a309dc6970a4e20'
KINDS = ('talent','benediction','relic')
def data(game):
    if hashlib.sha256((game/'data1.fls').read_bytes()).hexdigest()!=HASH:
        raise ValueError('安装包变化。先复核配置行、回调、人工注释及测试，再更新版本。')
    mods = {}
    for _,d in records(game):
        if not any(s in d for s in (b'cl_platformdata\\pc\\',b'cl_hero\\pc\\',b'cl_wardata\\w3001\\minigame.py')):continue
        m=Reader(d).module()
        p=m.path.split('clientlogic\\')[-1].replace('\\','/').replace('cl_platformdata/pc/','')
        if p.split('/')[0] in KINDS+('state',) or p=='__init__.py' or p.startswith(('cl_hero/pc/','cl_wardata/w3001/')):
            mods[p]=m
    return mods

def field(c,s):
    return next((x[i-1] for x in lines(c).values() for i,v in enumerate(x) if v==s and i),None)

def lookup(pc,end):
    ids=pc[end][1]
    assert isinstance(ids,tuple)
    return dict(zip(ids,[pc[i][0] for i in range(end-len(ids)+1,end+1)]))

def roster(mods):
    pc=lines(mods['__init__.py'])
    assert pc[541][-1]=='g_RelicPut' and pc[11098][-1]=='g_BenedictionLibrary' and pc[11416][-1]=='g_BenedictionCareer'
    relic,bless,bc=[lookup(pc,n) for n in (541,11098,11416)]
    seasons=dict(zip(pc[11318][2],[pc[n][0] for n in range(11234,11319,3)]))
    gates=lookup(pc,11348)
    formal=lines(mods['cl_hero/pc/__init__.py'])[7]
    assert formal[-1]=='g_FormalPutHero'
    heroes={}
    for hid,on in zip(formal[-3],formal):
        h=named(mods[f'cl_hero/pc/h{hid}.py'],'CHeroData')
        if on:heroes[field(h,'m_Career')]=field(h,'m_HeroName')
    lib={}
    for n in range(10206,10567,20): lib.update(lookup(pc,n))
    reward=lines(named(mods['cl_wardata/w3001/minigame.py'],'CMiniGameData4001'))
    groups=[(n,x) for n,x in reward.items() if len(x)>=8 and isinstance(x[6],tuple)]
    careers=groups[-1][1][-5]
    assert len(careers)==19 and len(groups)==57
    pool={}
    for i,(n,x) in enumerate(groups):
        for k,w in zip(x[6],x[:6]):pool[k]=(careers[i//3],w,n)
    assert set(pool)==set(lib) and len(heroes)==16
    entries={}
    for path,m in mods.items():
        kind=path.split('/')[0]
        if kind not in KINDS or not re.search(r'/p\d+\.py$',path):continue
        c=named(m,'CPerform')
        k=field(c,'m_SID')
        name=field(c,'m_Name').replace('#NT#','').strip()
        career=field(c,'m_Career')
        hero=heroes.get(career,'')
        info=[]
        if kind=='talent':
            if k in pool:
                car,w,n=pool[k]
                assert career==car
                info.append(f'冒险4001 行{n} 权重{w}，PC库权重{lib[k]}')
                active=bool(w and hero)
                group='常规觉醒' if active else '未开放英雄'
            else:
                active=False
                group='稀有觉醒' if field(c,'m_IsRareTalent') else '其他觉醒'
                info.append('未列入冒险4001常规奖励')
            if not hero:hero={105:'狂狼',106:'卫士（旧）',108:'妖星',115:'千岁（另版）'}.get(career,'未指定')
        elif kind=='benediction':
            active=bool(bless.get(k)) and (k not in bc or bc[k] in heroes)
            if k in bc:assert bc[k]==career
            group='专属灵佑' if k in bc else '非专属灵佑' if active else '其他灵佑'
            if active and k not in bc:hero='未限职业'
            if not hero:hero={115:'千岁（另版）'}.get(career,'未指定')
            info.append('PC灵佑库权重'+str(bless[k]) if k in bless else 'PC灵佑库未列')
            if k in seasons:info.append(f'赛季限制 S{seasons[k]}')
            if k in gates:info.append(f'赛季天赋 {gates[k]}')
            if k==pc[11221][0] or k in (pc[11224][0],pc[11225][0]):info.append('单人排除')
        else:
            hero='通用'
            active=bool(relic.get(k)) and k not in pc[551]
            group='诅咒秘卷' if k in pc[548] else '秘卷'
            info.append('PC投放标志'+str(relic[k]) if k in relic else 'PC投放表未列')
            if k in pc[550]:info.append('单人排除')
            if k in pc[551]:info.append('普通投放排除')
            if k in pc[549]:info.append('首领标记')
        entries[k]=[categories[kind],hero,group,k,name,field(c,'m_MaxLevel'),int(active),'，'.join(info),career or '',path]
    assert len(entries)==843
    assert all(sum(r[1]==h and r[6] and r[0]==cat for r in entries.values())==total for h in heroes.values() for cat,total in [('觉醒',18),('灵佑',4)])
    return entries

STATE_ADD=set('PassiveAddState PassiveCBAddState PassiveAddTargetState CommonAddState StateAddState PassiveAddFollowState PassiveAddTargetStateWithCache NewCommonAddState'.split())
STATE_COUNT=set('CommonSetStateCount PassiveSetStateCount CommonAddStateCount PassiveCBAddTargetStateCount EventCBAddTargetStateCount EventCBAddTargetStateCountAndEffectiveTime EventCBSetTargetStateCount'.split())
def calls(m):
    for c in m.walk():
        if c.name.startswith('<') or c.name in ('CPerform','CState'):continue
        for n,xs in lines(c).items():
            if len(xs)<5 or xs[0] not in ('cl_evact','cl_action'):continue
            args=xs[6:] if xs[4:6]==['GetCBLifeCycle','95:0'] else xs[4:]
            yield n,c.name,xs[1],args

def state_links(m):
    result={}
    for n,f,k,args in calls(m):
        if k not in STATE_ADD|STATE_COUNT or f.startswith('Disable'):continue
        if k=='NewCommonAddState':args=args[3:] if args[1]=='dEventInfo' else args[6:]
        sid=args[0]
        if type(sid)!=int or not sid:continue
        if k in STATE_COUNT and type(args[1])==int and args[1]<=0:continue
        if sid not in result or k in STATE_ADD: result[sid]=(k,n)
    return result

def unpack(xs):
    # Collapse a code constant and its MAKE_FUNCTION operands. Reject unknown stacks.
    a=[]
    for x in xs:
        if isinstance(x,str):
            if x.startswith('95:'):
                count=int(x[3:])
                if count==len(a)+2:return a
                if len(a)<count+1:return []
                call=a[-count-1]
                start=len(a)-count-1
                if start and str(a[start-1]).startswith('cl_'):start-=1
                del a[start:]
                a.append(str(call)+'(…)')
                continue
            if '<locals>' in x or re.match('(?:b7|77|dd):',x):continue
            if x=='2c:1' and a:a[-1]='负值('+str(a[-1])+')';continue
            if x in ('+','-','*','//','/','|') and len(a)>=2:
                a[-2:]=['('+str(a[-2])+x+str(a[-1])+')'];continue
        a.append(x)
    return []

def value(x,unit=True):
    if type(x)==int:return pct(x) if unit else str(x)
    if isinstance(x,Code):
        if unit and pct(x)!='动态':return pct(x)
        try:tokens=sum(lines(x).values(),[])
        except (ValueError,IndexError):return '动态'
        parts=list(dict.fromkeys(z for z in tokens if re.fullmatch(r'Func\d+',str(z))))
        return '动态'+('（'+'、'.join(parts)+'）' if parts else '')
    return str(x)
def factors(k,a):
    if not a:return
    if k=='EventChangeDamFactor' and len(a)==5:
        obj,add,mul,mask,suffix=a
        if obj not in ('OBJ_ATTACK','OBJ_VICTIM'):return
        who='攻击方' if obj=='OBJ_ATTACK' else '受击方'
    elif k in ('CommonChangeBaseDamRatio','CommonChangeOwnerBaseDamRatio') and len(a)>=3:
        mul,add,mask=a[:3]
        who='攻击方'
    elif k=='CommonChangeBaseReceiveDamageRatio' and len(a)==2:
        add,mul=a
        mask=0
        who='受击方'
    elif k in ('EventSetSkillDamFactor','PassiveCBChangeSkillDamFactor','StateCBChangeSkillDamFactor') and len(a)>=3:
        add,mul,mask=a[:3]
        who='攻击方' if k=='EventSetSkillDamFactor' else '技能记录'
    elif k=='EventCBChangeLuckyHit':
        yield '幸运率',value(a[0],False)+' 个百分点','需幸运字段'
        return
    elif k=='EventChangeDamCrazyEff':
        yield '暴击倍率','比例 '+value(a[1])+' 后加 '+value(a[0],False),'需暴击字段，定值按万分制'
        return
    elif k=='CommonModifyDamResistance':
        yield '抗性',value(a[0]),str(a[1])+' / '+str(a[2])
        return
    elif k in ('CommonChangePerformAttr','CommonChangeCareerPerformAttr','CommonChangeAttr','CommonChangeWeaponAttr','EventCBChangeWeaponAttr','EventCBChangeAllWeaponAttr'):
        if k=='CommonChangePerformAttr':scope='技能'+str(a[0]);a=a[1:]
        elif k=='CommonChangeCareerPerformAttr':scope='主技能'
        elif k=='CommonChangeAttr':scope='角色'
        else:scope='武器'
        if len(a)<3:return
        attr,ratio,flat=a[:3]
        if scope=='武器':ratio,flat=flat,ratio
        for label,x in [('比例',ratio),('定值',flat)]:
            if x!=0:yield ('基础攻击' if attr=='Att' else '属性')+label,value(x,label=='比例'),scope+' / '+str(attr)
        return
    elif k=='EventAddRecordDamFactor':
        yield '改写已有记录','正增幅追加 '+value(a[1]),str(a[0])
        return
    elif k in ('EventTargetDamage','EventTargetSputterDamage','EventTargetShareDamage','EventCBCopyCurPerformDamage'):
        yield '另段或分摊','需另算',k
        return
    else:return
    scope=masks.get(mask,str(mask)) if mask else '未限类型'
    if k=='CommonChangeOwnerBaseDamRatio':scope+='（所有者）'
    if k=='EventChangeDamFactor' and suffix:scope+='，键后缀 '+str(suffix)
    if add!=0:yield who+'加算',value(add),scope
    if mul!=0:yield who+'乘算',value(mul),scope


def evidence(mods,entries):
    by_id=defaultdict(list)
    for k,row in entries.items():
        path=row[-1]
        sources=[(path,'本体')]
        for sid,(api,line) in state_links(mods[path]).items():
            sp=f'state/st{sid}.py'
            if sp in mods:sources.append((sp,f'{api} 行{line} → {sid}'))
        for p,route in sources:
            for n,fn,api,args in calls(mods[p]):
                a=unpack(args)
                for group,v,scope in factors(api,a):
                    by_id[k].append([route,group,v,scope,fn,api,p+'#'+str(n)])
    return by_id

def read_notes():
    notes={}
    for p in sorted((ROOT/'notes').glob('*.tsv')):
        for line in p.read_text(encoding='utf-8-sig').splitlines():
            if not line.strip():continue
            key,desc,cond,source=line.split('\t')
            k=int(key)
            assert k not in notes and all([desc,cond,source]), (p,key)
            notes[k]=[desc,cond,source]
    return notes

def flag(desc,cond):
    if re.search('待核|待证|待实测|待查|不确定|未明|待确认|待验证|未知|未确认|需核|未能|未查明|未追|待复核|未定位|未验证|尚未|未找到|待测|未证|另证|待定|无法把|未解|存疑|未找到|待补|未闭合|待追|不详|需实测|待验|需另证|未落实',desc+cond):
        return '有待核项'
    return '静态分析'

def build(game):
    mods=data(game)
    entries=roster(mods)
    traces=evidence(mods,entries)
    notes=read_notes()
    assert entries.keys()==notes.keys(),sorted(entries.keys()^notes.keys())
    rows=[]
    detail=[]
    for k in sorted(entries, key=lambda x:(-entries[x][6],['觉醒','灵佑','秘卷'].index(entries[x][0]),entries[x][8] or 999,x)):
        cat,hero,group,key,name,lv,main,config,job,path=entries[k]
        desc,cond,source=notes[k]
        tags='、'.join(dict.fromkeys(e[1] for e in traces[k]))
        rows.append([cat,hero,k,name,desc,cond,flag(desc,cond),source,'主表' if main else '附录',group,config,lv,job,path,tags])
        for t in traces[k]:detail.append([cat,hero,k,name]+t)
    for k,tag in [(2126,'攻击方加算'),(5701,'攻击方加算'),(5786,'攻击方乘算'),(2116,'受击方加算'),(5878,'技能记录加算'),(2043,'技能记录乘算'),(13506,'攻击方乘算'),(3101,'基础攻击比例'),(3818,'改写已有记录')]:
        assert tag in {e[1] for e in traces[k]},(k,tag,traces[k])
    write('atlas.csv',['类别','英雄','ID','名称','乘区与叠加方式','生效条件与限制','核对提示','判断依据','范围','配置分组','配置依据','脚本最高等级','职业ID','PC脚本','自动定位的写入类型（含条件分支）'],rows)
    write('writes.csv',['类别','英雄','ID','名称','路径线索','写入位置','改变量（乘算列为增幅）','作用对象或掩码','动作或回调','接口','脚本行号'],detail)
    render(rows,traces)
    print(len(rows),'entries,',len(detail),'writes,',len([x for x in traces.values() if x]),'with writes')
    print(Counter((r[8],r[0],r[6]) for r in rows))

def render(rows,traces):
    template=(ROOT/'atlas.html').read_text(encoding='utf-8')
    payload=json.dumps([r+[traces.get(int(r[2]),[])] for r in rows],ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    (out/'atlas.html').write_text(template.replace('__DATA__',payload),encoding='utf-8',newline='\n')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    build(Path(sys.argv[1]))
