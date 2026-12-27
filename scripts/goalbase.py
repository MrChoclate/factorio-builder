import sys,time; sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
from blocks import *; from layout import *; from compose import *; import pickle
t0=time.time(); lib=library()
S=lambda j,n,st,h=0,w='sw':[(f"{j}{i}",f"{w}:{j}",st[i]) for i in range(n)]+([(f"{j}h",f"{w.replace('s','h')}:{j}",st[-1])] if h else [])
wall=[*S("iron-plate",8,[1,1,2,2,3,3,3,3],1),*S("copper-plate",5,[1,2,3,3,3],1),*S("stone-brick",1,[2],1)]
wall.sort(key=lambda w:w[2])
half=(len(wall)+1)//2
steel=stack(S("steel-plate",4,[1,2,3,3],1,"s"),lib)
one=lambda k,n,st:Item([(k,lib[n],0,0,st)])
items=[steel]+[one(*a) for a in [("mall","mall",1),("rg","red-green",1),("blue","blue",2),("mil","military",2),("lds1","lds",3),("lds2","lds",3),("pu1","processing",3),("pu2","processing",3),
 ("frames","frames",3),("yellow","yellow",3),("modules","modules",3),("furnaces","furnaces",3),("rails","rails",3),("purple","purple",3),("oil1","oil",2),("oil2","oil",3),("pl1","plastic",3),("pl2","plastic",3)]]
lab=lib["labs"]; items.append(Item([("labs",lab,0,0,1),("labs+",lib["labs+"],15,0,1)]))
fixed=[stack(wall[:9],lib,True),stack(wall[9:],lib,True)]
def raws(site):
    y=min(y+b.box[1] for b,x,y,_ in site.values())-8
    s=dict(site)
    cx=max(x+b.box[2] for k,(b,x,y_,_) in site.items() if k.startswith("iron"))+10
    s["raw coal"]=(lib["raw:coal"],cx+120,y,1); s["raw coal2"]=(lib["raw:coal"],cx+4,y,1); s["raw stone"]=(lib["raw:stone"],cx+60,y,1)
    return s
best=None
for nc in (3,4):
    c=place(fixed,items,nc,seed=0,steps=1500,raw=raws); print(nc,round(c[0]),[[i.parts[0][0] for i in col] for col in c[1]],round(time.time()-t0,1))
    if best is None or c[0]<best[0]: best=c
site=raws(put(*best[1:])); c,links=cost(site); print(c,len(links))
import pickle; pickle.dump((site,links),open('/tmp/site.pkl','wb'))

yt=min(y+b.box[1] for b,x,y,_ in site.values())-6
ox=site['oil1'][1]+30
wells=[("crude",(ox,yt),N),("water",(ox+3,yt),N)]
t=time.time(); b=compose(site,links,wells=wells,log=print); print('compose',time.time()-t,b.bad,len(b.ents))
pickle.dump(b,open('/tmp/b.pkl','wb'))
