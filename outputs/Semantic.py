"""Desktop interface for offline, free-form Panda simulation."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import time,traceback
from panda_process import Process
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from PIL import Image,ImageTk
from semantic_plan import Planner,build_plan,describe,state,ROOT,BASE,NAMES,Route

BG='#101923'
SIDE='#192837'
CARD='#24394a'
SUB='#b1c5d7'
FG='#f5f9fc'
TEAL='#55e2c4'
AMBER='#ffb378'
FONT='Microsoft YaHei UI'
DEMO='绕瓶避障演示'
LAYOUTS=[('标准',1),('旋转 37°',1),('布局 13',12),('布局 30',29)]
def new_scene(layout):
    from vla_sim import Scene
    scene=Scene(0,LAYOUTS[layout][1])
    if layout==1:
        import mujoco as mj
        import numpy as np
        from scipy.spatial.transform import Rotation as R
        m,d=scene.a.model,scene.a.data
        addr=m.jnt_qposadr[m.joint('cream_cheese_1_joint0').id]
        # Initial conditions only. All subsequent movement uses physics.
        d.qpos[addr:addr+2]+=[.018,.023]
        d.qpos[addr+3:addr+7]=np.roll(R.from_euler('z',37,degrees=True).as_quat(),1)
        mj.mj_forward(m,d)
        for _ in range(10):scene.step(np.r_[np.zeros(6),-1.])
    return scene
def font(n,b=False):return (FONT,-n,'bold' if b else 'normal')
def frame(parent,bg=BG,**kwargs):return tk.Frame(parent,bg=bg,**kwargs)
def label(parent,t='',n=16,c=FG,b=False,**kwargs):
    return tk.Label(parent,text=t,font=font(n,b),fg=c,bg=parent['bg'],anchor='w',bd=0,**kwargs)
def btn(parent,t,cb,accent=False):
    return tk.Button(parent,text=t,command=cb,bg=TEAL if accent else CARD,fg=BG if accent else FG,activebackground='#88f5d8' if accent else '#36516a',activeforeground=BG if accent else FG,disabledforeground='#678296',relief='flat',bd=0,font=font(16,True),cursor='hand2',padx=14,pady=10)
class App:
    def __init__(self,w):
        self.w=w
        w.title('Panda 语义控制   /   Qwen3.5-9B  ·  LIBERO')
        w.iconbitmap(str(BASE.parent/'outputs/Panda.ico'))
        w.configure(bg=BG)
        width=min(w.winfo_screenwidth()-28,1320)
        height=min(w.winfo_screenheight()-90,918)
        w.geometry(f'{width}x{height}+{(w.winfo_screenwidth()-width)//2}+{max(0,(w.winfo_screenheight()-height)//2-24)}')
        w.minsize(min(width,920),min(height,660))
        self.pool=ThreadPoolExecutor(1)
        self.s=self.model=self.future=self.img=self.v=None
        self.layout=0
        self.bases=(0,0)
        self.plan=[]
        self.mode='load'
        self.msg='正在加载本地 9B 模型和仿真…'
        self.idx=-1
        self.steps=None
        self.cost=''
        top=frame(w)
        top.pack(fill='x',padx=22,pady=(14,13))
        label(top,'PANDA',26,TEAL,True).pack(side='left')
        label(top,'  /   语义控制',21,FG,True).pack(side='left')
        label(top,'LIBERO   ·   自主任务规划',16,SUB).pack(side='left',padx=24)
        self.device=label(top,'Qwen3.5  9B    ·    本机加载中',15,TEAL,True)
        self.device.pack(side='right')
        lower=frame(w)
        lower.pack(side='bottom',fill='x',padx=20,pady=(12,16))
        toolbar=frame(lower)
        toolbar.pack(fill='x',pady=(0,8))
        self.demo=btn(toolbar,'绕瓶演示',self.demo_preview)
        self.layout_btn=btn(toolbar,'换布局并复位',self.next_layout)
        for b in (self.layout_btn,self.demo):
            b.configure(pady=4,padx=10,font=font(14,True))
            b.pack(side='right',padx=(8,0))
        self.samples=tk.Menubutton(toolbar,text='任务示例 ▾',bg=CARD,fg=FG,activebackground=TEAL,activeforeground=BG,
                                   font=font(14,True),relief='flat',cursor='hand2',padx=10,pady=4)
        self.samples.pack(side='right',padx=(8,0))
        menu=tk.Menu(self.samples,tearoff=False,bg=SIDE,fg=FG,font=font(15),activebackground=TEAL,activeforeground=BG)
        self.samples.configure(menu=menu)
        for example in ('拿起酒瓶，在盘子上方停两秒再放下，检查是否放稳','打开炉灶，等待一秒，再关闭炉灶',
                        '移到奶酪上方，顺时针转30度，再回到待命位置','把盘子推到炉灶前','把酒瓶放上酒架','把奶酪向左挪五厘米','把奶酪放在盘子上，酒瓶放在炉灶上','把酒瓶和奶酪互换位置','腾空盘子，别动奶酪',
                        '把奶酪收进任意能关上的抽屉','将瓶子放在柜子第一层','把酒瓶移到第二层','把酒瓶取出放回桌面'):
            menu.add_command(label=example,command=lambda t=example:self.example(t))
        self.hint=label(toolbar,'输入中文或英文，按回车预览',14,SUB)
        self.hint.pack(side='left',fill='x',expand=True)
        line=frame(lower,CARD)
        line.pack(fill='x')
        self.request=tk.StringVar(value='拿起酒瓶，在盘子上方停两秒再放下，检查是否放稳')
        self.entry=tk.Entry(line,textvariable=self.request,font=font(19),bg=CARD,fg=FG,insertbackground=FG,relief='flat',selectbackground='#287764')
        self.entry.pack(side='left',fill='x',expand=True,padx=15,ipady=10)
        self.entry.bind('<Return>',lambda e:self.preview())
        self.request.trace_add('write',self.changed)
        self.generate=btn(line,'生成计划',self.preview,True)
        self.generate.pack(side='right',fill='y')
        mid=frame(w)
        mid.pack(fill='both',expand=True,padx=20)
        side=frame(mid,SIDE,width=332)
        side.pack(side='right',fill='y')
        side.pack_propagate(False)
        left=frame(mid)
        left.pack(side='left',fill='both',expand=True)
        self.view=tk.Canvas(left,bg='#0b121a',bd=0,highlightthickness=0)
        self.view.bind('<Configure>',lambda e:self.paint())
        row=frame(side,SIDE)
        row.pack(fill='x',padx=18,pady=(17,12))
        label(row,'执行计划',20,FG,True).pack(side='left')
        self.ms=label(row,'最多 8 步',14,SUB)
        self.ms.pack(side='right')
        self.summary=label(side,'',13,SUB,wraplength=294,justify='left')
        self.summary.pack(fill='x',padx=18,pady=(0,5))
        self.tasks=frame(side,SIDE)
        self.tasks.pack(fill='x')
        self.actions=[]
        for i in range(8):
            l=label(self.tasks,'',15,FG,True)
            self.actions.append(l)
        controls=frame(side,SIDE)
        controls.pack(side='bottom',fill='x',padx=17,pady=(0,16))
        self.status=label(controls,'',16,TEAL,True,wraplength=290,justify='left')
        self.status.pack(fill='x',pady=(0,10))
        row=frame(controls,SIDE)
        row.pack(side='bottom',fill='x')
        self.reset=btn(row,'复位',self.restart)
        self.reset.pack(side='right')
        self.stop=btn(row,'停止',self.cancel)
        self.stop.pack(side='right',padx=8)
        self.run=btn(row,'执行',self.execute,True)
        self.run.pack(side='left',expand=True,fill='x')
        self.gaps=label(controls,'',14,SUB)
        self.gaps.pack(fill='x',pady=(0,12))
        self.process=Process(self,left,side)
        self.view.pack(fill='both',expand=True)
        self.refresh()
        w.protocol('WM_DELETE_WINDOW',self.quit)
        w.bind('<Escape>',lambda e:self.cancel())
        w.after(130,self.start)
    def changed(self,*a):
        if self.mode in ('ready','plan','done','idle'):
            self.mode='idle'
            self.idx=-1
            self.cost=''
            self.plan=[]
            self.msg='按回车生成新计划'
            self.refresh()
    def refresh(self):
        m=self.mode
        def enabled(widget,ok):widget.configure(state='normal' if ok else 'disabled')
        editing=m in ('ready','plan','done','idle')
        enabled(self.entry,editing)
        enabled(self.generate,editing)
        enabled(self.samples,editing)
        enabled(self.demo,editing and self.v is not None and not self.v.held)
        enabled(self.layout_btn,editing or m in ("halt","paused"))
        enabled(self.reset,editing or m in ('halt','paused'))
        enabled(self.stop,m in ('run','paused'))
        enabled(self.run,m in ('plan','run','paused'))
        self.run.configure(text={'run':'暂停','paused':'继续'}.get(m,'执行'),bg=TEAL if m in ('run','paused','plan') else CARD)
        self.ms.configure(text=self.cost or '最多 8 步')
        if isinstance(self.plan,Route):
            info=f'已搜索 {self.plan.expanded} 个状态   ·   {len(self.plan)} 步'
            if self.plan.fixed:info+='   ·   不动'+ '、'.join(NAMES[k] for k in sorted(self.plan.fixed))
            if self.plan.attempts:info+='   ·   已重规划'
        else:info=f'{len(self.plan)} 步' if self.plan else '按当前场景规划动作'
        if self.plan:info+=f'   ·   {len(self.process.program.rows)} 项元操作'
        self.summary.configure(text=info)
        for i,l in enumerate(self.actions):
            txt=f'{i+1:02}   '+describe(self.plan[i]) if i<len(self.plan) else ''
            if txt:
                if isinstance(self.plan,Route) and self.plan.reasons[i].startswith('腾出'):
                    txt+='  ·  '+self.plan.reasons[i]
                l.pack(fill='x',padx=18,pady=1)
                l.configure(text=txt,fg=(AMBER if m=='halt' and i==self.idx else TEAL if i<=self.idx else FG))
            else:l.pack_forget()
        self.process.refresh()
        self.process.program.refresh()
        self.status.configure(text=self.msg,fg=AMBER if m in ('halt','error','paused','idle') else TEAL)
    def paint(self):
        v=self.view
        w,h=v.winfo_width(),v.winfo_height()
        v.delete('all')
        if self.img is None:
            v.create_text(w//2,h//2,text=self.msg,fill=SUB,font=font(18))
            return
        x=min(w/800,h/600)
        self.photo=ImageTk.PhotoImage(self.img.resize((max(1,int(800*x)),max(1,int(600*x))),Image.Resampling.BILINEAR))
        v.create_image(w//2,h//2,image=self.photo)
    def render(self):
        self.img=Image.fromarray(self.s.overview())
        self.paint()
        gaps=[max(0,round(1000*self.v.extension(k))) for k in ('top','middle','bottom')]
        summary='抽屉开度    上 {}    中 {}    下 {}  mm'.format(*gaps)
        if self.v.held:
            k=self.v.held
            dz=round((self.v.pos(k)[2]-self.v.origin[2])*1000)
            summary=f'夹持{NAMES[k]}    ·    实际抬高 {dz} mm'
        self.gaps.configure(text=summary)
        j=self.v.joints
        stats=f'{LAYOUTS[self.layout][0]}   ·   碰撞检查 {j.checks-self.bases[0]} 次   ·   RRT 绕行 {j.detours-self.bases[1]} 次'
        if j.grasp is not None:
            stats+=f'   ·   候选 {j.generated} 个   ·   夹取角 {j.grasp.yaw:g}°'
        self.hint.configure(text=stats)
        self.process.sample()
    def start(self):
        self.future=self.pool.submit(Planner)
        try:
            from semantic_motion import Driver
            self.s=new_scene(self.layout)
            self.bases=(0,0)
            self.v=Driver(self.s)
            self.render()
            self.msg='正在加载 Qwen3.5-9B 和视觉组件…'
            self.refresh()
        except Exception as ex:return self.failure(ex)
        self.wait(True)
    def wait(self,boot=False):
        if not self.future.done():
            self.w.after(60,lambda:self.wait(boot))
            return
        try:
            r=self.future.result()
            if boot:
                self.model=r
                self.device.configure(text='Qwen3.5  9B    ·    '+r.ready['gpu'].replace('NVIDIA GeForce ','').replace(' Laptop GPU','')+'   /   本地')
                self.mode='ready'
                self.msg='就绪，先预览再执行'
                self.refresh()
                self.entry.focus_set()
                self.entry.selection_range(0,'end')
                self.preview()
                return
            self.cost=f"推理 {r['ms']} ms"
            self.plan=build_plan(r['plan'],self.request.get(),self.v)
            self.process.program.set(r['plan'])
            self.mode='plan'
            inside=any(c[:2]==['place','bottle'] and c[2] in ('top','middle','bottom') for c in self.plan)
            self.msg='酒瓶直立时高于抽屉，放入后需保持打开' if inside else '核对动作和顺序后点击执行'
        except ValueError as ex:
            self.mode='idle'
            self.msg=str(ex)
        except Exception as ex:return self.failure(ex)
        self.refresh()
    def example(self,text):
        self.request.set(text)
        self.preview()
    def demo_preview(self):
        self.request.set(DEMO)
        self.preview()
    def next_layout(self):
        self.layout=(self.layout+1)%len(LAYOUTS)
        if self.layout==1:self.request.set('把奶酪放到盘子上')
        self.restart()
    def preview(self):
        if self.mode not in ('ready','plan','done','idle'):return
        t=self.request.get().strip()
        self.idx=-1
        self.plan=[]
        self.cost=''
        if t==DEMO:
            self.plan=[['bypass']]
            self.process.program.set('BYPASS')
            self.mode='plan'
            self.msg='点击执行，让空爪绕过酒瓶'
            self.cost='本地规划演示'
            self.refresh()
            return
        if not 1<=len(t)<=160:
            self.mode='idle'
            self.msg='请输入 1 至 160 个字符'
            self.refresh()
            return
        self.mode='think'
        self.msg='正在读取画面并规划…'
        self.refresh()
        self.future=self.pool.submit(self.model.plan,t,state(self.v),self.s.frames()[0].tobytes())
        self.wait()
    def sequence(self):
        for i,cmd in enumerate(self.plan):
            self.idx=i
            self.process.event(f'第 {i+1} 步   '+describe(cmd),TEAL)
            self.msg='正在执行  '+describe(cmd)
            self.refresh()
            yield from self.v.operate(cmd)
            if isinstance(self.plan,Route):
                self.plan.verify(self.v,i)
                if i in self.plan.checkpoints:self.process.event('场景反馈与目标一致',TEAL)
            self.process.event(f'第 {i+1} 步完成',TEAL)
    def execute(self,single=False,atom=False):
        if self.mode=='run':
            self.w.after_cancel(self.timer)
            self.mode='paused'
            self.msg='仿真已暂停'
            self.refresh()
            return
        if self.mode not in ('paused','plan'):return
        if self.mode=='plan':
            j=self.v.joints
            self.bases=(j.checks,j.detours)
            if not self.v.held:j.grasp=None
            self.process.begin()
            self.steps=self.sequence()
        self.v.pause_ops=atom
        self.v.on_op=self.process.program.on_op
        self.mode='run'
        self.refresh()
        self.tick(single)
    def tick(self,single=False):
        if self.mode!='run':return
        t=time.perf_counter()
        from semantic_motion import MotionError,Blocked
        try:
            before=float(self.v.a.data.time)
            from panda_ops import BOUNDARY
            event=next(self.steps)
            if event is BOUNDARY:
                if self.process.program.current+1==len(self.process.program.rows):
                    next(self.steps)
                else:
                    self.mode='paused'
                    self.msg='元操作完成   ·   '+self.v.primitive
                    self.refresh()
                    self.render()
                    return
            self.status.configure(text=f'第 {self.idx+1} 步   ·   '+self.v.note)
            self.render()
            if single:
                self.mode='paused'
                self.msg=f'单步暂停   ·   '+self.v.note
                self.refresh()
            else:
                dt=float(self.v.a.data.time)-before
                delay=max(1,round(1000*(dt/self.process.scale-(time.perf_counter()-t))))
                self.timer=self.w.after(delay,self.tick)
        except StopIteration:
            self.process.finish('本次计划已完成',True)
            self.mode='done'
            self.msg='已拿稳，可直接说放到哪里' if self.v.held else (self.v.result or '计划已完成，可继续输入')
            if isinstance(self.plan,Route) and not self.v.held and len(self.plan)>1:
                self.msg='已验证全部目标，可继续输入'
            self.refresh()
            self.render()
        except Blocked as ex:
            self.process.finish(f'第 {self.idx+1} 步受阻',False)
            alt=self.plan.retry(self.v,self.idx) if isinstance(self.plan,Route) else None
            self.mode='plan' if alt else 'idle'
            self.idx=-1
            self.steps=None
            self.plan=alt or []
            if alt:self.process.program.set(self.process.program.raw)
            self.msg=str(ex)+('。已找到替代方案，核对后执行' if alt else '')
            self.refresh()
            self.render()
        except MotionError as ex:
            self.process.finish(f'第 {self.idx+1} 步失败',False)
            self.mode='halt'
            self.msg=str(ex).replace('，请重试或复位','')+'。请复位。'
            self.refresh()
        except Exception as ex:self.failure(ex)
    def cancel(self):
        if self.mode in ('run','paused'):
            if self.mode=='run':self.w.after_cancel(self.timer)
            self.process.finish('用户停止')
            self.mode='halt'
            self.steps=None
            self.msg='已停止，请复位后重新规划'
            self.refresh()
    def restart(self):
        from semantic_motion import Driver
        self.mode='load'
        self.process.reset()
        self.msg='正在复位…'
        self.cost=''
        self.plan=[]
        self.idx=-1
        self.steps=None
        self.refresh()
        self.w.update_idletasks()
        try:
            self.s.close()
            self.s=self.v=None
            import gc
            gc.collect()
            self.s=new_scene(self.layout)
            self.bases=(0,0)
            self.v=Driver(self.s)
            self.render()
            self.mode='ready'
            self.preview()
        except Exception as ex:self.failure(ex)
    def failure(self,ex):
        self.mode='error'
        self.msg='加载或运行失败，请查看 work/semantic/app.log'
        (ROOT/'app.log').write_text(traceback.format_exc(),encoding='utf8')
        self.refresh()
        self.paint()
    def quit(self):
        self.mode='quit'
        self.w.withdraw()
        if self.s:self.s.close()
        if self.model:self.model.close()
        elif self.future:
            try:self.future.result().close()
            except Exception:pass
        self.pool.shutdown(wait=True)
        self.w.destroy()
if __name__=='__main__':
    root=tk.Tk()
    app=App(root)
    root.mainloop()
