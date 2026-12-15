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
import imageio_ffmpeg as ff
from PIL import Image,ImageDraw,ImageFont
font=ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc',21)
small=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',17)
movie=ff.write_frames('Panda-primitives.mp4',(800,752),fps=25,macro_block_size=8,output_params=['-threads','2','-crf','18'])
movie.send(None)
def frame(text,cmd,detail,n=1):
    im=Image.new('RGB',(800,752),'#101923')
    im.paste(Image.fromarray(s.overview()),(0,60))
    d=ImageDraw.Draw(im)
    d.text((18,14),text,font=font,fill='white')
    d.text((595,18),'Qwen3.5-9B  /  Panda',font=small,fill='#55e2c4')
    d.text((18,672),cmd,font=font,fill='#55e2c4')
    d.text((18,710),detail,font=small,fill='#dce9ef')
    for _ in range(n):movie.send(im.tobytes())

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
        frame(text,'模型翻译    ·    '+'   →   '.join(x.split()[0] for x in r['plan'].splitlines()),f'预览    {len(plan)} 步    /    {len(expected)} 项元操作',32)
        for i,c in enumerate(plan):
            n=0
            for _ in v.operate(c):
                n+=1
                frame(text,f'{len(ops):02} / {len(expected):02}     '+v.primitive+'    ·    '+v.note,describe(c)+f'      夹爪开度 {v.a.width(0)*1000:.1f} mm')
            print('executed',n,c,state(v),flush=True)
            if isinstance(plan,Route):plan.verify(v,i)
        frame(text,'目标检查通过',v.result or '已完成',42)
        line.update(result=state(v),ops=ops)
        assert expected==ops,(expected,ops)
        print('PASS',text,flush=True)
try:
    p=Planner()
    print(p.ready)
    for text in ['把奶酪放入黑碗','把黑碗放在盘子上','把盘子推到炉灶前','打开柜子的第二层抽屉','打开第一层抽屉并把黑碗放进去','把黑碗放在炉灶上','把黑碗放到柜顶','把酒瓶放上酒架','把酒瓶放到柜顶','打开炉灶','拿起酒瓶抬高8厘米，等一秒放回原位','把酒瓶移到盘子上方，不要松开','打开炉灶，等一秒，再关闭炉灶','把奶酪放在盘子上，酒瓶放在炉灶上']:
        run(text)
    run('拿起酒瓶，在盘子上方停两秒再放下，检查是否放稳',True)
    assert v.ws.resting_on('bottle')=='plate'
    run('把酒瓶放回桌面',True)
    assert v.ws.resting_on('bottle')=='table'
    run('把酒瓶放上酒架',True)
    assert v.ws.resting_on('bottle')=='rack'
finally:
    movie.close()
    Path('../work/semantic/ops-v7/final.json').write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding='utf8')
    if p:p.close()
    s.close()
