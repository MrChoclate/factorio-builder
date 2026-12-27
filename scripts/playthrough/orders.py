import sys; sys.path.insert(0,'/home/user/factorio-builder/scripts')
import score as S, json, math
from collections import Counter
g=S.Game(); L=[S.load(g,b) for i in (1,2,3) for b in S.decode(open(f'/tmp/gd/goal-down-stage-{i}.txt').read())]
log=[]; oo=S.Sim.place; ob=S.Sim.build; od=S.Sim.done; oi=S.Sim.__init__
def ini(s,*a,**k): oi(s,*a,**k); s.LOG=[]
def place(s,items,dist,walk,ready,now):
    r=oo(s,items,dist,walk,ready,now); s.LOG.append(['order',round(now),round(ready),round(r[0]),{k:round(v,2) for k,v in items.items() if v>.01}]); return r
def build(s,k,j,now,slot):
    st=s.stages[k]; lab=(j if isinstance(j,str) else tuple(st['build'][j][:2])); ob(s,k,j,now,slot); s.LOG[-1][1:1]=[k,lab]
def done(s,t,end,now,why,i): od(s,t,end,now,why,i); s.LOG.append(['tech',t,round(now),round(end),why])
S.Sim.__init__,S.Sim.place,S.Sim.build,S.Sim.done=ini,place,build,done
best=None
for p in S.POLICIES:
    m=S.Sim(g,S.stages_of(g,L),60,S.PARAMS,True,p); r=m.run()
    print(p,r['score'],r['silo'])
    if best is None or r['score']<best[0]['score']: best=r,m
json.dump(best[1].LOG,open('/tmp/gd/log.json','w'))
if __name__=='__main__':
    for x in best[1].LOG[:70]: print(x)
    print(len(best[1].LOG)); print([ (k,v) for k,v in best[0].items() if k in('sciences','silo','base')])
    for l in L:
        print(l['label'],{f'{k[0][-9:]}:{k[1]}':(v[0],round(v[1],1)) for k,v in l['groups'].items()},dict(l['others']),l['outside'])
