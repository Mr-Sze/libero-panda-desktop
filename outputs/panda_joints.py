"""7-DoF planning and simulated joint torque tracking for the local Panda."""
import sys,random
from pathlib import Path
import numpy as np
import mujoco as mj
from scipy.spatial.transform import Rotation as R
from semantic_workspace import MotionError,Blocked
from panda_grasp import candidates
VENDOR=Path(__file__).resolve().parent
if VENDOR.name in ('motion-v4','goals-v6','ops-v7'):VENDOR=VENDOR.parent/'motion-v3'
if VENDOR.name=='outputs':VENDOR=VENDOR.parent/'work/semantic/motion-v3'
sys.path.insert(0,str(VENDOR/'vendor/motion-planners-dba9aac6c5204b303c8d36b6a8291d1bbb6ba678'))
from motion_planners.rrt_connect import rrt_connect
sys.path.pop(0)

def interpolate(a,b,step=.018):
    size=max(1,int(np.ceil(np.max(np.abs(a-b))/step)))
    for i in range(1,size+1):yield a+(b-a)*(i/size)

class Planner7:
    def __init__(self,v):
        self.v=v
        self.m=m=v.a.model
        self.live=v.a.data
        self.d=mj.MjData(m)
        self.robot=v.a.env.robots[0]
        self.sid=self.robot.eef_site_id
        self.bid=m.site_bodyid[self.sid]
        self.site_rot=R.from_quat(np.roll(m.site_quat[self.sid],-1)).as_matrix()
        self.lower=m.jnt_range[:7,0]+.012
        self.upper=m.jnt_range[:7,1]-.012
        self.J=np.empty((6,m.nv))
        self.arm=set()
        self.fingers=set()
        for i,b in enumerate(m.geom_bodyid):
            name=m.body(int(b)).name
            if name.startswith(('robot0_','gripper0_')):
                self.arm.add(i)
                if 'finger' in name:self.fingers.add(i)
        self.rng=np.random.default_rng(119)
        self.checks=0
        self.searches=0
        self.detours=0
        self.grasp=None
        self.generated=0
        self.trajectory=[]
        self.last_mode=""
        self.peak_error=0.
        self.last_hit=''
        self.sync()

    def sync(self,touch=None,attached=None,support=None):
        self.d.qpos[:]=self.live.qpos
        self.d.qvel[:]=0
        self.d.qacc_warmstart[:]=0
        self.payload=set(self.v.ws.ids[attached]) if attached else set()
        self.touch=set(self.v.ws.ids[touch]) if touch else self.payload
        self.support=set(self.v.ws.ids[support]) if support else set()
        self.attachment=None
        if attached:
            b=self.m.geom_bodyid[next(iter(self.payload))]
            adr=self.m.jnt_qposadr[self.m.body_jntadr[b]]
            p=self.live.site_xpos[self.sid]
            rot=self.live.site_xmat[self.sid].reshape(3,3)
            self.attachment=(adr,rot.T@(self.live.xpos[b]-p),rot.T@self.live.xmat[b].reshape(3,3))
        self.last_hit=''

    def fk(self,q):
        d=self.d
        d.qpos[:7]=q
        mj.mj_kinematics(self.m,d)
        A=d.xmat[self.bid].reshape(3,3)
        return d.xpos[self.bid]+A@self.m.site_pos[self.sid],A@self.site_rot

    def solve(self,q,target,rotation):
        q=q.copy()
        for _ in range(55):
            p,M=self.fk(q)
            err=np.r_[target-p,R.from_matrix(rotation@M.T).as_rotvec()]
            if np.linalg.norm(err[:3])<.00065 and np.linalg.norm(err[3:])<.005:return q
            mj.mj_comPos(self.m,self.d)
            mj.mj_jac(self.m,self.d,self.J[:3],self.J[3:],p,self.bid)
            jac=self.J[:,:7]
            dq=jac.T@np.linalg.solve(jac@jac.T+np.eye(6)*.00035,err)
            q=np.clip(q+dq*min(1.,.14/max(.0001,np.max(abs(dq)))),self.lower,self.upper)
        return None

    def contacts(self,d,actual=False):
        for c in d.contact:
            i,j=map(int,c.geom)
            if i not in self.arm and j not in self.arm and i not in self.payload and j not in self.payload:continue
            if (i in self.fingers and j in self.touch) or (j in self.fingers and i in self.touch):continue
            if i in self.payload or j in self.payload:
                if i in self.payload and j in self.payload:continue
                if (i in self.support or j in self.support) and c.dist>=-.003:continue
            if c.dist>0 or (actual and c.dist>-.00035):continue
            self.last_hit=self.m.geom(i).name+' / '+self.m.geom(j).name
            return True
        return False

    def blocked(self,q):
        self.checks+=1
        if np.any(q<self.lower) or np.any(q>self.upper):return True
        d=self.d
        d.qpos[:7]=q
        if self.attachment is not None:
            idx,x,U=self.attachment
            p,A=self.fk(q)
            if getattr(self,'rack_tilt',False):
                if A[2,2]>-.54 or abs(A[0,2])>.06 or A[1,2]<-.06:return True
            elif A[2,2]>-.996:return True
            d.qpos[idx:idx+3]=p+A@x
            d.qpos[idx+3:idx+7]=np.roll(R.from_matrix(A@U).as_quat(),1)
        mj.mj_fwdPosition(self.m,d)
        return self.contacts(d)

    def valid(self,qs):
        return all(not self.blocked(q) for a,b in zip(qs,qs[1:]) for q in interpolate(a,b))

    def cartesian(self,start,target,orientation):
        p,M=self.fk(start)
        dr=R.from_matrix(orientation@M.T).as_rotvec()
        n=max(1,int(np.ceil(max(np.linalg.norm(target-p)/.019,np.linalg.norm(dr)/.07))))
        path=[start]
        for t in np.linspace(1/n,1,n):
            q=self.solve(path[-1],p+t*(target-p),R.from_rotvec(dr*t).as_matrix()@M)
            if q is None:return None
            path.append(q)
        return path

    def search(self,start,goal):
        self.searches+=1
        rng=self.rng
        def sample():
            q=np.clip(start+rng.uniform()*(goal-start)+rng.normal(0,.34,7),self.lower,self.upper)
            if self.attachment is not None:
                p,A=self.fk(start)
                end,_=self.fk(goal)
                x=p+rng.uniform()*(end-p)+rng.normal(0,.072,3)
                x[2]=np.clip(x[2],min(p[2],end[2]),1.34)
                g=self.solve(start,x,A)
                if g is not None:return g
            return q
        state=random.getstate()
        random.seed(162)
        try:
            raw=rrt_connect(start,goal,lambda a,b:np.linalg.norm(b-a),sample,
                lambda a,b:np.linspace(a,b,max(2,int(np.ceil(max(abs(b-a))/.018))+1)),
                self.blocked,max_iterations=100,max_time=2.5,tree_frequency=4)
        finally:random.setstate(state)
        if not raw:return None
        # Shortcut the path only through checked joint-space segments.
        short=[start]
        i=0
        while i<len(raw)-1:
            j=len(raw)-1
            while j>i+1 and not self.valid([short[-1],raw[j]]):j-=1
            short.append(raw[j])
            i=j
        if np.linalg.norm(short[-1]-goal)>.00001:short.append(goal)
        if not self.valid(short):return None
        self.detours+=1
        return short

    def path(self,q,p,rot,exact=False):
        direct=self.cartesian(q,p,rot)
        if direct is not None and self.valid(direct):return direct
        if exact:return None
        goal=direct[-1] if direct else self.solve(q,p,rot)
        if goal is None or self.blocked(goal):return None
        if self.valid([q,goal]):return [q,goal]
        return self.search(q,goal)

    def select(self,k,down,cm):
        self.grasp=None
        options=candidates(self.v.ws,k,down)
        # A raised rim can rule out every low approach. Try shallower pad depths
        # within the object's measured thickness, still checking each full path.
        if self.v.ws.resting_on(k)=='plate':
            from dataclasses import replace
            ceiling=self.v.ws.bounds(k)[1][2]-.004
            options=options+[replace(g,point=g.point+[0,0,dz],score=g.score-dz*8)
                             for dz in (.004,.002,.006) for g in options if g.point[2]+dz<=ceiling]
        self.generated=len(options)
        self.sync()
        self.d.qpos[7:9]=[.0401,-.0401] if k=='bowl' and self.v.ws.resting_on(k) in ('top','middle','bottom') else [.039,-.039]
        if self.v.ws.resting_on(k)=='plate':self.d.qpos[7:9]=[.040,-.040]
        start=self.live.qpos[:7].copy()
        limit=len(options) if self.v.ws.resting_on(k) in ('top','middle','bottom') else 48
        for candidate in options[:limit]:
            p=candidate.point
            if p[2]+cm*.01>1.345:continue
            height=max(1.16 if p[0]<.09 else 1.065,p[2]+.077)
            pre=np.r_[p[:2],height]
            q=self.solve(start,pre,candidate.rotation)
            if q is None or self.blocked(q):continue
            approach=self.path(q,p,candidate.rotation,True)
            if approach is None:continue
            if self.solve(approach[-1],p+[0,0,cm*.01],candidate.rotation) is None:continue
            self.grasp=candidate
            return candidate
        raise Blocked('没有找到可达且无碰撞的抓取姿态')

    def follow(self,path,speed):
        # Absolute joint targets tracked via the robosuite torque loop.
        # Only the private MjData used in planning ever has its qpos set.
        ctrl=self.robot.controller
        desired=path[0].copy()
        def track():
            ctrl.update()
            torque=ctrl.mass_matrix@(1150.*(desired-ctrl.joint_pos)-67.*ctrl.joint_vel)+ctrl.torque_compensation
            ctrl.new_update=True
            ctrl.torques=torque
            return torque
        def tick(q):
            desired[:]=q
            ctrl.run_controller=track
            try:self.v.s.step([0.,0.,0.,0.,0.,0.,1. if self.v.closed else -1.])
            finally:del ctrl.run_controller
            if self.contacts(self.live,True):raise MotionError('检测到意外接触，运动中止')
            self.peak_error=max(self.peak_error,float(np.max(abs(self.live.qpos[:7]-q))))
            if np.max(abs(self.live.qpos[:7]-q))>.20:raise MotionError('关节跟踪偏差过大')
        for a,b in zip(path,path[1:]):
            pa,_=self.fk(a)
            pb,_=self.fk(b)
            steps=max(1,int(np.ceil(max(np.max(abs(b-a))/.036,np.linalg.norm(pb-pa)/(.014*speed)))))
            for t in np.linspace(1/steps,1,steps):
                tick(a+(b-a)*t)
                yield
        for _ in range(6):
            tick(path[-1])
            yield
            if np.max(abs(self.live.qpos[:7]-path[-1]))<.002:break

    def go(self,p,rot,speed,touch=None,attached=None,support=None,exact=False):
        self.sync(touch,attached,support)
        q=self.live.qpos[:7].copy()
        old=self.detours
        path=self.path(q,np.asarray(p),rot,exact)
        if not path:raise Blocked('七关节路径不可达或有碰撞')
        self.last_mode='RRT-Connect' if self.detours>old else '七关节校验'
        if self.detours>old:self.v.note='RRT-Connect 绕行'
        if len(self.trajectory)>=80:self.trajectory.pop(0)
        self.trajectory.append([np.round(node,6).tolist() for node in path])
        yield from self.follow(path,speed)
        if np.linalg.norm(self.v.tip()-p)>.011:raise MotionError('末端跟踪偏差过大')
