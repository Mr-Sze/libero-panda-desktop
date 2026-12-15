import gc,json,traceback,sys
sys.path.insert(0,'../work/semantic/ops-v7')
from pathlib import Path
from semantic_plan import build_plan,Route
from semantic_motion import Driver
from panda_ops import preview
from vla_sim import Scene
rows=json.loads(Path('../work/semantic/ops-v7/final.json').read_text(encoding='utf8'))
out=Path('Panda-Goal-tests.json')
selection=globals().get('selection',range(10))
report=[] if len(selection)==10 else json.loads(out.read_text(encoding='utf8'))['results']
for idx in selection:
    row=rows[idx]
    s=Scene(idx,1)
    record=dict(task=idx,scene_index=1,goal=s.prompt,instruction=row['text'],model_output=row['raw'],cycles=0,passed=False)
    print('BEGIN',idx,s.prompt, row['text'],s.goals)
    try:
        v=Driver(s)
        plan=build_plan(row['raw'],row['text'],v)
        record['steps']=plan
        record['operations']=ops=[]
        v.on_op=lambda i,name:ops.append(name)
        expected=[name for i,name in preview(plan,v.held)]
        for i,c in enumerate(plan):
            for _ in v.operate(c):record['cycles']+=1
            if isinstance(plan,Route):plan.verify(v,i)
        record['matches_preview']=expected==ops
        record['passed']=bool(s.check())
        print('END',idx,record['passed'],record['cycles'],record['matches_preview'])
    except Exception as exc:
        traceback.print_exc()
        record['error']=str(exc)
    finally:
        s.close()
        del v,s
        gc.collect()
        if idx<len(report):report[idx]=record
        else:report.append(record)
        out.write_text(json.dumps(dict(source='Recorded Qwen3.5-9B instructions replayed with fresh LIBERO Goal scenes and original goal predicates',results=report),ensure_ascii=False,indent=2),encoding='utf8')
