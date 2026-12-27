import sys; sys.path.insert(0,'/home/user/factorio-builder/scripts')
import score as S
from flow import trace
from collections import Counter,defaultdict
g=S.Game(); prev=None
for i in (1,2,3):
  b=S.decode(open(f'/tmp/gd/goal-down-stage-{i}.txt').read())[0]; E=b['entities']
  f=trace(g,E,b.get('wires')); c=f.connections()
  xs=[e['position']['x'] for e in E]; ys=[e['position']['y'] for e in E]
  print(i,len(E),min(xs),max(xs),min(ys),max(ys),'in',c[0],c[1],'exits',c[2])
  k={(e['name'],e['position']['x'],e['position']['y'],e.get('direction',0),e.get('recipe')) for e in E}
  if prev: print('gone',Counter(x[0] for x in prev-k),'new',len(k-prev))
  prev=k
  print(Counter(tuple(sorted(a for a in e if a not in('entity_number','position','name','direction','recipe'))) for e in E))
  if i==1:
    M=defaultdict(list)
    for m in f.mach: M[m['recipe'] or m['name']].append((m['x'],m['y']))
    for r,l in M.items(): print(r,l[:4])
    print([e for e in E if e['name'] in('iron-chest','splitter')][:3], [e for e in E if e.get('filters')][:2],[e for e in E if e['name']=='splitter' and 'filter' in e][:2])
