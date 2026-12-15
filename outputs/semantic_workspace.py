"""Workspace planner for the LIBERO table. All geometry is read from MuJoCo."""
from dataclasses import dataclass
from heapq import heappop, heappush
import numpy as np

class MotionError(Exception): pass
class Blocked(MotionError): pass

@dataclass
class Surface:
    name: str
    xy: np.ndarray
    height: float

LABEL={'bottle':'酒瓶','bowl':'黑碗','cheese':'奶酪','plate':'盘子','stove':'炉灶','cabinet':'柜顶','table':'桌面'}
DRAWERS=('top','middle','bottom')
LABEL.update(rack='酒架',top='第一层抽屉',middle='第二层抽屉',bottom='第三层抽屉')
RADIUS={'bottle':.023,'bowl':.054,'cheese':.046,'plate':.069}
PREFIX={'bottle':'wine_bottle_1','bowl':'akita_black_bowl_1','cheese':'cream_cheese_1','plate':'plate_1',
        'rack':'wine_rack_1','stove':'flat_stove_1_burner','cabinet':'wooden_cabinet_1','table':'table'}
def clear(a,b,rects):
    # Segment vs inflated axis-aligned boxes, including edges.
    for lo,hi in rects:
        left,right=0.,1.
        for i in range(2):
            delta=b[i]-a[i]
            if abs(delta)<1e-9:
                if a[i]<lo[i] or a[i]>hi[i]:break
            else:
                l,r=(lo[i]-a[i])/delta,(hi[i]-a[i])/delta
                left=max(left,min(l,r))
                right=min(right,max(l,r))
                if left>right:break
        else:return False
    return True

def route(a,b,rects):
    # Shortest visible path around box corners for a given carry height.
    if clear(a,b,rects):return [b]
    points=[a,b]
    for lo,hi in rects:
        for x in (lo[0]-.012,hi[0]+.012):
            for y in (lo[1]-.012,hi[1]+.012):
                p=np.array([x,y])
                if -.37<x<.15 and -.30<y<.29 and clear(p,p,rects):points.append(p)
    queue=[(0.,0)]
    best={0:0.}
    prev={}
    while queue:
        cost,i=heappop(queue)
        if i==1:
            path=[]
            while i:
                path.append(points[i])
                i=prev[i]
            return path[::-1]
        if cost>best[i]:continue
        for j,p in enumerate(points):
            alt=cost+np.linalg.norm(points[i]-p)
            if alt<best.get(j,np.inf) and clear(points[i],p,rects):
                prev[j]=i
                best[j]=alt
                heappush(queue,(alt,j))
    return None

class Workspace:
    def __init__(self,driver):
        self.v=driver
        self.m=driver.a.model
        self.d=driver.a.data
        m=self.m
        names=[m.body(int(b)).name for b in m.geom_bodyid]
        self.ids={k:np.array([i for i,n in enumerate(names) if n.startswith(prefix) and m.geom_group[i]==0],int)
                  for k,prefix in PREFIX.items()}
        self.ids['roof']=np.array([m.geom('wooden_cabinet_1_g9').id])
        self.ids['table']=np.array([m.geom('table_collision').id])
        for i,name in enumerate(DRAWERS):
            self.ids[name]=np.array([m.geom('wooden_cabinet_1_g'+str(16+11*i)).id])
        self.owner={int(i):k for k,ids in self.ids.items() if k!='roof' for i in ids}
    def box(self,i):
        mat=self.d.geom_xmat[i].reshape(3,3)
        c=self.d.geom_xpos[i]
        extent=np.abs(mat)@self.m.geom_size[i]
        return c-extent,c+extent
    def drawer_space(self,layer,preview=False):
        # Use the actual slide, interior wall faces and horizontal floor.
        n=11*DRAWERS.index(layer)
        def box(g):
            return self.box(self.m.geom('wooden_cabinet_1_g'+str(n+g)).id)
        back,panel=sorted((box(12),box(13)),key=lambda b:b[0][1])
        left,right=sorted((box(14),box(15)),key=lambda b:b[0][0])
        floor=box(16)
        lip=self.bounds('roof')[1][1]
        above=DRAWERS[:DRAWERS.index(layer)]
        if preview:
            shift=(.066 if layer=='bottom' else .158)-self.v.extension(layer)
            for wall in (panel,back):
                for p in wall:p[1]+=shift
        for k in (() if preview else above):
            lip=max(lip,self.box(self.m.geom('wooden_cabinet_1_g'+str(11+11*DRAWERS.index(k))).id)[1][1])
        low=np.array([left[1][0],max(lip,back[1][1])])
        high=np.array([right[0][0],panel[0][1]])
        return low,high,floor[1][2],panel[1][2]
    def drawer_region(self,k,layer):
        return bool(self.v.a.env._eval_predicate(['in',PREFIX[k],'wooden_cabinet_1_'+layer+'_region']))
    def drawer_contents(self,layer):
        return [k for k in RADIUS if k!=self.v.held and self.touches(k,layer)]
    def check_closing(self,layer,items):
        _,_,floor,lip=self.drawer_space(layer)
        for k in items:
            lo,hi=self.bounds(k)
            if hi[2]-lo[2] > lip-floor+.001:
                raise Blocked(f'{LABEL[k]}高约 {round((hi[2]-lo[2])*100)} 厘米，直立时无法关上{LABEL[layer]}。请先取出')
    def fits(self,k,layer):
        lo,hi,*_=self.drawer_space(layer,preview=True)
        size=self.bounds(k)[1][:2]-self.bounds(k)[0][:2]
        if np.any(size+.016>hi-lo):
            raise Blocked(LABEL[layer]+'预计开口只有 '+str(max(0,round(1000*(hi[1]-lo[1]))))+' 毫米，放不下'+LABEL[k])
    def parking(self,k):
        for xy in ((-.24,.04),(-.12,.21),(.035,.19),(-.24,-.052),(-.2,.026)):
            try:return self.destination(k,'table',np.array(xy))
            except Blocked:pass
        raise Blocked('没有合适的桌面暂放区')
    def placements(self,k,layer):
        lo,hi,z,rim=self.drawer_space(layer)
        half=(self.bounds(k)[1][:2]-self.bounds(k)[0][:2])/2
        margins=half+.008
        if np.any(hi-lo<2*margins):
            raise Blocked(LABEL[layer]+'开口不足，放不下'+LABEL[k])
        center=(lo+hi)*.5
        objects=self.drawer_contents(layer)
        candidates=[]
        for x in np.linspace(lo[0]+margins[0],hi[0]-margins[0],13):
            for y in np.linspace(lo[1]+margins[1],hi[1]-margins[1],9):
                xy=np.array([x,y])
                if any(o!=k and np.linalg.norm(self.v.pos(o)[:2]-xy)<RADIUS[k]+RADIUS[o]+.016 for o in objects):continue
                preference=center.copy()
                if k=='bottle':preference[0]-=.047
                if k=='bowl':preference[0]-=.011
                if layer!='top' and k=='cheese':preference[1]+=.020
                score=np.linalg.norm((xy-preference)*[1.,2.])
                candidates.append((score,Surface(layer,xy,z)))
        if not candidates:raise Blocked(LABEL[layer]+'没有足够空位')
        return [site for _,site in sorted(candidates,key=lambda item:item[0])]
    def bounds(self,k):
        ids=self.ids[k]
        bb=self.m.geom_aabb[ids]
        rot=self.d.geom_xmat[ids].reshape(-1,3,3)
        c=self.d.geom_xpos[ids]+np.einsum('nij,nj->ni',rot,bb[:,:3])
        e=np.einsum('nij,nj->ni',np.abs(rot),bb[:,3:])
        return (c-e).min(0),(c+e).max(0)
    def touches(self,k,dest):
        for c in self.d.contact:
            if c.dist<=.001 and {self.owner.get(int(i)) for i in c.geom}=={k,dest}:return True
        return False
    def resting_on(self,k):
        for dest in (*DRAWERS,'rack','cabinet','stove','bowl','plate','table'):
            if k!=dest and self.touches(k,dest) and (dest not in ('bowl','plate') or self.v.pos(k)[2]>self.v.pos(dest)[2]):
                return dest
        return None
    def vacant(self,k,p,h):
        for other,r in RADIUS.items():
            if other==k:continue
            lo,hi=self.bounds(other)
            if hi[2]<h+.003:continue
            if np.linalg.norm(self.v.pos(other)[:2]-p)<r+RADIUS[k]+.015:return False
        return True
    def destination(self,k,dest,xy=None):
        if dest==k or dest=='bowl' and k!='cheese':raise Blocked('该物品不能放进目标容器')
        if dest in DRAWERS:return self.placements(k,dest)[0]
        lo,hi=self.bounds('roof' if dest=='cabinet' else dest)
        h=hi[2]
        if dest=='cabinet':
            # Sample the accessible half of the top, accounting for payload footprint.
            margin=RADIUS[k]+.009
            center=(lo[:2]+hi[:2])/2
            choices=[]
            for x in np.linspace(lo[0]+margin,hi[0]-margin,12):
                for y in np.linspace(lo[1]+margin,hi[1]-margin,9):
                    pt=np.array([x,y])
                    if x>.052 or y<-.287 or np.hypot(x+.66,y)>.737:continue
                    if self.vacant(k,pt,h):
                        preferred=center+([-.081,.031] if k=='bottle' else [-.061,.043])
                        score=np.linalg.norm(pt-preferred)
                        choices.append((score,pt))
            if not choices:raise Blocked('柜顶可达区域没有足够空位')
            p=min(choices,key=lambda x:x[0])[1]
        elif dest=='table':
            choices=[np.asarray(xy[:2])] if xy is not None else [self.v.start[k][:2],np.array([-.11,.21]),np.array([.03,.17]),np.array([-.24,.04]),np.array([-.09,.10])]
            for p in choices:
                if not (-.32<p[0]<.145 and -.105<p[1]<.27) or not self.vacant(k,p,h):continue
                if any(np.all((p>=l[:2]-RADIUS[k]-.01)&(p<=u[:2]+RADIUS[k]+.01)) for l,u in (self.bounds(x) for x in ('cabinet','stove','rack'))):continue
                break
            else:raise Blocked('目标桌面被占用或超出可放范围')
        else:
            p=(lo[:2]+hi[:2])/2
            for other in ('cheese','bottle','bowl'):
                if other in (dest,k):continue
                if np.linalg.norm(self.v.pos(other)[:2]-p)<RADIUS[k]+RADIUS[other]+.012:
                    raise Blocked(LABEL[dest]+'附近有'+LABEL[other]+'，请先移开')
            if dest=='plate':h=self.v.pos('plate')[2]+.006
        return Surface(dest,np.array(p),float(h))
    def plan(self,goal,minimum,k=None,offset=None):
        # Search horizontal paths at increasing heights. Payload hangs below the wrist.
        start=self.v.tip()
        end=np.asarray(goal)[:2]
        offset=np.zeros(3) if offset is None else offset
        if np.linalg.norm(end-start[:2])<.004:return []
        boxes=[]
        for item in ('rack','cabinet','stove',*RADIUS):
            if item==k:continue
            lo,hi=self.bounds(item)
            if item=='rack':
                # The crown of the rack is narrower than its base.
                for i in self.ids['rack']:
                    mat=self.d.geom_xmat[i].reshape(3,3)
                    bb=self.m.geom_aabb[i]
                    p=self.d.geom_xpos[i]+mat@bb[:3]
                    e=np.abs(mat)@bb[3:]
                    boxes.append((p-e,p+e))
            else:boxes.append((lo,hi))
        z=max(start[2],minimum)
        levels=[z]
        for trial in (1.105,1.18,1.237,1.298,1.34):
            if trial>z+.002:levels.append(trial)
        for z in levels:
            if z>1.347:break
            rects=[]
            for lo,hi in boxes:
                if hi[2]+.027>z:
                    pad=np.array([.030,.078 if not k else .049])
                    rects.append((lo[:2]-pad,hi[:2]+pad))
                if k and hi[2]+.016>z-offset[2]-(.009 if k=='cheese' else 0):
                    pad=RADIUS[k]+.012
                    rects.append((lo[:2]-pad+offset[:2],hi[:2]+pad+offset[:2]))
            if not clear(start[:2],start[:2],rects) or not clear(end,end,rects):continue
            path=route(start[:2],end,rects)
            if path is not None:
                points=[np.r_[start[:2],z]] if z>start[2]+.002 else []
                return points+[np.r_[q,z] for q in path]
        raise Blocked('没有找到可通过的搬运路径，请先移开障碍物')
