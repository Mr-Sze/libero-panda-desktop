"""Auditable motion primitives for the single simulated Panda.

Only this module connects a validated operation to contact motion. Each
transaction owns its grasp, surface and handle frames. No eval or state writes.
"""
from semantic_motion import DOWN, R, LAYERS, LABEL, Blocked, MotionError, np, direction
from semantic_workspace import Surface

NAMES=dict(RACK_IK='求解酒架放置姿态',TILT='倾斜运送',SEAT='对准酒架挡边',RACK_EXIT='离开酒架',RACK_CHECK='验证酒瓶与酒架接触',EDGE='接近空盘边沿',SLIDE='跟踪盘心并推盘',PLATE_CHECK='撤回并检查炉前区域',LOCATE='读取目标与支撑面',SITE='选择落点',APPROACH='预抓取接近',DESCEND='下降到抓点',
 CLAMP='闭合夹爪',RAISE='抬升并确认夹持',TRANSPORT='持物搬运',LOWER='对准并下降',
 RELEASE='松爪',WITHDRAW='撤离',VERIFY='检查落点及稳定性',HANDLE='接近把手',HOOK='钩住把手',
 PULL='拉出',PUSH='推回',UNHOOK='脱离把手',SLIDE_CHECK='检查开度与内容物',
 ABOVE='空爪悬停',MOVE='相对移动',GRIP='控制空爪',HOME='回待命位',BYPASS='避障演示',
 WAIT='定时保持',YAW='旋转腕部',CHECK='检查条件',DIAL='接近炉灶旋钮',PINCH='夹住旋钮',
 TWIST='旋转旋钮',LEAVE='松开并离开旋钮',POWER_CHECK='核对炉灶状态')
PICK=('LOCATE','APPROACH','DESCEND','CLAMP','RAISE')
DROP=('LOWER','RELEASE','WITHDRAW','VERIFY')
def expand(c,held):
    verb=c[0]
    if verb in ('open','close'):
        return ('HANDLE',)+(('HOOK','PULL') if verb=='open' else ('PUSH',))+('UNHOOK','SLIDE_CHECK')
    if verb=='rack':return (() if held else PICK)+('RACK_IK','TILT','SEAT','RELEASE','RACK_EXIT','RACK_CHECK')
    if verb=='push':return ('EDGE','SLIDE','PLATE_CHECK')
    if verb=='stove':return ('DIAL','PINCH','TWIST','LEAVE','POWER_CHECK')
    if verb=='lift':return PICK
    if verb in ('place','near','park','return','carry','setdown','offset'):
        return ('SITE',)+(() if held else PICK)+('TRANSPORT',)+(() if verb=='carry' else DROP)
    if verb in ('above','move','grip','home','bypass','wait','yaw','check'):return (verb.upper(),)
    raise Blocked('未知元操作')
def preview(plan,held):
    rows=[]
    for i,cmd in enumerate(plan):
        for op in expand(cmd,held):
            rows.append((i,op))
        if cmd[0]=='lift':held=cmd[1]
        if cmd[0] in ('rack','place','near','park','return','setdown','offset'):held=None
    return rows
def powered(v,on):
    return bool(v.a.env._eval_predicate(['turnon' if on else 'turnoff','flat_stove_1']))
def check(v,k,d):
    if k=='stove':return powered(v,d=='on')
    if k in LAYERS:return v.extension(k)>(.048 if k=='bottom' else .14) if d=='open' else v.extension(k)<.008
    if k=='grip':return v.held is None if d=='empty' else v.held==d
    if v.held==k or v.ws.resting_on(k)!=d:return False
    return v.upright(k) and (d not in LAYERS or v.ws.drawer_region(k,d))
def site_for(v,c):
    verb,k,*args=c
    if verb=='return':return v.return_site(k)
    if verb=='park':
        if args==['flank']:return v.ws.destination(k,'table',np.array([.075,.17]))
        return v.ws.parking(k)
    if verb=='near':
        axis,ref,cm=args
        xy=v.target(ref)+direction(axis)*int(cm)*.01
        return v.ws.destination(k,'table',xy)
    if verb=='offset':
        axis,cm=args
        return v.ws.destination(k,'table',v.pos(k)+direction(axis)*int(cm)*.01)
    dest=args[0]
    if dest in LAYERS and not check(v,dest,'open'):raise Blocked('需要先拉开'+LABEL[dest])
    return v.ws.destination(k,dest)

BOUNDARY=object()
def execute(v,cmd):
    verb,k,*args=cmd if len(cmd)>1 else [cmd[0],None]
    v._note=''
    v.setpoint=None
    v.controller='待命'
    v.result=''
    if v.held and verb not in ('move','wait','check','rack','place','carry','setdown','return','park','near'):
        raise Blocked('请先放下手里的物品')
    if verb=='rack':
        if v.held not in (None,'bottle'):raise Blocked('需要先放下手中物品')
        if v.ws.resting_on('bottle')=='rack' and not v.held:raise Blocked('酒瓶已在酒架上')
        if not v.held and v.ws.resting_on('bottle')!='table':raise Blocked('请先把酒瓶放回桌面再上架')
        if any(v.extension(l)>.02 for l in LAYERS):raise Blocked('请先关好抽屉')
    if verb in ('return','setdown','carry') and k!=v.held:raise Blocked('没有夹持指定物品')
    if verb in ('place','carry','return','setdown','park','near') and v.held and k!=v.held:
        raise Blocked('夹持物与任务不一致')
    if verb=='place' and not v.held and v.ws.resting_on(k)==args[0]:
        if not check(v,k,args[0]):raise Blocked('物品状态需要复查')
        v.result=LABEL[k]+'已在'+LABEL[args[0]]
        return
    if verb in ('open','close'):
        opening=verb=='open'
        contents=v.ws.drawer_contents(k)
        if not opening:v.ws.check_closing(k,contents)
        if check(v,k,verb):return
        if any(v.extension(l)>.02 for l in LAYERS[:LAYERS.index(k)]):raise Blocked('上层抽屉阻挡了把手')
    if verb=='stove':
        on=k=='on'
        if powered(v,on):
            v.result='炉灶已处于目标状态'
            return
        center=v.a.data.body('flat_stove_1_button').xpos.copy()
        a=float(v.a.data.joint('flat_stove_1_button').qpos[0])
        def turn(angle):return R.from_euler('z',angle).as_matrix()@DOWN
        def dial(p,r,n=35):return v.servo(p,r,n=n,dwell=5,speed=.48)
    ops=expand(cmd,v.held)
    for index,op in enumerate(ops):
        v.primitive=op
        if getattr(v,'on_op',None):v.on_op(index,op)
        if op=='SITE':
            v.note=NAMES[op]
            site=site_for(v,cmd)
        elif op=='LOCATE':
            v.note=NAMES[op]
            cm=int(args[0]) if verb=='lift' and args else (6 if v.pos(k)[2]>1.08 else 11)
        elif op=='APPROACH':origin,pick=yield from v.approach_pick(k,cm)
        elif op=='DESCEND':yield from v.descend_pick(pick)
        elif op=='CLAMP':yield from v.clamp_pick(pick)
        elif op=='RAISE':yield from v.raise_pick(k,origin,pick,cm)
        elif op=='TRANSPORT':
            site,target=yield from v.transfer(k,site)
            v.verify_hold()
            if np.linalg.norm(v.pos(k)[:2]-site.xy)>.018:raise Blocked('未能到达目标上方，保持夹持')
        elif op=='LOWER':landing=yield from v.lower_drop(k,site,target)
        elif op=='RELEASE':
            if verb=='rack':
                v.note='在挡边上方松爪'
                v.closed=False
                yield from v.servo(v.tip().copy(),rot,n=35,dwell=35)
                v.held=None
            else:yield from v.release_drop()
        elif op=='WITHDRAW':yield from v.withdraw_drop(k,landing)
        elif op=='VERIFY':yield from v.verify_drop(k,site)
        elif op=='HANDLE':
            v.note='接近抽屉'
            yield from v.retreat()
            h=yield from v.approach_handle(k)
        elif op=='HOOK':yield from v.hook_handle(h)
        elif op=='PULL':yield from v.pull_handle(k,h)
        elif op=='PUSH':yield from v.push_handle(k,h)
        elif op=='UNHOOK':yield from v.disengage(h)
        elif op=='SLIDE_CHECK':
            v.note=NAMES[op]
            v.verify_slide(k,opening)
            if any(not check(v,item,k) for item in contents):raise MotionError('物品在抽屉移动后未放稳')
        elif op=='WAIT':
            v.note='保持姿态 '+k+' 秒'
            p,r=v.tip().copy(),v.ori().copy()
            n=round(float(k)*v.a.env.control_freq)
            for _ in v.servo(p,r,n=n,dwell=n):
                v.verify_hold()
                yield
        elif op=='YAW':
            v.note='腕部水平旋转 '+k+'°'
            old=v.rotation
            rot=R.from_euler('z',int(k),degrees=True).as_matrix()@v.ori()
            v.rotation=rot
            try:yield from v.move(v.tip().copy(),.30,exact=True)
            except Blocked:
                v.rotation=old
                raise
            if R.from_matrix(rot@v.ori().T).magnitude()>.06:raise MotionError('腕部未转到指定角度')
        elif op=='CHECK':
            v.note=NAMES[op]
            if not check(v,k,args[0]):raise Blocked('检查未通过，已取消后续操作')
            v.result='条件检查通过'
        elif op=='RACK_IK':
            v.note=NAMES[op]
            yield from v.move([-.24,-.064,1.31],.36)
            pre,target,rot,local=rack_pose(v)
        elif op in ('TILT','SEAT'):
            v.note=NAMES[op]
            j=v.joints
            j.rack_tilt=True
            v.controller='关节跟踪'
            v.setpoint=pre if op=='TILT' else target
            try:
                for _ in j.go(v.setpoint,rot,.30,attached='bottle',exact=True):
                    slip=np.linalg.norm(v.tip()-v.pos('bottle')-v.ori()@local)
                    if slip>.021 or v.a.width(0)<.002:raise MotionError('倾斜时酒瓶滑动')
                    yield
            except Blocked as ex:raise MotionError('酒架倾斜路径受阻') from ex
            finally:j.rack_tilt=False
        elif op=='RACK_EXIT':
            v.note=NAMES[op]
            yield from v.servo(v.tip()+[0,.018,.093],rot,n=25)
            v.rotation=DOWN
            yield from v.servo([-.24,-.03,1.28],DOWN,n=66,dwell=60)
        elif op=='RACK_CHECK':
            v.note=NAMES[op]
            last=v.pos(k)
            yield from v.servo(v.tip().copy(),DOWN,n=15,dwell=15)
            if (np.linalg.norm(last-v.pos(k))>.004 or not v.ws.touches(k,'rack')
                or not v.a.env._eval_predicate(['on','wine_bottle_1','wine_rack_1_top_region'])):
                raise MotionError('酒瓶未在酒架上放稳')
            v.result='酒瓶已在酒架上放稳'
        elif op=='EDGE':
            v.note=NAMES[op]
            if any(v.extension(l)>.02 for l in LAYERS) or any(v.ws.resting_on(o)=='plate' for o in ('bottle','cheese','bowl')):
                raise Blocked('需要空盘并关好抽屉')
            bystanders={o:v.pos(o) for o in ('cheese','bowl','bottle')}
            goal=v.a.data.site('main_table_stove_front_region').xpos.copy()[:2]
            p=v.pos('plate')[:2]
            if v.a.env._eval_predicate(['on','plate_1','main_table_stove_front_region']):
                v.result='盘子已在炉灶前'
                return
            if p[1]>.04 or p[0]<.015:raise Blocked('当前盘子位置不适合从后沿推入')
            axis=(goal-p)/np.linalg.norm(goal-p)
            # Approach past the cabinet side when the plate is near the drawers.
            edge=axis.copy()
            if p[1]-axis[1]*.098 < -.105:
                edge[1]=np.clip((p[1]+.115)/.098,.45,.9)
                edge[0]=-np.sqrt(1-edge[1]**2)
            base=p-edge*.098
            v.closed=True
            v.rotation=DOWN
            yield from v.transit(p,1.165)
            rot=R.from_euler('x',-34 if p[1] < -.02 else -26,degrees=True).as_matrix()@R.from_euler('z',-85,degrees=True).as_matrix()@DOWN
            yield from v.servo([*base,1.11],rot,n=80,speed=.48)
            yield from v.servo([*base,.915],rot,n=80,speed=.32)
            if np.linalg.norm(v.tip()-[*base,.915])>.019:raise MotionError('无法接近盘沿')
        elif op=='SLIDE':
            v.note=NAMES[op]
            z=.913
            straight_finish=False
            for _ in range(110):
                p=v.pos('plate')[:2]
                if np.linalg.norm(p-goal)<.014 or p[1]>=goal[1]-.002:break
                axis=(goal-p)/np.linalg.norm(goal-p)
                if -.017<p[1]<=.055 and z>.910:
                    rot=R.from_euler('x',-26,degrees=True).as_matrix()@R.from_euler('z',-85,degrees=True).as_matrix()@DOWN
                if (p[1]>.055 or (p[1]>.027 and p[0]<goal[0]+.010)) and z>.910:
                    v.note='更换推盘接触点'
                    yield from v.servo([*v.tip()[:2],1.08],rot,n=32)
                    rot=DOWN
                    # Center both fingertips on the rim for a straight final push.
                    straight_finish=abs(p[0]-goal[0])<.012
                    base=p-axis*.094
                    if straight_finish:base[0]=p[0]-.004
                    base[1]=max(base[1],-.052)
                    yield from v.servo([*base,1.11],rot,n=64)
                    yield from v.servo([*base,.914],rot,n=64,speed=.3)
                    if abs(v.tip()[2]-.914)>.02:raise MotionError('无法重新接触盘沿')
                    z=.909
                    v.note=NAMES[op]
                dest=p-axis*.061
                if z<.910 and straight_finish:dest[0]=p[0]-.006
                yield from v.servo([*dest,z],rot,n=3,dwell=3,speed=.12,straight=True)
        elif op=='PLATE_CHECK':
            v.note=NAMES[op]
            yield from v.servo([*v.tip()[:2],1.14],rot,n=32)
            v.closed=False
            yield from v.servo(v.tip().copy(),DOWN,n=18,dwell=15)
            if not v.a.env._eval_predicate(['on','plate_1','main_table_stove_front_region']):
                raise Blocked('盘子未进入炉前目标区')
            if any(np.linalg.norm(v.pos(o)-start)>.01 or not v.upright(o) for o,start in bystanders.items()):
                raise MotionError('推盘时其他物品发生移动')
            v.result='盘子已推到炉灶前'
        elif op=='DIAL':
            v.note=NAMES[op]
            v.closed=False
            yield from v.retreat()
            yield from dial(center+[0,0,.22],turn(a),90)
            yield from dial(center+[0,0,.032],turn(a))
            if np.linalg.norm(v.tip()-(center+[0,0,.032]))>.025:raise MotionError('旋钮未对准')
        elif op=='PINCH':
            v.note=NAMES[op]
            v.closed=True
            yield from dial(center+[0,0,.032],turn(a))
            if not .012<v.a.width(0)<.05:raise MotionError('未夹住旋钮')
        elif op=='TWIST':
            v.note=NAMES[op]
            for b in np.linspace(a,(1.0 if on else -.28),14):
                yield from dial(center+[0,0,.032],turn(b),5)
            if not on:yield from dial(center+[0,0,.032],turn(-.24),10)
        elif op=='LEAVE':
            v.note=NAMES[op]
            v.closed=False
            yield from dial(center+[0,0,.034],turn(b if on else -.32))
            yield from dial(center+[.014,0,.13],turn(b if on else -.07))
            yield from dial([-.29,.16,1.16],DOWN)
            v.rotation=DOWN
        elif op=='POWER_CHECK':
            v.note=NAMES[op]
            if not powered(v,on):raise Blocked('炉灶旋钮没有达到目标开关状态')
            v.result='炉灶已'+('打开' if on else '关闭')
        else:yield from v.basic(cmd)
        if getattr(v,'pause_ops',False):yield BOUNDARY

def rack_pose(v):
    # The neck is pinched off-center. Predict the bottom by rotating the live grasp offset.
    j=v.joints
    site=v.a.data.site('wine_rack_1_top_region').xpos.copy()
    local=v.ori().T@(v.tip()-v.pos('bottle'))
    j.rack_tilt=True
    try:
        for angle in (48,44,39,34,29):
            for yaw in (0,-75,75,-90,90):
                tilt=R.from_euler('x',angle,degrees=True).as_matrix()
                rot=tilt@R.from_euler('z',yaw,degrees=True).as_matrix()@v.rotation
                target=site+[0,-.018,.040]+rot@local
                pre=target+[0,.08,.022]
                if min(pre[1],target[1])<-.31 or max(pre[2],target[2])>1.347:continue
                j.sync(attached='bottle')
                path=j.path(j.live.qpos[:7].copy(),pre,rot,True)
                if path is not None and j.path(path[-1],target,rot,True) is not None:
                    return pre,target,rot,local
    finally:j.rack_tilt=False
    raise Blocked('没有找到可达的酒架放置姿态，保持夹持')
