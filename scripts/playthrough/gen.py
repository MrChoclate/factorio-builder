import sys
sys.path.insert(0,'/home/user/factorio-builder/scripts')
import json, math, io, contextlib
from collections import defaultdict, Counter, deque
with contextlib.redirect_stdout(io.StringIO()):
    import orders as O
import score as S
from flow import trace, VEC
g=O.g; log=O.best[1].LOG
B=[S.decode(open(f'/tmp/gd/goal-down-stage-{i}.txt').read())[0] for i in (1,2,3)]
T3=trace(g,B[2]['entities'],B[2].get('wires')); sup=T3.supplied()
key=lambda e:(e['name'],e['position']['x'],e['position']['y'])
F=[]
for b in B:
    f=trace(g,b['entities'],b.get('wires'),sup); F.append(f); print(len(f.issues),f.issues[:4],f.shortages[:3],{p[:4]:round(f.made(p)) for p in S.SCIENCES})
E=B[2]['entities']; idx={key(e):i for i,e in enumerate(E)}
stage=[3]*len(E)
for k in (2,1,0):
    for e in B[k]['entities']: stage[idx[key(e)]]=k
f=T3
# node -> entity
n2e={}
for k,parts in f.belt.items():
    for q in parts:
        if isinstance(q,tuple): n2e[q[1]]=n2e[q[2]]=k
        else: pass
for k,v in f.chest.items():
    if isinstance(k,int): n2e[v]=k
under={}                                              # input half -> output half
for k,parts in f.belt.items():
    for q in parts:
        if isinstance(q,int): under[q]=k
# fluid nets -> pipes
netpipes=defaultdict(list)
for k in f.pipe: netpipes[f.findnet(k)].append(k)
ins=defaultdict(list)                                  # machine/any entity -> inserters that touch it
IN=[]
for k,e in enumerate(E):
    if g.E.get(e['name'])!='inserter': continue
    d=e.get('direction',0)//4*4%16; r=g.arm[e['name']]; v=VEC[d]; x,y=math.floor(e['position']['x']),math.floor(e['position']['y'])
    a,b=f.tile.get((x+v[0]*r,y+v[1]*r)),f.tile.get((x-v[0]*r,y-v[1]*r)); IN.append((k,a,b))
    for t in (a,b):
        if t is not None: ins[t].append(k)
def path(m,st):
    """everything between the outside (or the machines that make it) and this machine, plus its arms"""
    out=dict.fromkeys(i for i in ins[m['ent']] if stage[i]<=st); mk=set(); seen={m['in']}; todo=deque([m['in']]); want=m['accept']
    while todo:
        u=todo.popleft()
        for v,mask in f.up[u]:
            if not (f.have[v]&mask&want): continue
            if v in seen: continue
            seen.add(v); todo.append(v)
            if v in n2e:
                k=n2e[v]
                if stage[k]<=st: out[k]=None
                if k in under and stage[under[k]]<=st: out[under[k]]=None
            for k in netpipes.get(v,()):
                if stage[k]<=st: out[k]=None
    # its own way out: until the belt joins something already there is part of whoever wants it
    return list(out)
near=lambda e,x,y: math.dist((e['position']['x'],e['position']['y']),(x,y))
mach={m['ent']:m for m in f.mach}
def recipe(m): return 'smelt' if m['kind']=='furnace' else 'lab' if m['kind']=='lab' else m['recipe']
pend=defaultdict(list)
for m in f.mach: pend[stage[m['ent']],m['name'],'refinery' if m['name']=='oil-refinery' else recipe(m)].append(m)
MINE=(0,-40); MALL=(195,0)
for q,l in pend.items():
    l.sort(key=lambda m:(near(E[m['ent']],*(MINE if q[2]=='smelt' else MALL))))
# furnaces: iron for the mall first, by belts that arrive in the stage
poles={k for k,e in enumerate(E) if g.E.get(e['name'])=='electric-pole'}
placed=set(); order=[]; budget=Counter(); waiting=[]; conn={}
left={k for k in range(len(E)) if k not in mach}
virt=Counter()
def assign(o,st):
    """spend the pieces of this order on the unfinished connections that need least"""
    again=True
    while again:
        again=False
        waiting.sort(key=lambda w:(w[2]=='lab',len(w[1])))
        for w in list(waiting):
            w[1]=[k for k in w[1] if k in left]
            if not w[1]:
                waiting.remove(w); conn[w[0]['ent']]=len(order)-0; again=True; continue
            for k in w[1]:
                n=E[k]['name']
                if budget[n]>=1: budget[n]-=1; left.discard(k); o['e'].append(k); again=True
            if again: break
            if all(budget[n]<1 for n in list(budget)): break
PLAYER=len(sys.argv)>1 and sys.argv[1]=='player'
if PLAYER:
    exec(open('/tmp/gd/player.py').read())
else:
    total=Counter(); given=Counter()
    techs=[]
    for x in log:
        if x[0]=='tech': techs.append(dict(t=x[1],end=x[3])); continue
        _,st,what,now,ready,end,items=x; o=dict(st=st,at=now,end=end,e=[],v={}); 
        for n,c in items.items():
            kind=g.E.get(n)
            if isinstance(what,(list,tuple)) and n==what[0]:
                l=pend[st,n,what[1]]
                for _ in range(int(c)):
                    if not l: print('no more',st,what); break
                    m=l.pop(0); o['e'].append(m['ent']); waiting.append([m,path(m,st),what[1]])
                continue
            budget[n]+=c if n not in('electric-mining-drill','burner-mining-drill','steam-engine','boiler','offshore-pump','pumpjack') else 0
            if n in('electric-mining-drill','burner-mining-drill','steam-engine','boiler','offshore-pump','pumpjack'):
                virt[n]+=c; k=math.floor(virt[n]+.001) if n!='offshore-pump' else math.ceil(virt[n]); k-=total[n]
                if k>0: o['v'][n]=k; total[n]+=k
                for a,b,r in (('electric-mining-drill','transport-belt',1.5),('electric-mining-drill','small-electric-pole',.3),('boiler','pipe',4),('pumpjack','pipe',5)):
                    if a==n and k>0: o['v'][b]=o['v'].get(b,0)+math.ceil(k*r); budget[b]-=k*r
        assign(o,st); order.append(o)
        lastst=st
        nxt=[y for y in log if y[0]=='order' and False]
        # stage finished? put down what is left of it
        done=not any(l for q,l in pend.items() if q[0]==st)
        if done:
            rest=[k for k in left if stage[k]<=st]
            if rest:
                rest.sort(key=lambda k:(E[k]['position']['x']//20,E[k]['position']['y']))
                for i in range(0,len(rest),60):
                    p=rest[i:i+60]; order.append(dict(st=st,at=now,end=end,e=p,v={}))
                    for k in p: left.discard(k)
                for w in list(waiting):
                    w[1]=[k for k in w[1] if k in left]
                    if not w[1]: waiting.remove(w); conn[w[0]['ent']]=len(order)
# starter machines: free ground near the mine
used=set(f.tile)
def spot(w):
    for r in range(10,80):
        for x in range(20,20+r):
            for y in range(-60,30):
                if all((x+a,y+b) not in used for a in range(-1,w+1) for b in range(-1,w+1)):
                    used.update((x+a,y+b) for a in range(w) for b in range(w)); return x+w/2,y+w/2
SA=spot(3); SF=min(((x+1,y+1) for x in range(15,60) for y in range(-20,20) if all((x+a,y+b) not in used for a in range(-1,3) for b in range(-1,3))),key=lambda p:math.dist(p,SA)); print('starters',SA,SF)
order=[o for o in order if o['e'] or o['v']]
print('orders',len(order),'left',len(left),'waiting',len(waiting),'virt',total)
print('unspent',{n:round(c) for n,c in budget.items() if c>1})
# belt pieces consumed by miners: paid for
cable=sum(1 for o in order for k in o['e'])
ents=[]
for k,e in enumerate(E):
    q=dict(n=e['name'],x=e['position']['x'],y=e['position']['y'],d=e.get('direction',0))
    for a in ('type','filter','output_priority','filters','use_filters','input_priority'):
        if a in e: q[a]=e[a]
    if k in mach and mach[k]['recipe']: q['r']=mach[k]['recipe']
    if e.get('mirror'): q['mirror']=True
    if k in mach and mach[k]['kind']=='furnace': q['s']=mach[k]['may'][0][2]; 
    if k in mach: q['c']=conn.get(k,10**6)
    cb=e.get('control_behavior') or {}
    if cb.get('circuit_condition'): q['cc']=cb['circuit_condition'].get('constant',100)
    ents.append(q)
for k,a,b in IN:
    if 'cc' in ents[k] and isinstance(b,int): ents[k]['to']=b
carry=defaultdict(list)                               # belts where the player finds an item
for u,k in n2e.items():
    if k in f.belt and g.E[E[k]['name']]=='transport-belt' and stage[k]<2:
        for i in f.names(f.have[u]):
            if i not in ('iron-ore','copper-ore','stone','coal') : carry[i].append(k)
for i,l in carry.items(): l[:]=sorted(set(l),key=lambda k:near(E[k],*MALL)); l[:]=l[::max(1,len(l)//300)]
c=f.connections()
R={r:dict(i=[[a,b,a in g.fluids] for a,b in q['i'].items()],o=q['o'],t=q['t'],hand=any(z in('crafting','advanced-crafting') for z in q['cat']) and not any(a in g.fluids for a in q['i'])) for r,q in g.R.items() if len(q['o'])==1}
T={t['t']:dict(count=g.T[t['t']]['count'],packs=g.T[t['t']]['packs'],pre=g.T[t['t']]['pre'],trig=g.T[t['t']]['trig'],time=g.T[t['t']]['time']) for t in techs}
RI={i:g.recipe(i) for i in {a for q in R.values() for a in q['o']} if g.recipe(i) in R}
plan=dict(ents=ents,orders=[dict(e=[k+1 for k in o['e']],v=o['v'],st=o['st'],at=o['at'],end=o['end']) for o in order],techs=[t['t'] for t in techs],T=T,R=R,RI=RI,carry={i:[k+1 for k in l] for i,l in carry.items()},
          belts=[(i,x,y,l) for i,x,y,l in c[0]],fluids=c[1],SA=SA,SF=SF)
json.dump(plan,open('/tmp/gd/plan.json','w'),separators=(',',':'))
print('connected by order: ', sorted(Counter(v//20*20 for v in conn.values()).items())); print(len(json.dumps(plan)))
