"""Passive readout of live MuJoCo state. Times are relative to the current plan."""
import csv
import math
import tkinter as tk
from tkinter import filedialog,messagebox
from datetime import datetime

BG='#101923'
SIDE='#192837'
CARD='#24394a'
SUB='#b1c5d7'
FG='#f5f9fc'
TEAL='#55e2c4'
AMBER='#ffb378'
FONT='Microsoft YaHei UI'
def small(parent,text,command):
    return tk.Button(parent,text=text,command=command,relief='flat',bd=0,padx=8,pady=3,
                     font=(FONT,-13,'bold'),cursor='hand2',bg=CARD,fg=FG,
                     disabledforeground='#69849a',activebackground=TEAL,activeforeground=BG)

class Process:
    def __init__(self,app,left,side):
        self.app=app
        self.scale=1.
        self.board=tk.Canvas(left,bg=SIDE,bd=0,highlightthickness=0,height=103)
        self.board.pack(side='bottom',fill='x')
        self.board.bind('<Configure>',lambda e:self.draw())
        bar=tk.Frame(left,bg=BG)
        bar.pack(side='bottom',fill='x',pady=6)
        self.clock=tk.Label(bar,text='仿真   0.00 s',bg=BG,fg=TEAL,font=(FONT,-14,'bold'))
        self.clock.pack(side='left')
        self.ctrl=tk.Label(bar,text='待命',bg=BG,fg=SUB,font=(FONT,-14))
        self.ctrl.pack(side='left',padx=9)
        self.one=small(bar,'单步',lambda:app.execute(single=True))
        self.one.pack(side='right',padx=(6,8))
        self.speeds={}
        for factor in (1.,.5,.25):
            b=small(bar,f'{factor:g}×',lambda f=factor:self.speed(f))
            b.pack(side='right',padx=2)
            self.speeds[factor]=b
        self.speed(1.)
        header=tk.Frame(side,bg=SIDE)
        header.pack(fill='x',padx=17,pady=(8,6))
        self.title=tk.Label(header,text='控制过程',font=(FONT,-17,'bold'),fg=FG,bg=SIDE)
        self.title.pack(side='left')
        self.save=small(header,'导出 CSV',self.export)
        self.save.pack(side='right')
        from panda_program import ProgramView
        self.program=ProgramView(app,bar,header)
        pane=tk.Frame(side,bg=SIDE)
        pane.pack(fill='both',expand=True,padx=(17,10),pady=(0,8))
        self.log=tk.Listbox(pane,bg=SIDE,fg=SUB,bd=0,highlightthickness=0,activestyle='none',
                            selectbackground=CARD,selectforeground=FG,exportselection=False,
                            font=(FONT,-14),height=2,width=1)
        sc=tk.Scrollbar(pane,command=self.log.yview,width=11,bd=0)
        self.log.configure(yscrollcommand=sc.set)
        sc.pack(side='right',fill='y')
        self.log.pack(side='left',expand=True,fill='both')
        self.reset()
    def speed(self,value):
        self.scale=value
        for f,b in self.speeds.items():
            b.configure(bg=TEAL if f==value else CARD,fg=BG if f==value else FG)
    def reset(self):
        self.rows=[]
        self.start=None
        self.elapsed=0.
        self.current=None
        self.clock.configure(text='仿真   0.00 s')
        self.ctrl.configure(text='待命')
        self.log.delete(0,'end')
        for text in ('点击「元操作」核对模型翻译与动作','逐项执行一个动作，单步推进 0.05 秒','', '可以连续试试','把奶酪放在盘子上，酒瓶放在炉灶上','把酒瓶和奶酪互换位置','腾空盘子，别动奶酪','把奶酪收进任意能关上的抽屉'):
            self.log.insert('end',text)
        self.board.delete('all')
    def begin(self):
        self.reset()
        self.log.delete(0,'end')
        v=self.app.v
        self.start=float(v.a.data.time)
        v.on_stage=self.stage
    def refresh(self):
        m=self.app.mode
        self.title.configure(text='上次控制过程' if self.rows and m in ('think','plan','ready','idle') else '控制过程')
        self.one.configure(state='normal' if m in ('plan','paused') else 'disabled')
        self.save.configure(state='normal' if self.rows and m not in ('run','load','think') else 'disabled')
        if m!='run':
            self.ctrl.configure(text={'paused':'已暂停','halt':'已停止','done':'已完成','plan':'待执行',
                                      'idle':'待命','error':'异常','think':'规划中'}.get(m,'待命'))
    def event(self,text,color=SUB):
        if self.start is None:return
        self.elapsed=float(self.app.v.a.data.time)-self.start
        self.log.insert('end',f'{self.elapsed:5.2f} s    {text}')
        self.log.itemconfigure('end',fg=color)
        self.log.see('end')
    def stage(self,text):
        self.event(text,FG)
    def finish(self,text,ok=False):
        self.event(text,TEAL if ok else AMBER)
        if ok and self.app.v.held:self.event('可继续指定放置位置或放回原位')
        self.app.v.on_stage=None
    def sample(self):
        v=self.app.v
        d=v.a.data
        pos=tuple(float(x)*1000 for x in v.tip())
        joints=tuple(math.degrees(float(x)) for x in d.qpos[:7])
        width=1000*float(v.a.width(0))
        gap=math.dist(pos,tuple(1000*x for x in v.setpoint)) if v.setpoint is not None else None
        self.current=(pos,width,joints,gap)
        if self.start is not None and self.app.mode=='run':
            self.elapsed=float(d.time)-self.start
            self.clock.configure(text=f'仿真   {self.elapsed:.2f} s')
            self.ctrl.configure(text=v.controller)
            self.rows.append((round(self.elapsed,5),self.app.idx+1,' '.join(self.app.plan[self.app.idx]),
                              getattr(v,'primitive','')+' · '+v.note,v.controller,*pos,width,*joints,gap,v.held or ''))
        self.draw()
    def draw(self):
        c=self.board
        c.delete('all')
        w=c.winfo_width()
        if not self.current or w<100:return
        pos,width,joints,gap=self.current
        def text(x,y,t,color=FG,size=14,bold=False):
            c.create_text(x,y,text=t,anchor='w',fill=color,font=(FONT,-size,'bold' if bold else 'normal'))
        text(12,18,'末端 XYZ',SUB,13)
        text(82,18,'   '.join(f'{a:.0f}' for a in pos)+' mm',FG,14,True)
        text(w*.49,18,'夹爪',SUB,13)
        text(w*.49+36,18,f'{width:.1f} mm',TEAL,14,True)
        text(w-136,18,'距轨迹点',SUB,13)
        text(w-74,18,'—' if gap is None else f'{gap:.0f} mm',FG,14,True)
        c.create_line(12,36,w-12,36,fill='#31495b')
        j=self.app.v.joints
        for i,a in enumerate(joints):
            x=12+i*(w-12)/7
            span=(w-12)/7-13
            low,high=map(math.degrees,(j.lower[i],j.upper[i]))
            percent=max(0,min(1,(a-low)/(high-low)))
            text(x,52,f'J{i+1}',SUB,12,True)
            text(x,72,f'{a:.1f}°',FG,14,True)
            c.create_line(x,90,x+span,90,width=4,fill='#375265')
            mark=x+span*percent
            c.create_line(x,90,mark,90,width=4,fill=TEAL)
            c.create_oval(mark-3,87,mark+3,93,fill=TEAL,outline='')
    def export(self):
        if not self.rows:return
        path=filedialog.asksaveasfilename(parent=self.app.w,title='导出本次控制数据',defaultextension='.csv',
                 initialfile=datetime.now().strftime('Panda-%Y%m%d-%H%M%S.csv'),filetypes=[('CSV','*.csv')])
        if not path:return
        try:
            with open(path,'w',encoding='utf-8-sig',newline='') as f:
                out=csv.writer(f)
                out.writerow(['仿真时间_s','步骤','动作','阶段','控制方式','X_mm','Y_mm','Z_mm','夹爪开度_mm',
                              *[f'J{i}_deg' for i in range(1,8)],'距轨迹点_mm','已确认夹持'])
                out.writerows(self.rows)
        except OSError as e:messagebox.showerror('保存失败',str(e),parent=self.app.w)
