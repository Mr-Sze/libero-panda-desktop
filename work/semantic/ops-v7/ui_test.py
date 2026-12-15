"""Headless integration test of GUI callbacks and real LIBERO control. Run from outputs via stdin."""
import sys, csv
sys.path.insert(0,'../work/semantic/ops-v7')
import Semantic as ui
from semantic_motion import Driver
from unittest.mock import patch
from pathlib import Path
w=ui.tk.Tk()
w.withdraw()
folder=Path('../work/semantic/ops-v7')
class Model:
    def plan(self,*a):return dict(ms=0,plan='PLACE bottle top')
    def close(self):pass
app=ui.App(w)
app.model=Model()
app.s=ui.new_scene(0)
app.v=Driver(app.s)
app.render()
app.mode='ready'
def prepare(text,raw):
    app.request.set(text)
    app.plan=ui.build_plan(raw,text,app.v)
    app.process.program.set(raw)
    app.mode='plan'
    app.refresh()
def drain():
    while app.mode=='run':
        w.after_cancel(app.timer)
        app.tick()
    print(app.mode,app.msg,app.s.step_count)
    assert app.mode in ('paused','done')
try:
    raw='PICK bottle\nCARRY bottle plate\nWAIT 2\nSETDOWN bottle plate\nCHECK bottle plate'
    prepare('拿起酒瓶，在盘子上方停两秒再放下，检查是否放稳',raw)
    proc=app.process
    proc.program.show()
    proc.program.window.withdraw()
    folder=Path('../work/semantic/ops-v7')
    with patch('panda_program.filedialog.asksaveasfilename',return_value=str(folder/'example.json')):proc.program.export()
    print('expanded',proc.program.rows)
    app.execute(single=True)
    assert app.mode=='paused' and app.s.step_count==1
    app.execute(atom=True)
    drain()
    assert app.mode=='paused' and app.v.primitive=='APPROACH'
    while app.mode=='paused':
        app.execute(atom=True)
        drain()
    assert app.v.ws.resting_on('bottle')=='plate'
    assert app.s.step_count==len(proc.rows)
    print('PASS UI atom',len(proc.rows))
    app.request.set('新任务')
    assert not proc.program.rows and str(proc.program.save['state'])=='disabled'
    assert not proc.program.ops.size()
    print('PASS cleared')
    app.restart()
    prepare('把盘子推到炉灶前','PUSH plate')
    print(app.plan)
    app.execute()
    drain()
    assert app.v.a.env._eval_predicate(['on','plate_1','main_table_stove_front_region'])
    print('PASS plate')
finally:app.quit()
