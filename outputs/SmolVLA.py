"""Interactive local inference and optional simulation-only MP4 export."""
import os,sys
os.environ['PYGAME_HIDE_SUPPORT_PROMPT']='1'
os.environ['OPENBLAS_NUM_THREADS']='1'
if '--video' in sys.argv:os.environ['SDL_VIDEODRIVER']='dummy'
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json,time
import pygame as pg
from PIL import Image
from vla_sim import Scene, Policy, ROOT, TASKS, Path

HERE=Path(__file__).resolve().parent
W,H=1120,768
BG='#101923'
SIDE='#192837'
WHITE='#f6faff'
SUB='#b4c5d6'
MINT='#52e4c6'
ORANGE='#ffad71'
FONT=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
LIMIT=300
DEMO=[(0,1),(1,0),(3,0),(9,0)]

@lru_cache(None)
def font(n,b):
    return pg.font.Font(str(FONT/('msyhbd.ttc' if b else 'msyh.ttc')),n)

def surface(rgb):
    return pg.image.frombuffer(rgb.tobytes(),(rgb.shape[1],rgb.shape[0]),'RGB')

class Panel:
    def __init__(self,video=False):
        self.video=video
        pg.display.init()
        pg.font.init()
        pg.display.set_caption('SmolVLA   /   LIBERO + Franka Panda')
        with Image.open(HERE/'SmolVLA.ico') as icon:
            icon=icon.convert('RGBA').resize((64,64))
            pg.display.set_icon(pg.image.fromstring(icon.tobytes(),icon.size,'RGBA'))
        dw,dh=pg.display.get_desktop_sizes()[0]
        scale=min(1.,(dw-48)/W,(dh-95)/H)
        self.win=pg.display.set_mode((int(W*scale),int(H*scale)),pg.RESIZABLE)
        self.s=pg.Surface((W,H))
        self.buttons=[]
        self.box=pg.Rect(0,0,W,H)
        self.loading('正在加载本地模型和仿真环境…')

    def label(self,txt,x,y,n=16,c=WHITE,b=False,anchor='midleft'):
        img=font(n,b).render(txt,True,c)
        self.s.blit(img,img.get_rect(**{anchor:(x,y)}))

    def show(self):
        if self.video:return
        w,h=self.win.get_size()
        scale=min(w/W,h/H)
        self.box=pg.Rect(0,0,max(1,int(scale*W)),max(1,int(scale*H)))
        self.box.center=w//2,h//2
        self.win.fill(BG)
        if self.box.size==(W,H):self.win.blit(self.s,self.box)
        else:self.win.blit(pg.transform.smoothscale(self.s,self.box.size),self.box)
        pg.display.flip()

    def loading(self,msg):
        self.buttons=[]
        self.s.fill(BG)
        self.label('SmolVLA',560,330,36,MINT,True,'center')
        self.label(msg,560,396,18,WHITE,False,'center')
        self.show()
        pg.event.pump()

    def button(self,x,w,k,txt,accent=False):
        r=pg.Rect(x,700,w,44)
        pg.draw.rect(self.s,MINT if accent else '#2a4054',r,border_radius=9)
        self.label(txt,*r.center,16,BG if accent else WHITE,True,'center')
        self.buttons.append((r,k))

    def draw(self,scene,frames,calls,ms,paused=False,thinking=False):
        self.buttons=[]
        s=self.s
        s.fill(BG)
        s.blit(surface(scene.overview()),(0,76))
        pg.draw.rect(s,SIDE,(800,76,320,600))
        lab=self.label
        lab('SmolVLA',22,36,26,MINT,True)
        lab('LIBERO-Goal   /   Panda',170,39,17,SUB)
        if scene.custom:
            title='自由指令   ·   手动判断结果' if scene.score_task is None else '自定义   ·   '+TASKS[scene.score_task][1]
        else:
            title=f'{scene.task+1:02d}    {TASKS[scene.task][1]}'
        lab(title,425,24,19,WHITE,True)
        text=scene.prompt
        while font(15,False).size(text)[0]>495:text=text[:-1]
        lab(text+('…' if text!=scene.prompt else ''),425,53,15,SUB)
        done=scene.success or scene.step_count>=LIMIT
        status='任务成功' if scene.success else '达到步数上限' if done else '已暂停' if paused else '推理中' if thinking else '执行中'
        if scene.success and not scene.step_count:status='目标已满足'
        if paused and not scene.step_count and not done:status='等待指令'
        tone=ORANGE if paused or (done and not scene.success) else MINT
        pg.draw.circle(s,tone,(961,38),5)
        lab(status,978,37,18,tone,True)
        for i,(cn,en) in enumerate([('主相机','AGENT'),('腕部相机','WRIST')]):
            y=76+i*298
            lab(cn,832,y+21,15,WHITE,True)
            lab(en,1088,y+21,13,SUB,True,'midright')
            frame=surface(frames[i])
            s.blit(frame,(832,y+40))
        pg.draw.rect(s,'#364956',(0,676,W,3))
        pg.draw.rect(s,MINT,(0,676,round(W*scene.step_count/LIMIT),3))
        lab(f'动作  {scene.step_count} / {LIMIT}',22,709,17,WHITE,True)
        lab(f'初始场景  {scene.idx+1:02d} / 50',22,737,14,SUB)
        lab(f'推理  {calls} 次',200,709,17,WHITE,True)
        lab(f'最近一次  {ms} ms' if ms else '等待首组动作',200,737,14,SUB)
        lab(f'夹爪  {scene.a.width(0)*1000:.0f} mm',370,709,17,WHITE,True)
        lab('RTX 3060  ·  本地运行',370,737,14,SUB)
        if self.video:
            lab('本机仿真录像',1087,709,17,MINT,True,'midright')
            lab('每 10 步重新观察并预测动作',1087,737,15,SUB,False,'midright')
        else:
            self.button(548,116,'prompt','输入指令  T',True)
            self.button(672,76,'prev','上一项')
            self.button(756,76,'next','下一项')
            self.button(840,84,'variant','换场景')
            self.button(932,78,'again','重跑')
            self.button(1018,86,'quit' if done else 'pause',
                        '退出' if done else ('开始' if not scene.step_count else '继续') if paused else '暂停')
        self.show()

    def input(self):
        for e in pg.event.get():
            if e.type==pg.QUIT:return 'quit'
            if e.type==pg.WINDOWSIZECHANGED:self.show()
            if e.type==pg.KEYDOWN:
                return {pg.K_ESCAPE:'quit',pg.K_SPACE:'pause',pg.K_r:'again',
                        pg.K_n:'next',pg.K_b:'prev',pg.K_v:'variant',pg.K_t:'prompt'}.get(e.key)
            if e.type==pg.MOUSEBUTTONDOWN and e.button==1:
                p=((e.pos[0]-self.box.x)*W/self.box.width,(e.pos[1]-self.box.y)*H/self.box.height)
                for rect,k in self.buttons:
                    if rect.collidepoint(p):return k
        return None

    def run(self):
        pool=ThreadPoolExecutor(max_workers=1)
        future=pool.submit(Policy)
        policy=scene=None
        clock=pg.time.Clock()
        try:
            while not future.done():
                if self.input()=='quit':
                    policy=future.result()
                    return
                clock.tick(25)
            policy=future.result()
            task,idx=DEMO[0]
            custom=None
            paused=True
            progress=ROOT/'last-run.json'
            def report(status):
                # User text stays in memory. Persist only counters and the benchmark label.
                progress.write_text(json.dumps(dict(task='custom' if scene.custom else scene.prompt,
                    initial_index=idx,status=status,steps=scene.step_count,
                    inferences=calls,gpu=policy.ready['gpu']),indent=2))
            while True:
                self.loading('正在加载桌面场景…')
                scene=Scene(task,idx)
                if custom is not None:scene.instruct(custom)
                q=deque()
                calls=ms=0
                frames=scene.frames()
                self.draw(scene,frames,calls,ms,paused)
                if not paused:report('already_satisfied' if scene.success else 'running')
                pending=None
                while True:
                    clock.tick(20)
                    event=self.input()
                    if event=='quit':return
                    done=scene.success or scene.step_count>=LIMIT
                    if event=='prompt':
                        from vla_prompt import request
                        self.draw(scene,frames,calls,ms,True)
                        answer=request()
                        pg.event.clear([pg.KEYDOWN,pg.MOUSEBUTTONDOWN])
                        if answer is None:
                            self.draw(scene,frames,calls,ms,paused)
                            continue
                        custom,restart=answer
                        if pending is not None:
                            pending.result()
                            pending=None
                        q.clear()
                        paused=False
                        if restart:break
                        scene.instruct(custom)
                        calls=ms=0
                        report('already_satisfied' if scene.success else 'running')
                        self.draw(scene,frames,calls,ms)
                        continue
                    if event=='pause' and done:event='again'
                    if event in ('prev','next','variant','again'):
                        if event in ('prev','next'):
                            task=(task+(1 if event=='next' else -1))%len(TASKS)
                            idx=dict(DEMO).get(task,0)
                            custom=None
                        if event=='variant':idx=(idx+1)%50
                        if pending is not None:pending.result()
                        paused=False
                        break
                    if event=='pause':
                        paused=not paused
                        report('paused' if paused else 'running')
                        self.draw(scene,frames,calls,ms,paused)
                    if done or paused:continue
                    if not q:
                        if pending is None:
                            pending=pool.submit(policy.infer,scene,frames)
                            self.draw(scene,frames,calls,ms,thinking=True)
                        if not pending.done():continue
                        result=pending.result()
                        pending=None
                        calls+=1
                        ms=result['ms']
                        q.extend(result['actions'])
                    scene.step(q.popleft())
                    frames=scene.frames()
                    self.draw(scene,frames,calls,ms)
                    if scene.success or scene.step_count>=LIMIT:
                        report('success' if scene.success else 'unscored' if scene.score_task is None else 'timeout')
                scene.close()
                scene=None
        finally:
            pool.shutdown(wait=True)
            if policy:policy.close()
            if scene:scene.close()
            pg.quit()

    def video_export(self):
        import imageio_ffmpeg as ff
        writer=ff.write_frames(str(ROOT/'results.mp4'),(W,H),fps=12,codec='libx264',
                           quality=8,macro_block_size=16,output_params=['-threads','3','-movflags','+faststart'])
        writer.send(None)
        model=Policy()
        report=[]
        def write(count=1):
            data=pg.image.tostring(self.s,'RGB')
            for _ in range(count):writer.send(data)
        try:
            for task,idx in DEMO:
                scene=Scene(task,idx)
                trace=[]
                try:
                    frames=scene.frames()
                    self.draw(scene,frames,0,0)
                    write(12)
                    while not scene.success and scene.step_count<LIMIT:
                        result=model.infer(scene,frames)
                        trace.append(result)
                        for action in result['actions']:
                            scene.step(action)
                            frames=scene.frames()
                            self.draw(scene,frames,len(trace),result['ms'])
                            write()
                            if scene.success:break
                    write(20)
                    pg.image.save(self.s,str(ROOT/f'video-{task}.png'))
                    summary=dict(task=scene.prompt,initial_index=idx,seed=scene.seed,steps=scene.step_count,
                                 success=scene.success,calls=len(trace),peak_allocated=max(x['peak'] for x in trace))
                    print(summary,flush=True)
                    report.append(summary)
                    (ROOT/f'trace-{task}.json').write_text(json.dumps(trace))
                finally:scene.close()
        finally:
            writer.close()
            model.close()
            pg.quit()
            (ROOT/'report.json').write_text(json.dumps(report,indent=2))

if __name__=='__main__':
    if '--video' in sys.argv:Panel(True).video_export()
    else:Panel().run()

