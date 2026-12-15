"""Local LeRobot SmolVLA on a single LIBERO-Goal Panda. No scripted actions."""
import json, pickletools, subprocess, zipfile, time
from panda import Panda, WORK, TASKS, get_libero_path, Path, np, mj
import robosuite.utils.transform_utils as T

ROOT=WORK/'vla'

class Policy:
    def __init__(self):
        self.log=(ROOT/'inference.log').open('w',encoding='utf8')
        self.proc=subprocess.Popen([str(ROOT/'runtime/python.exe'),'-I','-B','-u',str(ROOT/'infer.py')],
                    cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,
                    creationflags=subprocess.CREATE_NO_WINDOW)
        self.ready=self.read()
        print(self.ready,flush=True)

    def read(self):
        raw=self.proc.stdout.readline()
        if not raw:
            raise RuntimeError('SmolVLA exited: '+(ROOT/'inference.log').read_text(encoding='utf8',errors='replace')[-1400:])
        return json.loads(raw)

    def infer(self,scene,frames):
        data={'task':scene.prompt,'state':scene.state().tolist(),'size':scene.size}
        if scene.step_count==0:data['seed']=scene.seed
        self.proc.stdin.write((json.dumps(data)+'\n').encode()+frames.tobytes())
        self.proc.stdin.flush()
        return self.read()

    def close(self):
        self.proc.stdin.close()
        try:self.proc.wait(5)
        except subprocess.TimeoutExpired:self.proc.terminate()
        self.log.close()

def fixed_state(task,idx,n):
    # Read numerical bytes only. Never execute pickle opcodes.
    p=Path(get_libero_path('init_states'))/'libero_goal'/(TASKS[task][0]+'.pruned_init')
    with zipfile.ZipFile(p) as z:
        args=[arg for op,arg,_ in pickletools.genops(z.read('archive/data.pkl')) if op.name=='BINUNICODE']
    values=np.frombuffer(max(args,key=len).encode('latin1'),dtype='<f8').reshape(-1,n)
    assert values.shape[0]==50 and np.isfinite(values).all()
    return values[idx].copy()

class Scene:
    def __init__(self,task=0,idx=0,seed=42,size=256):
        self.task=task
        self.idx=idx
        self.seed=seed
        self.size=size
        self.prompt=TASKS[task][0].replace('_',' ')
        np.random.seed(seed)
        self.a=Panda(False,task)
        env=self.a.env
        env.reset()
        env.sim.set_state_from_flattened(fixed_state(task,idx,env.sim.get_state().flatten().size))
        env.sim.forward()
        env._post_process()
        env._update_observables(force=True)
        for _ in range(10):self.a.step()
        self.a.env.robots[0].controller.use_delta=True
        self.step_count=0
        self.success=False
        self.custom=False
        self.score_task=task
        self.goals=env.parsed_problem['goal_state']
        self.render=mj.Renderer(self.a.model,height=600,width=800)
        self.cam=mj.MjvCamera()
        self.cam.lookat[:]=[-.10,.015,1.06]
        self.cam.distance=1.47
        self.cam.azimuth=242
        self.cam.elevation=-42
        self.opt=mj.MjvOption()
        self.opt.geomgroup[0]=0

    def state(self):
        o=self.a.obs
        return np.concatenate([o['robot0_eef_pos'],T.quat2axisangle(o['robot0_eef_quat'].copy()),o['robot0_gripper_qpos']]).astype('float32')

    def frames(self):
        r=self.render
        r._gl_context.make_current()
        imgs=np.empty((2,self.size,self.size,3),np.uint8)
        rect=mj.MjrRect(0,0,self.size,self.size)
        for j,name in enumerate(('agentview','robot0_eye_in_hand')):
            r.update_scene(self.a.data,camera=name,scene_option=self.opt)
            mj.mjr_render(rect,r.scene,r._mjr_context)
            mj.mjr_readPixels(imgs[j],None,rect,r._mjr_context)
        # robosuite OpenGL buffer -> LeRobot LIBERO orientation
        return imgs[:,::-1,::-1,:].copy()

    def overview(self):
        self.render.update_scene(self.a.data,camera=self.cam,scene_option=self.a.opt)
        return self.render.render()

    def instruct(self,text):
        """Replace only the policy prompt and scoring rule. Leave physics intact."""
        from vla_prompt import score_id
        from libero.libero.envs.bddl_utils import robosuite_parse_problem
        self.prompt=text
        self.custom=True
        self.step_count=0
        self.score_task=score_id(text)
        self.goals=[]
        if self.score_task is not None:
            path=Path(get_libero_path('bddl_files'))/'libero_goal'/(TASKS[self.score_task][0]+'.bddl')
            goals=robosuite_parse_problem(str(path))['goal_state']
            if all(k in self.a.env.object_states_dict for goal in goals for k in goal[1:]):
                self.goals=goals
            else:
                self.score_task=None
        self.success=self.check()

    def check(self):
        return bool(self.goals) and all(self.a.env._eval_predicate(g) for g in self.goals)

    def step(self,action):
        action=np.asarray(action,dtype=np.float32)
        assert action.shape==(7,) and np.isfinite(action).all()
        self.a.obs,_,_,_=self.a.env.step(action)
        self.step_count+=1
        self.success=self.check()

    def close(self):
        self.render.close()
        self.a.close()

