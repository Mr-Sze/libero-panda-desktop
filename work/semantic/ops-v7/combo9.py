import sys,json
from pathlib import Path
sys.path.insert(0,'../work/semantic/ops-v7')
from semantic_plan import *
from semantic_motion import Driver
from panda_ops import preview
from vla_sim import Scene
s=Scene(0,1)
v=Driver(s)
p=None
try:
 p=Planner()
 print(p.ready)
 for text in ('把奶酪收进任意能关上的抽屉，等一秒后回到待命位','把酒瓶放进第一层抽屉，等两秒，检查酒瓶是否在第一层'):
    raw=p.plan(text,state(v),s.frames()[0].tobytes())['plan']
    print(text,repr(raw))
    try:plan=build_plan(raw,text,v)
    except ValueError as ex:
        print('REJECTED',ex)
        continue
    print(plan)
    if '酒瓶' not in text:continue
    ops=[]
    v.on_op=lambda i,name:ops.append(name)
    expected=[name for i,name in preview(plan,v.held)]
    for i,cmd in enumerate(plan):
        cycles=sum(1 for _ in v.operate(cmd))
        if isinstance(plan,Route):plan.verify(v,i)
        print(cmd,cycles,state(v))
    assert expected==ops and v.ws.drawer_region('bottle','top') and v.upright('bottle')
    print('PASS',text,len(ops))
finally:
 if p:p.close()
 s.close()
