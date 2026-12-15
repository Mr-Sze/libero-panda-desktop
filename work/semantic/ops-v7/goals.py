import sys
sys.path.insert(0,'../work/semantic/ops-v7')
from semantic_motion import *
from vla_sim import Scene
import traceback,gc
def test(idx,seq):
 s=Scene(0,idx)
 v=Driver(s)
 try:
  for action in seq.split(','):
   steps=sum(1 for _ in v.operate(action.split()))
   print(idx,action,steps,v.result,v.ws.resting_on('bottle'),v.ws.resting_on('cheese'),v.ws.resting_on('bowl'))
 except Exception as e:
  print('FAIL',action,v.note,e,v.joints.last_hit,traceback.format_exc()[-240:])
 finally:s.close()
for seq in ['rack bottle','place bowl plate','place bowl stove','place bowl cabinet','place bottle cabinet','park bowl,open top,place bowl top']:
 test(1,seq)
 gc.collect()
