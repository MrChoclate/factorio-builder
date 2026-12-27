#!/usr/bin/env python3
"""Raise the chest limits of the mall to the largest amount that any later step needs. Usage: limits.py in.json out.json"""
import base64, json, os, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import score as S
from collections import Counter
d=json.load(open(sys.argv[1])); need=Counter(); n=0; m=Counter()
for t in d['steps'][11:]:
    for i,v in t['materials'].items(): need[i]=max(need[i],v)
bs=[S.decode(t['blueprint'])[0] for t in d['steps']]
def sig(e):
    q=(e.get('control_behavior') or {}).get('circuit_condition'); return (q['first_signal']['name'],q) if q else (None,None)
for b in bs:
    for e in b['entities']: m[sig(e)[0]]+=1
for t,b in zip(d['steps'],bs):
    ch=False
    for e in b['entities']:
        i,q=sig(e)
        if i and need[i] and need[i]//m[i]+1>q.get('constant',0): q['constant']=need[i]//m[i]+1; n+=1; ch=True
    if ch: t['blueprint']='0'+base64.b64encode(zlib.compress(json.dumps({'blueprint':b}).encode())).decode()
print(n); json.dump(d,open(sys.argv[2],'w'))
