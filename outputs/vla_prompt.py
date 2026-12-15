"""Native Windows text entry for the offline Panda simulation."""
import re
import sys
from functools import lru_cache
from vla_sim import ROOT,TASKS

sys.path.insert(0,str(ROOT/'lang'))
from tokenizers import Tokenizer

ENGLISH=[name.replace('_',' ') for name,_ in TASKS]
ZH={label:english for (_,label),english in zip(TASKS,ENGLISH)}
ZH.update({
    '把碗放到盘子上':ENGLISH[1], '把黑碗放在盘子上':ENGLISH[1],
    '把奶酪放到碗里':ENGLISH[0], '把奶酪放进碗里':ENGLISH[0],
    '把奶酪放进黑碗':ENGLISH[0], '把奶酪放进碗中':ENGLISH[0],
    '打开中间的抽屉':ENGLISH[3], '打开中间抽屉':ENGLISH[3],
    '把碗放到炉灶上':ENGLISH[5], '把碗放到柜顶':ENGLISH[6],
    '把酒瓶放到柜顶':ENGLISH[8], '把酒瓶放在酒架上':ENGLISH[7],
    '打开炉子':ENGLISH[9], '打开灶台':ENGLISH[9]
})

def cn(text):
    return bool(re.search(r'[\u3400-\u9fff]',text))

def score_id(text):
    # Only enable a success test for a complete, unambiguous benchmark instruction.
    clean=' '.join(text.lower().split()).rstrip('.!').strip()
    return ENGLISH.index(clean) if clean in ENGLISH else None

@lru_cache(maxsize=1)
def tokenizer():
    t=Tokenizer.from_file(str(ROOT/'vlm/tokenizer.json'))
    t.no_padding()
    t.no_truncation()
    return t

def length(text):
    return len(tokenizer().encode(text.rstrip()+'\n').ids)

@lru_cache(maxsize=1)
def translator():
    import ctranslate2 as ct
    import sentencepiece as sp
    folder=ROOT/'zh'
    src=sp.SentencePieceProcessor(model_file=str(folder/'source.spm'))
    tgt=sp.SentencePieceProcessor(model_file=str(folder/'target.spm'))
    model=ct.Translator(str(folder),device='cpu',compute_type='int8',intra_threads=2)
    return src,tgt,model

def translate(text):
    text=text.strip()
    if not cn(text):return text
    key=text.rstrip('。！!').strip()
    if key in ZH:return ZH[key]
    src,tgt,model=translator()
    result=model.translate_batch([src.encode(text,out_type=str)+['</s>']],
                                 beam_size=4,max_decoding_length=80)
    return tgt.decode(result[0].hypotheses[0]).strip().lower().rstrip('.')

def request():
    import tkinter as tk
    bg,box,fg,muted,green='#121e2b','#223548','#f6faff','#b3c7d9','#52e4c6'
    root=tk.Tk()
    root.title('SmolVLA   /   输入指令')
    root.configure(bg=bg,padx=24,pady=21)
    root.resizable(False,False)
    root.attributes('-topmost',True)
    root.option_add('*Font',('Microsoft YaHei UI',11))
    result=None
    source=tk.StringVar(root)
    prompt=tk.StringVar(root)
    message=tk.StringVar(root)
    after_id=None

    def caption(text,top=0,color=fg,size=11):
        tk.Label(root,text=text,bg=bg,fg=color,font=('Microsoft YaHei UI',size,'bold'),
                 anchor='w').pack(fill='x',pady=(top,6))
    def field(var):
        e=tk.Entry(root,textvariable=var,bg=box,fg=fg,insertbackground=fg,
                   highlightthickness=1,highlightbackground='#395169',highlightcolor=green,
                   relief='flat',width=56,selectbackground='#246a79')
        e.pack(ipady=9,fill='x')
        return e
    caption('想让 Panda 做什么？',size=15)
    caption('输入中文或英文，尽量一次只说一个动作。',color=muted,size=10)
    entry=field(source)
    caption('发给模型的英文指令  ·  可修改',14)
    english=field(prompt)
    hint=tk.Label(root,textvariable=message,bg=bg,fg=muted,anchor='w',font=('Microsoft YaHei UI',10))
    hint.pack(fill='x',pady=(6,12))
    caption('桌面上有黑碗、盘子、奶酪、酒瓶、酒架、抽屉和炉灶。',color=muted,size=10)
    choices=tk.Frame(root,bg=bg)
    choices.pack(fill='x')
    def button(row,title,fn,main=False):
        return tk.Button(row,text=title,command=fn,relief='flat',cursor='hand2',
                         bg=green if main else box,fg=bg if main else fg,
                         activebackground='#88dece',activeforeground=bg,
                         font=('Microsoft YaHei UI',10),padx=11,pady=6)
    for sample in ['把碗放到盘子上','把盘子向左推一点','拿起酒瓶']:
        button(choices,sample,lambda x=sample:source.set(x)).pack(side='left',padx=(0,8))
    footer=tk.Frame(root,bg=bg)
    footer.pack(fill='x',pady=(22,0))

    def valid():
        s=prompt.get().strip()
        return bool(s) and not cn(s) and length(s)<=48

    def refresh(*args):
        s=prompt.get().strip()
        ok=valid()
        for b in (run,reset):b.configure(state='normal' if ok else 'disabled')
        if not s:
            message.set('英文直接输入，中文在本机翻译。请先核对译文。')
        elif not ok:
            message.set('请用英文，控制在 48 个词元以内。当前共 '+str(length(s))+' 个词元。')
        elif score_id(s) is None:
            message.set('自由指令  ·  无自动评分，可随时暂停，最多运行 300 步。')
        else:
            message.set('可自动评分  ·  '+TASKS[score_id(s)][1])
        hint.configure(fg=green if ok else muted)

    def update():
        nonlocal after_id
        after_id=None
        try:prompt.set(translate(source.get()))
        except Exception:
            prompt.set('')
            message.set('本机翻译不可用，请在第二栏直接填写英文。')

    def changed(*args):
        nonlocal after_id
        if after_id is not None:root.after_cancel(after_id)
        after_id=None
        prompt.set('')
        if cn(source.get()):
            if len(source.get())>160:
                message.set('指令过长，请缩短后再试。')
                return
            message.set('正在本机翻译…')
            after_id=root.after(350,update)
        else:update()

    def accept(restart):
        nonlocal result
        if not valid():return
        result=(prompt.get().strip(),restart)
        root.destroy()

    button(footer,'取消',root.destroy).pack(side='left')
    run=button(footer,'从当前状态执行',lambda:accept(False),True)
    run.pack(side='right')
    reset=button(footer,'复位后执行',lambda:accept(True))
    reset.pack(side='right',padx=10)
    prompt.trace_add('write',refresh)
    source.trace_add('write',changed)
    refresh()
    root.bind('<Escape>',lambda e:root.destroy())
    english.bind('<Return>',lambda e:accept(False))
    root.update_idletasks()
    root.geometry('+%d+%d'%((root.winfo_screenwidth()-root.winfo_width())//2,
                            (root.winfo_screenheight()-root.winfo_height())//2))
    entry.focus_force()
    root.mainloop()
    return result

