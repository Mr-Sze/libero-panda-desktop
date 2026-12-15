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
for seq in ['lift bottle,carry bottle plate,wait 2,setdown bottle plate,check bottle plate,home','open top,place bottle top,park bottle,close top,open middle,place bottle middle','stove on,wait 1,stove off','above cheese,yaw 30,move up 3,wait 1,home','place cheese plate,place cheese table,place cheese bowl']:
 test(1,seq)
 gc.collect()
