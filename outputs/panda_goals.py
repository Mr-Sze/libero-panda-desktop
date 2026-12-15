"""Finite-state search for the single-arm LIBERO table. No actuator writes here."""
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from semantic_workspace import DRAWERS, LABEL, Blocked

ITEMS=('bottle','cheese','bowl')
SLOTS=('plate','stove','bowl')
@dataclass(frozen=True)
class World:
    loc:tuple
    opened:frozenset
    def at(self,k):return self.loc[ITEMS.index(k)]
    def move(self,k,d):
        return World(tuple(d if i==k else self.at(i) for i in ITEMS),self.opened)
    def contents(self,d):return tuple(i for i in ITEMS if self.at(i)==d)
    def has(self,g):
        op,k,*a=g
        if op=='open':return k in self.opened
        if op=='close':return k not in self.opened
        if op=='clear':return not self.contents(k)
        if op=='stow':return self.at(k) in DRAWERS and self.at(k) not in self.opened
        if op=='lift':return self.at(k)=='hand'
        if op=='place':return self.at(k)==a[0] or (self.at(k)=='park' and a[0]=='table')
        raise ValueError('未知目标')

def observe(v):
    loc=tuple('hand' if v.held==k else v.ws.resting_on(k) for k in ITEMS)
    return World(loc,frozenset(k for k in DRAWERS if v.extension(k)>(.048 if k=='bottom' else .14)))

def expand(groups,start):
    """Freeze SWAP against the original scene so a retry cannot swap back."""
    out=[]
    for group in groups:
        goals=[]
        for g in group:
            if g[0]!='swap':
                goals.append(tuple(g))
                continue
            _,k,o=g
            a,b=start.at(k),start.at(o)
            if a==b or a in (None,'hand','bowl') or b in (None,'hand','bowl'):
                raise ValueError('交换要求两个物品位于不同支撑面，且均可单独抓取')
            goals.extend([('place',k,b),('place',o,a)])
        out.append(tuple(dict.fromkeys(goals)))
    return tuple(out)

class Route(list):
    """List-compatible preview with checkpoints and the original semantic targets."""
    def __init__(self,groups,fixed):
        super().__init__()
        self.groups,self.fixed=groups,fixed
        self.expanded=0
        self.checkpoints={}
        self.reasons=[]
        self.ends=()
        self.no_close=False
        self.attempts=0
        self.avoided=set()
        self.tail=()
    def finish_with(self,tail):
        # Passive terminal steps retain all milestone checks and survive a retry.
        if len(self)+len(tail)>8:raise ValueError('含准备动作超过八步，请拆成两次执行')
        self.tail=tuple(tuple(c) for c in tail)
        for c in self.tail:
            self.append(list(c))
            self.reasons.append('收尾')
        return self
    def retry(self,v,idx):
        # A changed route is another preview. Never replay completed milestones
        # or re-expand an exchange against an intermediate state.
        if self.attempts>=2 or idx<0:return None
        pending=tuple(self.groups[i] for end,i in self.ends if end>=idx)
        if not pending:return None
        avoid={tuple(self[idx])}
        if idx==0:avoid.update(self.avoided)
        try:alt=Search(v,self.fixed,self.no_close).solve(pending,avoid)
        except (ValueError,Blocked):return None
        alt.attempts=self.attempts+1
        alt.avoided=avoid
        if len(alt)+len(self.tail)>8:return None
        return alt.finish_with(self.tail)
    def verify(self,v,idx):
        if idx>=len(self)-len(self.tail):return  # checked by the primitive itself
        world=observe(v)
        cmd=self[idx]
        verb,k,*args=cmd
        if verb in ('park','return'):
            ok=world.at(k)=='table' if verb=='park' else world.at(k)==v.origin_surface
        else:ok=world.has(cmd)
        if not ok:raise Blocked('反馈与计划不符，请重新规划')
        for goal in self.checkpoints.get(idx,()):
            if not world.has(goal):raise Blocked('场景已变化，目标未全部满足')
            if goal[0]=='close' and v.extension(goal[1])>.008:raise Blocked('抽屉还未关严')
            if goal[0] in ('place','stow'):
                item=goal[1]
                d=world.at(item)
                if d in DRAWERS and not v.ws.drawer_region(item,d):raise Blocked('物品没有完全落在抽屉底板内')
                if not v.upright(item):raise Blocked('物品姿态不稳定')

class Search:
    def __init__(self,v,fixed,no_close=False):
        self.v,self.ws,self.fixed=v,v.ws,fixed
        self.no_close=no_close
        self.start=observe(v)
        self.origin=getattr(v,'origin_surface',None)
        self.fit={}
        self.tall=set()
        self.shadow=set()
        self.expanded=0
        self.near={}
        for layer in DRAWERS:
            lo,hi,*_=self.ws.drawer_space(layer,True)
            for k in ITEMS:
                try:self.ws.check_closing(layer,[k])
                except (Blocked,ValueError):self.tall.add((k,layer))
                try:self.ws.fits(k,layer)
                except Blocked as e:self.fit[k,layer]=str(e)
                a,b=self.ws.bounds(k)
                if self.start.at(k)=='table' and a[0]<hi[0]+.024 and b[0]>lo[0]-.024 and a[1]<hi[1]+.070:
                    self.shadow.add((k,layer))
        if hasattr(self.ws,'vacant'):
            from semantic_workspace import RADIUS
            import math
            for d in ('plate','stove'):
                lo,hi=self.ws.bounds(d)
                center=(lo[:2]+hi[:2])/2
                for k in ITEMS:
                    self.near[k,d]={o for o in ITEMS if o!=k and self.start.at(o)=='table' and math.dist(v.pos(o)[:2],center)<RADIUS[k]+RADIUS[o]+.012}
    def obstruction(self,w,k,l):
        d=w.at(k)
        return d=='plate' or (d=='table' and (k,l) in self.shadow)
    def actions(self,w,goals):
        hand=w.contents('hand')
        wanted={k:[] for k in ITEMS}
        doors=set()
        movable=set(hand)
        for op,k,*a in goals:
            if op=='place':
                wanted[k].append(a[0])
            elif op=='stow':
                wanted[k].extend(l for l in DRAWERS if (k,l) not in self.tall and (k,l) not in self.fit)
            elif op=='lift':wanted[k].append('hand')
            elif op=='clear':movable.update(w.contents(k))
            elif op in ('open','close'):doors.add(k)
        for k,targets in wanted.items():
            if not targets:continue
            movable.add(k)
            for d in targets:
                if d in DRAWERS:doors.add(d)
                if d in SLOTS:movable.update(w.contents(d))
                for o in self.near.get((k,d),()):
                    if w.at(o)=='table':movable.add(o)
        doors.update(w.at(k) for k in movable if w.at(k) in DRAWERS)
        if not hand:
            for l in DRAWERS:
                if l in self.fixed or self.fixed.intersection(w.contents(l)):continue
                if l in w.opened:
                    if self.no_close or any((o,l) in self.tall for o in w.contents(l)):continue
                    if any(t in w.opened for t in DRAWERS[:DRAWERS.index(l)]):continue
                    yield 3,('close',l),World(w.loc,w.opened-{l}),'关好抽屉，恢复操作空间'
                elif l in doors and not w.opened:
                    yield 3,('open',l),World(w.loc,w.opened|{l}),'打开操作空间'
        for k in ITEMS:
            if k in self.fixed or k not in movable or (hand and k not in hand):continue
            src=w.at(k)
            if src in (None,'bowl') or (k=='bowl' and w.contents('bowl')):continue
            if src in DRAWERS and src not in w.opened:continue
            if src!='hand' and any(self.obstruction(w,k,l) for l in w.opened):continue
            for d in wanted[k]:
                if src==d or (d=='table' and src=='park'):continue
                if d=='hand':
                    yield 6,('lift',k),w.move(k,d),'拾起并保持'
                    continue
                if d in DRAWERS:
                    if d not in w.opened or (k,d) in self.fit:continue
                    if any((o,d) in self.tall for o in w.contents(d)):continue
                if d in SLOTS and w.contents(d):continue
                if d=='bowl' and (k!='cheese' or w.at('bowl') in DRAWERS):continue
                if d=='plate' and w.opened:continue
                if any(w.at(o)=='table' for o in self.near.get((k,d),())):continue
                yield 8,('place',k,d),w.move(k,d),'满足目标位置'
            if src=='hand' and self.origin and self.origin not in DRAWERS and self.origin!= 'bowl':
                yield 4,('return',k),w.move(k,self.origin),'腾出夹爪'
            if src in ('park','table'):
                if src=='park':continue
                if not any(self.obstruction(w,k,l) for l in doors) and not any(
                    k in self.near.get((o,d),()) for o in ITEMS for d in wanted[o]):continue
            # Reposition an obstruction, or make a temporary space in a cycle.
            if src in DRAWERS or src in ('hand','table'):
                yield 11,('park',k),w.move(k,'park'),'暂放，腾出夹爪或避开遮挡'
            elif 'table' not in wanted[k]:
                yield (9 if src=='plate' else 10),('place',k,'table'),w.move(k,'table'),'腾出'+LABEL[src]
    def solve(self,groups,blocked=()):
        for group in groups:
            for op,k,*a in group:
                if op=='place' and (k,a[0]) in self.fit:raise ValueError(self.fit[k,a[0]])
                if op=='stow' and all((k,l) in self.tall or (k,l) in self.fit for l in DRAWERS):
                    raise ValueError(LABEL[k]+'目前没有既能放入又能关上的抽屉')
                if op=='place' and a[0] in DRAWERS and ('close',a[0]) in group and (k,a[0]) in self.tall:
                    raise ValueError(LABEL[k]+'直立时过高，无法关上'+LABEL[a[0]])
        # Uniform-cost search over scene state and ordered milestones.
        serial=count()
        queue=[(0,next(serial),self.start,0,(),())]
        best={}
        while queue and self.expanded<2500:
            cost,_,w,i,path,ends=heappop(queue)
            while i<len(groups) and all(w.has(g) for g in groups[i]):
                ends+=((len(path)-1,i),)
                i+=1
            if i==len(groups):
                if not path:raise ValueError('当前场景已满足要求')
                r=Route(groups,self.fixed)
                r.expanded=self.expanded
                r.ends=ends
                r.no_close=self.no_close
                for cmd,reason in path:
                    r.append(list(cmd))
                    r.reasons.append(reason)
                for end,idx in ends:
                    r.checkpoints[end]=r.checkpoints.get(end,())+groups[idx]
                return r
            key=(w,i)
            if len(path)>=8 or best.get(key,9)<=len(path):continue
            best[key]=len(path)
            self.expanded+=1
            for price,cmd,nxt,reason in self.actions(w,groups[i]):
                if not path and cmd in blocked:continue
                heappush(queue,(cost+price,next(serial),nxt,i,path+((cmd,reason),),ends))
        if self.fixed:raise ValueError('无法在保持指定物品或抽屉不动的条件下完成任务')
        if any((k,self.start.at(k)) in self.tall for k in ITEMS):
            raise ValueError('抽屉内有过高物品，需先取出才能关上')
        if any(g[0]=='close' for group in groups for g in group):
            raise ValueError('无法安全关上抽屉，请检查物品高度或操作顺序')
        raise ValueError('八步内未找到满足条件的方案，请检查目标冲突、空间或物品状态')
