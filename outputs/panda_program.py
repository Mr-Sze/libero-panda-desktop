"""Translate view and operation-level stepping for the desktop simulator."""
import json
import tkinter as tk
from tkinter import filedialog,messagebox
from panda_process import small,BG,SIDE,FG,SUB,TEAL,CARD,FONT

class ProgramView:
    def __init__(self,app,bar,header):
        self.app=app
        self.window=None
        self.current=-1
        self.rows=[]
        self.raw=''
        self.view=small(header,'元操作',self.show)
        self.view.pack(side='right',padx=6)
        self.step=small(bar,'逐项执行',lambda:app.execute(atom=True))
        self.step.pack(side='right',padx=2)
    def set(self,raw):
        from panda_ops import preview
        self.raw=raw
        self.current=-1
        self.rows=preview(self.app.plan,self.app.v.held)
        self.commands=[list(c) for c in self.app.plan]
        self.request=self.app.request.get()
        if self.window:self.fill()
    def refresh(self):
        if self.rows and not self.app.plan:
            self.current=-1
            self.rows=[]
            self.commands=[]
            self.request='等待新计划'
            self.raw=''
            if self.window:self.fill()
        self.view.configure(state='normal' if self.rows else 'disabled')
        self.step.configure(state='normal' if self.app.mode in ('plan','paused') else 'disabled')
        if self.window:self.update()
    def on_op(self,idx,op):
        for j,(i,name) in enumerate(self.rows):
            if i==self.app.idx and name==op and j>self.current:
                self.current=j
                break
        if self.window:self.update()
    def show(self):
        if self.window:
            self.window.lift()
            return
        w=self.window=tk.Toplevel(self.app.w)
        w.title('Panda   /   语言与元操作')
        w.configure(bg=BG)
        w.geometry('810x560')
        w.minsize(700,420)
        def close():
            w.destroy()
            self.window=None
        w.protocol('WM_DELETE_WINDOW',close)
        self.top=tk.Label(w,text='',font=(FONT,-18,'bold'),bg=BG,fg=FG,anchor='w',wraplength=670,justify='left')
        self.top.pack(fill='x',padx=18,pady=14)
        lower=tk.Frame(w,bg=BG)
        lower.pack(side='bottom',fill='x',padx=18,pady=12)
        self.save=small(lower,'导出 JSON',self.export)
        self.save.pack(side='right')
        self.step2=small(lower,'逐项执行',lambda:self.app.execute(atom=True))
        self.step2.pack(side='right',padx=10)
        self.info=tk.Label(lower,font=(FONT,-14),fg=TEAL,bg=BG)
        self.info.pack(side='left')
        left=tk.Frame(w,bg=SIDE,width=300)
        left.pack(side='left',fill='y',padx=(16,6))
        left.pack_propagate(False)
        right=tk.Frame(w,bg=SIDE)
        right.pack(fill='both',expand=True,padx=(6,16))
        for panel,title in ((left,'模型输出'),(right,'展开后的元操作')):
            tk.Label(panel,text=title,font=(FONT,-16,'bold'),bg=SIDE,fg=TEAL,anchor='w').pack(fill='x',padx=12,pady=10)
        self.source=tk.Text(left,bg=SIDE,fg=FG,bd=0,wrap='word',font=('Consolas',-15),spacing3=4,highlightthickness=0)
        self.source.pack(fill='both',expand=True,padx=12)
        self.ops=tk.Listbox(right,bg=SIDE,fg=FG,bd=0,font=(FONT,-14),selectbackground=CARD,
                            selectforeground=TEAL,activestyle='none',exportselection=False,highlightthickness=0)
        sc=tk.Scrollbar(right,width=12,command=self.ops.yview)
        self.ops.configure(yscrollcommand=sc.set)
        sc.pack(side='right',fill='y')
        self.ops.pack(fill='both',expand=True,padx=8)
        self.fill()
    def fill(self):
        from panda_ops import NAMES
        from semantic_plan import describe
        self.top.configure(text=self.request)
        self.source.configure(state='normal')
        self.source.delete('1.0','end')
        self.source.insert('end',self.raw)
        self.source.configure(state='disabled')
        self.ops.delete(0,'end')
        self.index=[]
        last=-1
        for j,(i,op) in enumerate(self.rows):
            if last!=i:
                self.ops.insert('end',f'第 {i+1} 步    '+describe(self.commands[i]))
                self.ops.itemconfigure('end',fg=TEAL)
                last=i
            self.index.append(self.ops.size())
            self.ops.insert('end',f'   {j+1:02}    {op}    ·    {NAMES[op]}')
        self.update()
    def update(self):
        m=self.app.mode
        self.step2.configure(state='normal' if m in ('plan','paused') else 'disabled')
        self.save.configure(state='disabled' if m=='run' or not self.rows else 'normal')
        j=self.current
        self.ops.selection_clear(0,'end')
        if 0<=j<len(self.index):
            self.ops.selection_set(self.index[j])
            self.ops.see(self.index[j])
        state={'plan':'待执行','paused':'暂停','run':'执行中','done':'完成','halt':'停止'}.get(m,'上次预览')
        self.info.configure(text=f'{state}    ·    元操作 {j+1} / {len(self.rows)}' if self.rows else '请先生成计划')
    def export(self):
        if not self.rows:return
        from panda_ops import NAMES
        path=filedialog.asksaveasfilename(parent=self.window,defaultextension='.json',
              initialfile='Panda-program.json',filetypes=[('JSON','*.json')])
        if not path:return
        data=dict(request=self.request,model_output=self.raw,plan=self.commands,
                  primitives=[dict(step=i+1,operation=op,label=NAMES[op]) for i,op in self.rows])
        try:
            with open(path,'w',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
        except OSError as e:messagebox.showerror('导出失败',str(e),parent=self.window)
