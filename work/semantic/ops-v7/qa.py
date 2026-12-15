"""Run from outputs with local simulator environment."""
import sys,time,json,gc
from pathlib import Path
sys.path.insert(0,'../work/semantic/ops-v7')
from semantic_plan import *
from semantic_motion import Driver
from panda_ops import preview
from vla_sim import Scene
s=Scene(0,1)
v=Driver(s)
p=None
log=[]
def run(text,execute=False):
    line={'text':text,'scene':state(v)}
    log.append(line)
    print(text,flush=True)
    r=p.plan(text,state(v),s.frames()[0].tobytes())
    line['raw']=r['plan']
    try:plan=build_plan(r['plan'],text,v)
    except ValueError as e:
        line['error']=str(e)
        print(r['plan'].replace('\n','/'),'--',e)
        if execute:raise
        return
    print(r['plan'].replace('\n','/'),'=>',plan,getattr(plan,'expanded',None),flush=True)
    line.update(plan=plan,expanded=getattr(plan,'expanded',None))
    if execute:
        ops=[]
        v.on_op=lambda i,name:ops.append(name)
        expected=[x for i,x in preview(plan,v.held)]
        for i,c in enumerate(plan):
            n=sum(1 for _ in v.operate(c))
            print('executed',n,c,state(v),flush=True)
            if isinstance(plan,Route):plan.verify(v,i)
        line.update(result=state(v),ops=ops)
        assert expected==ops,(expected,ops)
        print('PASS',text,flush=True)
try:
    p=Planner()
    print(p.ready)
    for text in ['将瓶子放在柜子第一层','把奶酪收进任意能关上的抽屉','打开炉灶','把炉灶关掉','只开第一层抽屉，别碰碗','把奶酪放在盘子上，酒瓶放在炉灶上','把奶酪和酒瓶互换位置','拿起苹果','把奶酪向左挪五厘米','先打开中层抽屉，再关上','把黑碗放在盘子上','把奶酪放到黑碗里','抓起酒瓶抬高8厘米，停一秒再放回原位','把瓶子移到盘子上方，不要松开','移到奶酪上方，顺时针转30度，再回到待命位置','把盘子推到炉灶前']:
        run(text)
    run('拿起酒瓶，在盘子上方停两秒再放下，检查是否放稳',True)
    assert v.ws.resting_on('bottle')=='plate'
    run('把酒瓶放回桌面',True)
    run('打开炉灶，等待一秒，再关闭炉灶',True)
finally:
    Path('../work/semantic/ops-v7/results.json').write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding='utf8')
    if p:p.close()
    s.close()
