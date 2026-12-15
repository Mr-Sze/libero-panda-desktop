"""Manual LIBERO-Goal sandbox. No datasets, learning or recording."""
import os
from pathlib import Path
WORK=Path(__file__).resolve().parent.parent/'work'
os.environ['LIBERO_CONFIG_PATH']=str(WORK/'config')
os.environ['MPLCONFIGDIR']=str(WORK/'mpl')
os.environ['MUJOCO_GL']='glfw'
os.environ['OPENBLAS_NUM_THREADS']='1'

import numpy as np
import mujoco as mj
import robosuite
from libero.libero import get_libero_path
from libero.libero.envs import TASK_MAPPING
from robosuite.utils.errors import RandomizationError

TASKS=[
 ('put_the_cream_cheese_in_the_bowl','把奶油奶酪放进黑碗'),
 ('put_the_bowl_on_the_plate','把黑碗放到盘子上'),
 ('push_the_plate_to_the_front_of_the_stove','把盘子推到炉灶前'),
 ('open_the_middle_drawer_of_the_cabinet','打开柜子中间的抽屉'),
 ('open_the_top_drawer_and_put_the_bowl_inside','打开顶层抽屉，把黑碗放进去'),
 ('put_the_bowl_on_the_stove','把黑碗放到炉灶上'),
 ('put_the_bowl_on_top_of_the_cabinet','把黑碗放到柜顶'),
 ('put_the_wine_bottle_on_the_rack','把酒瓶放到酒架上'),
 ('put_the_wine_bottle_on_top_of_the_cabinet','把酒瓶放到柜顶'),
 ('turn_on_the_stove','打开炉灶'),
]
Table=TASK_MAPPING['libero_tabletop_manipulation']


class DualTable(Table):
    """Custom two-Panda extension. Standard benchmark uses only one robot."""
    def _assert_problem_name(self):
        assert self.parsed_problem["problem_name"] == Table.__name__.lower()

    def _check_robot_configuration(self,robots):
        if list(robots)!=['MountedPanda','MountedPanda']:
            raise ValueError(robots)

    def _setup_camera(self,arena):
        super()._setup_camera(arena)
        right=self.robots[1].robot_model
        right.set_base_xpos(np.array([.66,0.,0.]))
        right.set_base_ori(np.array([0.,0.,np.pi]))


class Panda:
    def __init__(self,dual=False,task=0):
        self.dual=dual
        self.task=task
        self.n=2 if dual else 1
        path=Path(get_libero_path('bddl_files'))/'libero_goal'/(TASKS[task][0]+'.bddl')
        self.env=(DualTable if dual else Table)(
            str(path),robots=['Panda']*self.n,
            controller_configs=robosuite.load_controller_config(default_controller='OSC_POSE'),
            initialization_noise=None,gripper_types='default',
            has_renderer=False,has_offscreen_renderer=False,use_camera_obs=False,
            control_freq=20,hard_reset=False,ignore_done=True)
        self.model=self.env.sim.model._model
        self.data=self.env.sim.data._data
        self.model.vis.global_.offwidth=1000
        self.model.vis.global_.offheight=820
        self.model.vis.quality.offsamples=4
        self.model.vis.quality.shadowsize=2048
        self.opt=mj.MjvOption()
        self.opt.geomgroup[0]=0
        self.opt.sitegroup[:]=0
        self.reset()

    def reset(self):
        for _ in range(10):
            try:
                self.obs=self.env.reset()
                break
            except RandomizationError:
                continue
        else:
            raise RuntimeError('Could not place objects')
        self.closed=[False]*self.n
        for _ in range(8):
            self.step()

    def tip(self,i):
        return self.obs[f'robot{i}_eef_pos'].copy()

    def width(self,i):
        return np.abs(self.obs[f'robot{i}_gripper_qpos']).sum()

    def step(self,delta=None):
        action=np.zeros((self.n,7))
        if delta is not None:
            action[:,:6]=np.clip(delta,-1,1)
        action[:,6]=np.where(self.closed,1.,-1.)
        self.obs,_,self.success,_=self.env.step(action.ravel())

    def close(self):
        self.env.close()


