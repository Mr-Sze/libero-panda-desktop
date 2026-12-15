"""Closed-loop Panda control using MuJoCo feedback in LIBERO."""
import numpy as np
from scipy.spatial.transform import Rotation as R
LAYERS=['top','middle','bottom']
OBJECTS={'cheese':'cream_cheese_1','bowl':'akita_black_bowl_1','plate':'plate_1','bottle':'wine_bottle_1'}
DOWN=R.from_quat([.707,.707,0,0]).as_matrix()
HOOK=R.from_quat([-.035,.88,-.47,-.02]).as_matrix()
from semantic_workspace import Workspace,MotionError,Blocked,Surface,LABEL
from panda_joints import Planner7
class Driver:
    def __init__(self,s):
        self.s=s
        self.a=s.a
        self.closed=False
        self.controller='待命'
        self.setpoint=None
        self.on_stage=None
        self._note=''
        self.home=self.tip()
        self.ws=Workspace(self)
        self.result=''
        self.last_path=[]
        self.held=None
        self.joints=Planner7(self)
        self.rotation=DOWN
        self.start={k:self.pos(k) for k in OBJECTS}
    @property
    def note(self):return self._note
    @note.setter
    def note(self,stage):
        if self._note==stage:return
        self._note=stage
        if self.on_stage:self.on_stage(stage)
    def pos(self,o):return self.a.obs[OBJECTS[o]+'_pos'].copy()
    def tip(self):return self.a.tip(0)
    def handle(self,k):return self.a.data.geom('wooden_cabinet_1_g'+str(18+11*LAYERS.index(k))).xpos.copy()
    def extension(self,k):return -float(self.a.data.joint('wooden_cabinet_1_'+k+'_level').qpos[0])
    def ori(self):return self.a.env.robots[0].controller.ee_ori_mat
    def servo(self,p,r=None,n=65,speed=.63,tol=.006,dwell=2,straight=False):
        self.controller='末端伺服'
        self.setpoint=np.asarray(p,dtype=float).copy()
        r=self.ori().copy() if r is None else r
        good=0
        for _ in range(n):
            dp=p-self.tip()
            dr=R.from_matrix(r@self.ori().T).as_rotvec()
            good=good+1 if np.linalg.norm(dp)<tol and np.linalg.norm(dr)<.055 else 0
            vel=dp*25
            if straight:vel=vel*min(1.,speed/max(1.e-7,np.max(np.abs(vel))))
            act=np.r_[np.clip(vel,-speed,speed),np.clip(dr*2.5,-.40,.40),1 if self.closed else -1]
            self.s.step(act)
            yield
            if good>=dwell:break
    def approach_handle(self,k):
        h=self.handle(k)
        self.closed=False
        self.note='对准把手'
        yield from self.servo([h[0]-.07,.055,1.17],HOOK)
        yield from self.servo(h+[.003,.076,.052],HOOK)
        return h
    def hook_handle(self,h):
        self.note='钩住把手'
        yield from self.servo(h+[.003,-.014,.036],HOOK,n=20,speed=.37)
        yield from self.servo(h+[.003,-.019,.009],HOOK,n=12,speed=.39)
    def pull_handle(self,k,h):
        self.note='拉开抽屉'
        yield from self.servo(h+[.003,(.056 if k=="bottom" else .155)-self.extension(k),.009],HOOK,n=45,speed=.54)
    def push_handle(self,k,h):
        self.note='推回抽屉'
        yield from self.servo(h+[.003,.061,.017],HOOK)
        yield from self.servo(h+[.003,-self.extension(k)-.018,.003],HOOK,n=40,speed=.45)
    def disengage(self,h):
        self.note='松开'
        yield from self.servo(self.tip()+[0,.025,.065],HOOK,n=22)
        yield from self.servo([h[0]-.07,.08,1.17],DOWN)
    def verify_slide(self,k,opening):
        gap=self.extension(k)
        if (opening and gap < (.048 if k=='bottom' else .14)) or (not opening and gap>.008):
            raise MotionError('抽屉未到位，已停止')

    def target(self,k):
        if k=='stove':return self.a.data.body('flat_stove_1_burner').xpos.copy()
        if k in LAYERS:return self.handle(k)
        if k=='cabinet':return self.ws.bounds('roof')[1]*.5+self.ws.bounds('roof')[0]*.5
        return self.pos(k)
    def move(self,p,speed=.62,*,touch=None,attached=None,support=None,exact=False):
        if not (-.39<=p[0]<=.245 and -.31<=p[1]<=.32 and (self.ws.bounds('table')[1][2]+.009)<=p[2]<=1.347):
            raise MotionError('超出工作区，已停止')
        self.controller='关节跟踪'
        self.setpoint=np.asarray(p,dtype=float).copy()
        for _ in self.joints.go(p,self.rotation,speed,touch,attached or self.held,support,exact):
            if self.held:self.verify_hold()
            yield
    def retreat(self):
        if self.tip()[2]<1.135:
            yield from self.move([*self.tip()[:2],1.15])
    def upright(self,k):
        q=self.a.obs[OBJECTS[k]+'_quat']
        return 1-2*(q[0]**2+q[1]**2)>.95
    def verify_hold(self):
        if not self.held:return
        rel=self.tip()-self.pos(self.held)
        slip=np.linalg.norm(rel-self.carry_offset)
        if slip>.021 or self.a.width(0)<.0018 or (self.held=='bottle' and not self.upright('bottle')):
            raise MotionError('物品未夹稳或姿态异常')
    def approach_pick(self,k,cm):
        if self.held:raise MotionError('请先放回手中的物品')
        if k=='bottle' and not self.upright(k):raise MotionError('酒瓶未直立')
        if k in ('cheese','bowl') and np.linalg.norm(self.pos('cheese')[:2]-self.pos('bowl')[:2])<.065:
            raise MotionError('当前黑碗与奶酪重叠，不能单独抓取')
        self.closed=False
        self.note='生成对向抓取候选'
        grasp=self.joints.select(k,DOWN,cm)
        self.rotation=grasp.rotation
        self.note='七关节规划 · 接近物品'
        p=self.pos(k)
        pick=grasp.point.copy()
        self.origin_surface=self.ws.resting_on(k) or 'table'
        if pick[2]+cm*.01>1.345:raise Blocked('超过可抬高度，请减少抬升距离')
        approach=max(1.16 if pick[0]<.09 else 1.065,pick[2]+.077)
        yield from self.transit(pick[:2],approach)
        if self.tip()[2]<approach-.006:yield from self.move([*pick[:2],approach],.4)
        return p,pick
    def descend_pick(self,pick):
        self.note='下降至抓取点'
        yield from self.move(pick,.32,exact=True)
        if np.linalg.norm(self.tip()-pick)>.009:raise MotionError('抓取点不可达')
    def clamp_pick(self,pick):
        self.note='闭合夹爪'
        self.closed=True
        yield from self.servo(pick,self.rotation,n=20,dwell=20)
        if not .002<=self.a.width(0)<=.060:raise MotionError('未夹住目标')
    def raise_pick(self,k,p,pick,cm):
        self.note='抬起并检查高度'
        goal=pick+[0,0,cm*.01]
        try:
            yield from self.move(goal,.32,attached=k,support=self.origin_surface,exact=True)
        except Blocked as ex:
            raise MotionError('抓住后抬升路径受阻') from ex
        yield from self.servo(self.tip(),self.rotation,n=14,dwell=14)
        height=self.pos(k)[2]-p[2]
        if abs(height-.01*cm)>.024 or height<.025:
            raise MotionError('实际提升高度不足')
        self.held=k
        self.carry_offset=self.tip()-self.pos(k)
        self.origin=p
        self.verify_hold()
    def return_site(self,k):
        if self.held!=k:raise Blocked('没有夹持该物品')
        if np.linalg.norm(self.tip()[:2]-self.origin[:2]-self.carry_offset[:2])<.01:
            self.note='缓慢放回原位'
        self.note='返回抓取处'
        surface=self.origin_surface
        site=Surface(surface,self.origin[:2],self.origin[2]-{'cheese':.009,'bowl':-.0015,'bottle':-.001}[k])
        return site
    def carry(self,d,cm):
        self.verify_hold()
        p=self.tip()+direction(d)*cm*.01
        shifted=p-self.carry_offset-self.origin
        if not .035<=shifted[2]<=.205 or np.linalg.norm(shifted[:2])>.105:
            raise MotionError('手持移动幅度超限')
        yield from self.move(p,.28)
        self.verify_hold()
    def demo(self):
        if self.held or self.ws.resting_on('bottle')!='table' or any(self.extension(k)>.02 for k in LAYERS):
            raise Blocked('请先复位，再试绕瓶避障')
        self.rotation=DOWN
        self.closed=False
        start=self.pos('bottle')
        self.note='移到酒瓶一侧'
        p=start+[-.11,0,.106]
        if np.linalg.norm(self.tip()-self.home)>.04:
            yield from self.transit(p[:2],1.16)
        yield from self.move(p,.46)
        self.note='检查直达路径'
        old=self.joints.detours
        yield from self.move(start+[.09,0,.106],.46)
        if np.linalg.norm(self.pos('bottle')-start)>.003:
            raise MotionError('酒瓶位置变化超出容差')
        self.result='已绕过酒瓶，瓶位保持稳定' if self.joints.detours>old else '已通过，未触发绕行'
    def operate(self,cmd):
        from panda_ops import execute
        yield from execute(self,cmd)
    def basic(self,cmd):
        verb,k,*args=cmd if len(cmd)>1 else [cmd[0],None]
        if verb=='bypass':
            yield from self.demo()
        elif verb=='move' and self.held:
            self.note='保持夹持并移动'
            yield from self.carry(k,int(args[0]))
        elif verb=='home':
            self.note='返回待命位置'
            yield from self.retreat()
            yield from self.move(self.home)
        elif verb=='above':
            self.note='接近目标上方'
            yield from self.retreat()
            p=self.target(k)
            p[2]=max(1.17 if k in LAYERS or k=='bottle' else 1.075,p[2]+.1)
            if k=='cabinet':p[:]=[-.022,-.213,1.322]
            if k in LAYERS:p[1]+=.055
            yield from self.transit(p[:2],max(p[2],1.17))
            yield from self.move(p)
        elif verb=='move':
            self.note='移动末端'
            yield from self.move(self.tip()+direction(k)*int(args[0])*.01,.38)
        elif verb=='grip':
            self.note='调整夹爪'
            self.closed=k=='close'
            yield from self.servo(self.tip(),self.rotation,n=15,dwell=15)
            if (self.a.width(0)>.012 if self.closed else self.a.width(0)<.065):raise MotionError('夹爪未到位')
        else:raise Blocked('未注册的操作')
    def transit(self,xy,z,loaded=False):
        k=self.held if loaded else None
        points=self.ws.plan(xy,z,k,self.carry_offset if k else None)
        self.last_path=[p.copy() for p in points]
        for i,p in enumerate(points):
            if k:self.note='搬运途中  '+str(i+1)+' / '+str(len(points))
            yield from self.move(p,.32 if k else .51)
            if k:self.verify_hold()
    def choose_drop(self,k,site,bottom,gap):
        # Validate the vertical insertion with the current in-hand transform before travel.
        j=self.joints
        j.sync(attached=k,support=site.name)
        q=j.live.qpos[:7].copy()
        options=self.ws.placements(k,site.name)
        if not any(np.linalg.norm(site.xy-p.xy)<.002 for p in options):
            site=options[0]
        for height in ([gap] if k=='bottle' else [gap,.044,.058]):
            for candidate in [site]+options[1:18:2]:
                goal=np.r_[candidate.xy,candidate.height+bottom+height]+self.carry_offset
                pre=goal.copy()
                pre[2]=max(goal[2]+.035,1.17,self.ws.drawer_space(site.name)[3]+self.carry_offset[2]+.045)
                start=j.solve(q,pre,self.rotation)
                if start is not None and not j.blocked(start) and j.path(start,goal,self.rotation,True):
                    return candidate,height
        raise Blocked('当前夹持姿态无法避开抽屉边缘，请换放置位置')
    def transfer(self,k,site):
        if self.held!=k:raise MotionError('夹持状态异常')
        self.verify_hold()
        # A low release keeps a narrow bottle upright. Re-estimate the grasp transform after transit.
        bottom={'cheese':.009,'bowl':-.0015,'bottle':-.001}[k]
        gap={'bottle':.003,'bowl':.010,'cheese':.011}[k]
        if site.name=='bowl':gap=.019
        if site.name in LAYERS and k!='bottle':gap=.029 if k=='cheese' else .049
        if site.name in LAYERS and k=='cheese':
            self.note='调整入屉角度'
            self.rotation=R.from_euler('z',-75,degrees=True).as_matrix()@DOWN
            yield from self.move(self.tip()+[0,0,.04],.32)
            self.carry_offset=self.tip()-self.pos(k)
        if site.name in LAYERS:
            self.note='检查夹爪与抽屉内壁间隙'
            site,gap=self.choose_drop(k,site,bottom,gap)
        target=np.r_[site.xy,site.height+bottom+gap]
        pre=target+self.carry_offset
        self.note='规划路径'
        clearance=max(1.073,pre[2]+.035)
        if site.name in LAYERS:
            clearance=max(clearance,self.ws.drawer_space(site.name)[3]+self.carry_offset[2]+.045)
        yield from self.transit(pre[:2],clearance,True)
        # A same-XY transfer may have requested no transit waypoints.
        if self.tip()[2]<pre[2]-.006:yield from self.move([*self.tip()[:2],clearance],.32)
        return site,target
    def lower_drop(self,k,site,target):
        self.verify_hold()
        self.note='对齐放置点'
        landing=target+self.tip()-self.pos(k)
        if self.tip()[2]<landing[2]-.006:raise MotionError('目标支撑面过高')
        yield from self.move(landing,.235,support=site.name,exact=True)
        self.verify_hold()
        if np.linalg.norm(self.pos(k)[:2]-site.xy)>.016:raise MotionError('放置点偏差过大，已保持夹持')
        return landing
    def release_drop(self):
        self.verify_hold()
        self.note='松开夹爪'
        self.closed=False
        yield from self.servo(self.tip(),self.rotation,n=17,dwell=17)
        self.held=None
    def withdraw_drop(self,k,landing):
        self.note='垂直撤离'
        z=max(1.13,landing[2]+(.079 if k=='bottle' else .085))
        yield from self.move([*self.tip()[:2],min(z,1.34)],.34,touch=k,exact=True)
    def verify_drop(self,k,site):
        self.note='确认物品放稳'
        p=self.pos(k)
        yield from self.servo(self.tip(),self.rotation,n=12,dwell=12)
        q=self.pos(k)
        if (np.linalg.norm(q-p)>.003 or np.linalg.norm(q[:2]-site.xy)>.04
                or not self.upright(k) or not self.ws.touches(k,site.name)
                or (site.name in LAYERS and not self.ws.drawer_region(k,site.name))
                or (site.name=='bowl' and not self.s.check())
                or (site.name=='cabinet' and not self.a.env._eval_predicate(['on',OBJECTS[k],'wooden_cabinet_1_top_side']))):
            raise MotionError(LABEL[k]+'未在'+LABEL[site.name]+'放稳')
        self.rotation=DOWN
        if site.name=='cabinet':
            self.note='撤回夹爪'
            yield from self.transit([-.09,.04],self.tip()[2])
            yield from self.move([-.09,.04,1.17],.46)
            if not self.ws.touches(k,'cabinet') or not self.upright(k):raise MotionError('撤回后物体不稳定')
        if site.name in LAYERS:
            self.note='撤回夹爪'
            yield from self.transit([-.08,.10],max(self.tip()[2],1.23))
            if not self.ws.touches(k,site.name) or not self.ws.drawer_region(k,site.name) or not self.upright(k):raise MotionError('撤回后位置不稳定')
            self.result=LABEL[k]+'已放进'+LABEL[site.name]+('，保持打开' if k=='bottle' else '')
        else:self.result=LABEL[k]+'已放稳在'+LABEL[site.name]
def direction(d):
    return np.array({'right':[-.883,.469,0],'left':[.883,-.469,0],'up':[0,0,1],'down':[0,0,-1],'forward':[.469,.883,0],'back':[-.469,-.883,0]}[d])
