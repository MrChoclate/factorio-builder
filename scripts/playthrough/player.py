techs=[dict(t=x[1],end=x[3]) for x in log if x[0]=='tech']
total=Counter(); virt=Counter()
def up_furnaces(m):
    """furnaces whose product reaches this machine"""
    seen={m['in']}; todo=[m['in']]; 
    while todo:
        u=todo.pop()
        for v,mask in f.up[u]:
            if f.have[v]&mask&m['accept'] and v not in seen: seen.add(v); todo.append(v)
    return [x for x in f.mach if x['kind']=='furnace' and any(v in seen for v,_ in x['dst'])]
bym=defaultdict(list)
for m in f.mach: bym[stage[m['ent']],recipe(m)].append(m)
for l in bym.values(): l.sort(key=lambda m:m['x'])
seq=[]; have_=set()
def go(ms,extra=()):
    for m in ms:
        if m['ent'] not in have_: have_.add(m['ent']); seq.append(m)
def with_furnaces(m,n):
    """n more furnaces of every kind that this machine eats from, next to the ones that stand"""
    kinds=defaultdict(list)
    for x in up_furnaces(m):
        if stage[x['ent']]==0 and x['ent'] not in have_: kinds[x['may'][0][2]].append(x)
    for q,l in kinds.items():
        l.sort(key=lambda x:(x['x'])); go(l[:n])
mall=lambda r:[m for m in bym[0,r] if m['x']>150]
gear=mall('iron-gear-wheel'); lab=bym[0,'lab']; red=bym[0,'automation-science-pack']; green=bym[0,'logistic-science-pack']
basic=['iron-gear-wheel','transport-belt','copper-cable','electronic-circuit','inserter','assembling-machine-1','small-electric-pole','stone-furnace','electric-mining-drill','lab']
c1=[m for m in bym[0,'electronic-circuit'] if m['x']==164.5][0]; cb=[m for m in bym[0,'copper-cable'] if m['x']==160.5][0]
with_furnaces(gear[0],4); with_furnaces(cb,2); go(sorted(lab,key=lambda m:m['x'])[:3]); with_furnaces(gear[0],4); go(gear[:1]); go(mall('transport-belt')[-1:])
with_furnaces(cb,3); go([cb,c1]); go([m for m in bym[0,'inserter'] if m['x']==199.5]); go(mall('assembling-machine-1'))
with_furnaces(mall('stone-furnace')[0],3); go(mall('stone-furnace')); go(mall('electric-mining-drill')); go(mall('small-electric-pole'))
with_furnaces(gear[0],8)
go(red[:4]); go(lab[:8])
for r in ('splitter','underground-belt','pipe','long-handed-inserter','steam-engine','boiler','offshore-pump','iron-stick','medium-electric-pole','fast-inserter','pipe-to-ground'): go(mall(r))
for q in sorted({k[1] for k in bym if k[0]==0}-{'smelt','lab','automation-science-pack','logistic-science-pack'}): go(bym[0,q])
go(green[:4]); go(lab[:20]); F0=bym[0,'smelt']; 
for a in range(3):
    for q in (red,green): go(q[:4+4*a])
    for s_ in ('iron-plate','copper-plate','stone-brick','steel-plate'):
        l=[m for m in F0 if m['may'][0][2]==s_]; l.sort(key=lambda m:(m['y']<-50,m['x'])); go(l[:len(l)*(a+1)//3])
    go(lab[:20*(a+1)])
go(F0); go(red); go(green); go([m for m in f.mach if stage[m['ent']]==0])
def dep(m,_c={}):
    r=recipe(m)
    if m['kind']=='furnace': return 0 if m['may'][0][2]!='steel-plate' else 1
    if r=='refinery': return 1
    if r=='lab': return 99
    def d(r,seen=()):
        if r not in g.R or r in seen: return 0
        if r in _c: return _c[r]
        _c[r]=1+max([0]+[d(g.recipe(i),(*seen,r)) for i in g.R[r]['i']]); return _c[r]
    return d(m['recipe'])
for st in (1,2):
    ms=[m for m in f.mach if stage[m['ent']]==st]
    ms.sort(key=lambda m:(dep(m),str(recipe(m)),round(m['y']/12) if m['kind']=='furnace' else 0,m['x'])); go(ms)
assert len(seq)==len(f.mach)
kwsum=0.; kwhave=75.; nf=0
def cost(m):
    """the player's mines, power and wells for this machine, as the score counts them"""
    global kwsum,kwhave,nf
    v={}; kw=g.M[m['name']]['kw']; d=0
    if m['kind']=='furnace':
        nf+=1; sp=g.M[m['name']]['speed']
        if nf<=14: virt['burner-mining-drill']+=1.28
        else: d=.5432*sp/1.0
    if m['name']=='oil-refinery': virt['pumpjack']+=2; kw+=180
    kwsum+=kw+90*d
    while kwsum>kwhave: kwhave+=1800; virt['boiler']+=1; virt['steam-engine']+=2; virt['offshore-pump']+=.05; d+=.9
    virt['electric-mining-drill']+=d
    for n in list(virt):
        k=math.floor(virt[n]+.001) if n!='offshore-pump' else math.ceil(virt[n]); k-=total[n]
        if k>0:
            v[n]=k; total[n]+=k
            for a,b,r in (('electric-mining-drill','transport-belt',1.5),('electric-mining-drill','small-electric-pole',.3),('boiler','pipe',4),('pumpjack','pipe',5)):
                if a==n: v[b]=v.get(b,0)+math.ceil(k*r)
    return v
MAX=60
last=0
def flush(st,ks):
    ks=[k for k in ks if k in left]
    for i in range(0,len(ks),MAX):
        order.append(dict(st=st,at=0,end=0,e=ks[i:i+MAX],v={}))
        for k in ks[i:i+MAX]: left.discard(k)
def merge(o,m,p,v):
    o['e'].append(m['ent']); o['e']+=p
    for a,b in v.items(): o['v'][a]=o['v'].get(a,0)+b
cur=None; have2=[]
for m in seq:
    st=stage[m['ent']]
    if st!=last:
        flush(last,sorted((k for k in left if stage[k]<=last),key=lambda k:(E[k]['position']['x']//20,E[k]['position']['y']))); last=st; cur=None
    if len(have2)<11: have2.append(m); cur=dict(st=st,at=0,end=0,e=[m['ent']],v=cost(m)); order.append(cur); cur=None; continue   # fed by hand at first
    if have2[0]:
        for w in [x for x in have2 if x['kind']=='furnace']:
            p=[k for k in path(w,st) if k in left]; p.sort(key=lambda k:E[k]['position']['x'])
            for k in p: left.discard(k)
            for i in range(0,len(p),MAX): order.append(dict(st=st,at=0,end=0,e=p[i:i+MAX],v={}))
            conn[w['ent']]=len(order)
        have2=[None]; have2.extend([None]*11)
    p=[] if recipe(m)=='lab' and len(order)<40 else [k for k in path(m,st) if k in left]; p.sort(key=lambda k:E[k]['position']['x']); v=cost(m)
    for k in p: left.discard(k)
    # also the poles that reach it
    while len(p)>MAX: order.append(dict(st=st,at=0,end=0,e=p[:MAX],v={})); p=p[MAX:]; cur=None
    if cur is None or len(cur['e'])+len(p)>MAX*.7 or sum(k in mach for k in cur['e'])>=(4 if len(order)<60 else 12): cur=dict(st=st,at=0,end=0,e=[],v={}); order.append(cur)
    merge(cur,m,p,v); conn[m['ent']]=len(order)
flush(2,sorted(left,key=lambda k:(E[k]['position']['x']//20,E[k]['position']['y'])))
waiting=[]
