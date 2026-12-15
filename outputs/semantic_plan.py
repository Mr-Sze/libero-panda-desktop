"""Validate the 9B model output before displaying or dispatching actions."""
from semantic_backend import Planner, ROOT, BASE
import re
from semantic_workspace import Blocked,DRAWERS
NAMES=dict(top='第一层抽屉',middle='第二层抽屉',bottom='第三层抽屉',cheese='奶酪',bowl='黑碗',plate='盘子',bottle='酒瓶',stove='炉灶',cabinet='柜顶',table='桌面',left='向左',right='向右',up='向上',down='向下',forward='向前',back='向后')
def describe(c):
    if c[0]=='bypass':return '绕过酒瓶，到达另一侧'
    if c[0]=='home':return '回到待命位置'
    v,k,*a=c
    if v=='grip':return '张开夹爪' if k=='open' else '合拢夹爪'
    if v=='push':return '把空盘推到炉灶前'
    if v=='rack':return '将酒瓶倾斜放上酒架'
    if v=='wait':return '保持姿态 '+k+' 秒'
    if v=='yaw':return ('顺时针' if int(k)<0 else '逆时针')+'旋转 '+str(abs(int(k)))+'°'
    if v=='stove':return ('打开' if k=='on' else '关闭')+'炉灶'
    if v=='check':return '核对 '+NAMES.get(k,'夹爪')+' · '+{**NAMES,'empty':'空爪','open':'打开','closed':'关闭','on':'开启','off':'关闭'}.get(a[0],a[0])
    obj=NAMES[k]
    if v=='carry':return '持'+obj+'移至'+NAMES[a[0]]+'上方'
    if v=='setdown':return '将'+obj+'放稳在'+NAMES[a[0]]
    if v=='offset':return '把'+obj+NAMES[a[0]]+'挪 '+a[1]+' 厘米'
    if v=='park':return '将'+obj+('移至推盘通道外' if a else '暂放到桌面空位')
    if v=='lift':return '拿起'+obj+('约 '+a[0]+' 厘米' if a else '')+'并保持'
    if v=='return':return '将'+obj+'放回原位'
    if v=='open':return ('部分拉开' if k=='bottom' else '拉开')+obj
    if v=='close':return '关上'+obj
    if v=='above':return '移至'+obj+('把手前' if k in ('top','middle','bottom') else '上方')
    if v=='move':return obj+'移动 '+a[0]+' 厘米'
    if v=='place':return '把'+obj+('放进' if a[0] in ('bowl',*DRAWERS) else '放到')+NAMES[a[0]]+('上' if a[0] in ('plate','stove') else '')
    if v=='near':return obj+'放到'+NAMES[a[1]]+NAMES[a[0]][1:]+'方 '+a[2]+' 厘米'
def validate(raw,text,held=None):
    if re.search(r'酒架|架子|wine rack',text,re.I):raise ValueError('斜酒架没有已验证的放置姿态，可指定柜顶或抽屉')
    if raw.strip().upper()=='STOP':raise ValueError('未识别完整目标，请指定物品和位置，例如把酒瓶放进第一层')
    loc='cheese|bowl|plate|stove|bottle'
    layer='top|middle|bottom'
    grammar=rf'(?:home|lift (?:bottle|cheese|bowl)(?: (?:[5-9]|1[0-5]))?|return (?:bottle|cheese|bowl)|grip (?:open|close)|(?:open|close) (?:{layer})|above (?:{loc}|{layer}|cabinet)|place (?:cheese bowl|(?:cheese|bowl|bottle) (?:plate|stove|table|cabinet|{layer}))|move (?:up|down|left|right|forward|back) (?:[1-9]|1[0-9]|20)|near (?:cheese|bowl|bottle) (?:left|right|forward|back) (?:{loc}) (?:[5-9]|[12][0-9]|30))'
    plan=[]
    initial=held
    # An omitted object in a standalone placement request refers to the gripper contents.
    implicit=bool(held and re.fullmatch(
        r'\s*(?:请|帮我|然后|再|接着|现在|就|直接|把它|将它|把这个|把它给我|把手里的东西)*'
        r'(?:放|摆|搁)(?:在|到|回|上|至)?(?:柜子|柜顶|柜子顶|柜子顶部|柜子的顶部|桌子|桌面|桌|盘子|白盘|碟子|炉灶|灶台|黑碗|碗)(?:上面|上|里|里面)?[。！.! ]*'
        r'|\s*(?:put|place|set) (?:it |this )?(?:on|in) (?:top of )?(?:the )?(?:cabinet|table|plate|stove|bowl)[.! ]*',text,re.I))
    for line in raw.lower().strip().splitlines():
        line=' '.join(line.split())
        if not line:continue
        line=re.sub(r'\b(?:small blue box|blue box|cream cheese)\b','cheese',line)
        line=line.replace('black bowl','bowl').replace('wine bottle','bottle')
        line=re.sub(r'\b(?:cabinet[_ ]?top|top of (?:the )?cabinet|cabinet_roof|cupboard)\b','cabinet',line)
        if implicit and line.startswith('place ') and len(line.split())==3:
            line='place '+initial+' '+line.split()[-1]
        if not re.fullmatch(grammar,line):raise ValueError('无法完整执行，请明确动作和物品')
        c=line.split()
        if c[0]=='near' and c[1]==c[3]:raise ValueError('请指定两个不同物品')
        if held and c[0]=='lift' and c[1]==held and len(c)==2:continue
        if c[0] in ('place','near'):
            if plan and plan[-1]==['lift',c[1]]:plan.pop()
            held=None
        if c[0]=='lift':held=c[1]
        if c[0]=='return':
            if held!=c[1]:raise ValueError('夹爪里没有'+NAMES[c[1]])
            held=None
        plan.append(c)
    if not plan and initial:raise ValueError('已经夹住'+NAMES[initial]+'，可直接说“放到柜顶”')
    if re.search(r'(?:放|搁|搬|摆|移到)[^，。；,;]{0,8}(?:柜顶|柜子上(?!层)|柜子顶|柜子的顶|柜子最上面|柜的顶部)|(?:put|place|set).*?on (?:top of )?(?:the )?cabinet',text,re.I) and not re.search('抽屉|drawer|上方',text,re.I):
        if not any(c[0]=='place' and c[-1]=='cabinet' for c in plan):
            raise ValueError('没有识别出柜顶放置步骤，请说“把酒瓶放到柜顶”等')
    if not 1<=len(plan)<=6:raise ValueError('一次请安排 1 到 6 个动作')
    if re.search('不要|不碰|别碰|不动|不要动|别动|do not|don.t|without',re.sub(r'(?:不要|别|不用|无需)(?:再)?关(?:上|闭|好)?(?:抽屉|柜子)?','',text),re.I) and any(c[0] in ('place','near','lift') for c in plan):
        raise ValueError('含否定限制，请将搬运指令单独输入')
    if re.search('抽屉|柜|层|格|drawer|cabinet',text,re.I) and any(c[0] in ('place','near','lift') for c in plan) and not re.search('放|搁|搬|摆|移|抓|拿|举|抬|提|收|装|塞|存|取|转|换|挪|清|腾|lift|pick|put|place|move|set',text,re.I):
        raise ValueError('发现额外搬运动作，已拦截')
    if any(c[0] in ('open','close') for c in plan) and not re.search(r'抽屉|柜|格|层|屉|drawer|cabinet|推回|关上|拉开|拉出',text,re.I):
        raise ValueError('计划含未指定的抽屉操作，请重述')
    return plan
def state(driver):
    objects=[k+(' inside drawer ' if driver.ws.resting_on(k) in DRAWERS else ' on ')+(driver.ws.resting_on(k) or 'unknown') for k in ('bottle','cheese','bowl') if k!=driver.held]
    return ('holding '+driver.held if driver.held else 'empty gripper')+', '+', '.join(objects)+', '+', '.join(k+(' open' if driver.extension(k)>.025 else ' closed') for k in ('top','middle','bottom'))
MOVABLE=('bottle','cheese','bowl')
LEVEL=(r'第?[1一]([层格]|个抽屉)|最?上[面边]?(?:那一?)?[层格]|顶层|(?:first|top) drawer',
       r'第?[2二两]([层格]|个抽屉)|中间?([层格]|那层)|(?:second|middle) drawer',
       r'第?[3三]([层格]|个抽屉)|最?下[面边]?(?:那一?)?[层格]|底层|(?:third|bottom) drawer')
def ground(goals,text,v):
    # Refuse mismatched levels, omitted requested closing, or a hallucinated extra grasp.
    levels=[k for k,p in zip(DRAWERS,LEVEL) if re.search(p,text,re.I)]
    names=[k for k,p in zip(MOVABLE,('瓶|bottle','奶酪|蓝色?小?盒|cheese','碗|bowl')) if re.search(p,text,re.I)]
    transfers=[c for c in goals if c[0] in ('place','lift','near','return')]
    if transfers and not names and v.held and transfers[0][1]!=v.held:
        raise ValueError('计划与夹持物品不一致，请指定物品')
    if len(names)==1 and any(c[1]!=names[0] for c in transfers) and not v.held:
        raise ValueError('计划中的物品与要求不一致，已拦截')
    if levels and not any(c[-1] in DRAWERS for c in goals) and transfers and len(levels)==1 and re.search(r'从|拿出|取出|取回|里的|from ',text,re.I):
        obj=transfers[0][1]
        if not v.held and v.ws.resting_on(obj)!=levels[0]:
            raise ValueError(NAMES[levels[0]]+'里没有'+NAMES[obj])
    if len(levels)==1:
        layer=levels[0]
        if any(c[-1] in DRAWERS and c[-1]!=layer for c in goals):
            raise ValueError('抽屉层数识别不一致，请重新描述')
        if re.search(r'(?:放|收|存|装|塞|搁|摆|移到|换到|put|place)[^，。；,;]{0,18}(?:'+LEVEL[DRAWERS.index(layer)]+')',text,re.I) and not re.search(r'(?:从|取出|拿出|取回|拿回|from)',text,re.I):
            if not any(c[0]=='place' and c[2]==layer for c in goals):
                raise ValueError('未识别到放入'+NAMES[layer]+'的目标，请明确物品')
        if re.search(r'里面的东西|里的东西|里面的物品|里的物品',text) and not names:
            contents=v.ws.drawer_contents(layer)
            if len(contents)!=1 or not transfers or transfers[0][1]!=contents[0]:
                raise ValueError('无法唯一确定抽屉内的目标，请直接指定物品')
    if any(c[0]=='place' and c[-1] in DRAWERS for c in goals) and not levels:
        raise ValueError('请指定抽屉层数，从上往下数第一、第二或第三层')
    if any(c[0]=='place' and c[-1]=='cabinet' for c in goals) and not re.search(r'柜|cabinet|cupboard',text,re.I):
        raise ValueError('未指定柜顶，已拦截')
    if re.search('别关|不要关|不用关|无需关|保持打开',text):
        if any(c[0]=='close' for c in goals):raise ValueError('计划与保持打开要求冲突')
    elif re.search('关上|关好|关回|关掉|关闭|推回|再关|close .*drawer',text,re.I) and not any(c[0]=='close' for c in goals):
        raise ValueError('计划缺少关抽屉步骤，请指定层数和操作顺序')

class TaskPlan:
    """Forward-simulate supports, open drawers and one free hand before committing."""
    def __init__(self,v,text):
        self.v,self.ws,self.text=v,v.ws,text
        self.held=v.held
        self.origin=getattr(v,'origin_surface',None)
        self.on={k:v.ws.resting_on(k) if k!=v.held else None for k in MOVABLE}
        self.opened={l for l in DRAWERS if v.extension(l)>(.048 if l=='bottom' else .14)}
        self.steps=[]
        self.parked=set()
    def add(self,*args):
        self.steps.append(list(args))
        if len(self.steps)>8:raise ValueError('含准备动作超过八步，请拆成两次执行')
    def free(self):
        if self.held:
            self.add('return',self.held)
            self.on[self.held]=self.origin
            self.held=None
    def contents(self,l):
        return [k for k in MOVABLE if self.on[k]==l]
    def access(self,l,opening=True):
        if (l in self.opened)==opening:return
        self.free()
        if not opening:
            if re.search('别关|不要关|不用关|无需关|保持打开',self.text):raise ValueError('需要先关上'+NAMES[l]+'，与要求冲突')
            self.ws.check_closing(l,self.contents(l))
        for upper in DRAWERS[:DRAWERS.index(l)]:
            if upper in self.opened:self.access(upper,False)
        if opening:
            for lower in DRAWERS[DRAWERS.index(l)+1:]:
                if lower in self.opened:self.access(lower,False)
            self.add('open',l)
            self.opened.add(l)
        else:
            self.add('close',l)
            self.opened.remove(l)
    def park(self,k):
        if self.held and self.held!=k:self.free()
        if self.held!=k and self.on[k] in DRAWERS:self.access(self.on[k])
        self.add('park',k)
        self.held=None
        self.on[k]='table'
        self.parked.add(k)
    def obstructed(self,k,l):
        if k in self.parked or self.on[k] not in ('table','plate'):return False
        lo,hi,*_=self.ws.drawer_space(l,True)
        a,b=self.ws.bounds(k)
        return a[0]<hi[0]+.024 and b[0]>lo[0]-.024 and a[1]<hi[1]+.070
    def goal(self,c):
        action=c[0]
        if action in ('open','close'):
            self.access(c[1],action=='open')
            return
        if action=='return':
            if self.held!=c[1]:raise ValueError('手中没有指定物品')
            self.free()
            return
        if action not in ('place','near','lift'):
            if self.held and action!='move':raise ValueError('请先指定手中物品的放置位置')
            self.add(*c)
            return
        k=c[1]
        dest=c[2] if action=='place' else None
        if self.held and k!=self.held:self.free()
        if action=='lift' and self.held==k:raise ValueError('已经夹住'+NAMES[k]+'，可用向上移动调整高度')
        if dest and self.on[k]==dest and k not in self.parked:return
        if self.on[k]=='bowl' or (k=='bowl' and self.contents('bowl')):
            raise ValueError('目前无法单独夹取碗内物品或搬运装有物品的碗')
        if dest in ('plate','stove','bowl') and self.contents(dest):
            raise ValueError(NAMES[dest]+'已有物品，请先腾空')
        if dest in DRAWERS:
            self.ws.fits(k,dest)
            if dest not in self.opened and self.held:
                if self.origin in DRAWERS:self.park(k)
                else:self.free()
            if self.on[k] in DRAWERS and self.on[k]!=dest:self.park(k)
            if self.obstructed(k,dest):
                if dest in self.opened:self.access(dest,False)
                self.park(k)
            self.access(dest)
        elif self.on[k] in DRAWERS:self.access(self.on[k])
        elif self.held!=k:
            for l in tuple(self.opened):
                if self.obstructed(k,l):self.access(l,False)
        self.add(*c)
        if action=='lift':
            self.origin=self.on[k]
            self.held=k
            self.on[k]=None
        else:
            self.held=None
            self.on[k]=dest or 'table'
            self.parked.discard(k)
def direct_plan(goals,text,v):
    try:
        task=TaskPlan(v,text)
        for c in goals:task.goal(c)
        if not task.steps:raise ValueError('当前场景已满足要求')
        return task.steps
    except Blocked as ex:raise ValueError(str(ex)) from ex

from panda_goals import Search,Route,expand,observe
SPECIAL={'clear','swap','stow','keep'}
OBJ_PAT={'bottle':r'(?:葡萄酒|酒)?瓶子?|(?:wine )?bottle','cheese':r'奶酪|蓝色?小?盒子?|cheese','bowl':r'黑?碗|(?:black )?bowl'}
DEST_PAT={'plate':'盘|碟|plate','stove':'炉|灶|stove|burner','cabinet':'柜顶|柜子上|柜子顶|cabinet',**dict(zip(DRAWERS,LEVEL))}
def protected(text):
    fixed=set()
    for k,pat in {**OBJ_PAT,**dict(zip(DRAWERS,LEVEL))}.items():
        name='(?:'+pat+')'
        if re.search(r'(?:(?:不要|别|不用|不能|不要去|不能去|不)(?:去)?(?:碰|移动|动|挪|拿|碰到)|(?:do not|don.t|without) (?:touch(?:ing)?|mov(?:e|ing)) (?:the )?)\s*'+name+
                     '|'+name+r'(?:保持|留在原地)?不动',text,re.I):fixed.add(k)
    return fixed

def goal_plan(raw,text,v):
    # Split language-level goal groups. Only validated tokens reach the search.
    if not raw.strip() or raw.strip().upper()=='STOP':
        raise ValueError('未识别完整目标，请说明物品和希望达到的状态')
    fixed=protected(text)
    groups=[[]]
    regular=[]
    special=[]
    for line in raw.strip().lower().splitlines():
        c=line.split()
        if not c:continue
        if c==['then']:
            if not groups[-1]:raise ValueError('请明确先后顺序')
            groups.append([])
            continue
        if c[0] in SPECIAL:
            op=c[0]
            if op=='keep':
                if len(c)!=2 or c[1] not in fixed:raise ValueError('请明确哪些物品不能移动')
                continue
            if op=='clear':
                if (len(c)!=2 or c[1] not in DEST_PAT or not re.search(DEST_PAT[c[1]],text,re.I)
                    or not re.search('腾|清|空|移走|拿走|收走|clear|empty|remove',text,re.I)):
                    raise ValueError('请明确需要腾空的位置')
            if op=='swap':
                if (len(c)!=3 or c[1]==c[2] or any(k not in MOVABLE or not re.search(OBJ_PAT[k],text,re.I) for k in c[1:])
                    or not re.search('互换|对调|交换|调换|换个?位置|swap|exchange|switch',text,re.I)):
                    raise ValueError('请明确要交换的两个物品')
            if op=='stow':
                if (len(c)!=2 or c[1] not in MOVABLE or not re.search(OBJ_PAT[c[1]],text,re.I)
                    or not re.search('收纳|收好|收起来|任意|随便|能关|关得上|合适|均可|都行|stow|any drawer|put away',text,re.I)
                    or any(re.search(p,text,re.I) for p in LEVEL)):
                    raise ValueError('请指明抽屉层数，或说“收进任意能关上的抽屉”')
            special.append(c)
        else:regular.append(' '.join(c))
        groups[-1].append(c)
    if not groups[-1] or sum(map(len,groups))>6:raise ValueError('一次请指定一到六个目标')
    if re.search('互换|对调|交换|调换|swap|exchange',text,re.I) and not any(c[0]=='swap' for c in special):
        raise ValueError('没有识别出完整的交换目标，请指定两件物品')
    if re.search('清空|腾空|clear the|empty the',text,re.I) and not any(c[0]=='clear' for c in special):
        raise ValueError('缺少清空目标，已停止规划')
    if re.search('别关|不要关|不用关|无需关|保持打开',text) and any(c[0]=='stow' for c in special):
        raise ValueError('收纳会关抽屉，请明确层数并要求保持打开')
    # Remove only recognized protection clauses for legacy command validation.
    clean=text
    for k in fixed:
        pat=OBJ_PAT.get(k,DEST_PAT.get(k))
        clean=re.sub(r'(?:(?:不要|别|不用|不能|不)(?:去)?(?:碰到|碰|移动|动|挪|拿)|(?:do not|don.t|without) (?:touch(?:ing)?|mov(?:e|ing)) (?:the )?)\s*(?:'+pat+r')|(?:'+pat+r')(?:保持|留在原地)?不动','',clean,flags=re.I)
    no_close=bool(re.search('别关|不要关|不用关|无需关|保持打开',text))
    if special and re.search('不要|别动|不准|禁止|别清|do not|without',clean,re.I):
        raise ValueError('还有未识别的限制条件，请分开描述')
    if regular:
        goals=validate('\n'.join(regular),clean,v.held)
        ground(goals,clean,v)
        for c in goals:
            if c[0]=='place' and c[2] in ('plate','stove') and not re.search(DEST_PAT[c[2]],clean,re.I):
                raise ValueError('未指定'+NAMES[c[2]]+'，请核对放置目标')
        if len(groups)>1 and not re.search(r'然后|接着|再|先|最后|之后|随后|完了|接下来|\bthen\b|\bafter\b|\bbefore\b',clean,re.I):
            groups=[[c for group in groups for c in group]]
        if any(c[0] not in ('place','open','close','lift') or (c[0]=='lift' and len(c)>2) for c in goals):
            if special or fixed:raise ValueError('请将手动位移与受约束的任务分开执行')
            return direct_plan(goals,text,v)
        if goals!=[c for g in groups for c in g if c[0] not in SPECIAL]:
            if special:raise ValueError('目标存在重复或歧义，请重述')
            groups=[goals]
    if len(groups)==1 and len(groups[0])>1 and re.search(r'然后|接着|再|先.+后|\bthen\b',text,re.I):
        groups=[[c] for c in groups[0]]
    search=Search(v,fixed,no_close)
    targets=expand(groups,search.start)
    route=search.solve(targets)
    route.no_close=no_close
    return route

# Language-facing operations are parsed as data, never executable code.
SITES=(*DRAWERS,'table','stove','plate','cabinet','bowl')
ITEM='(?:bottle|cheese|bowl)'
SITE='(?:'+'|'.join(SITES)+')'
LAYER='(?:top|middle|bottom)'
HORIZONTAL='(?:left|right|forward|back)'
PATTERNS=(r'rack bottle',r'push plate',
    rf'(?:pick|lift) {ITEM}(?: (?:[5-9]|1[0-5]))?',
    rf'(?:place|carry|setdown) {ITEM} {SITE}',rf'return {ITEM}',
    rf'(?:open|close) {LAYER}',rf'above (?:{ITEM}|{LAYER}|stove|plate|cabinet)',
    r'move (?:up|down|left|right|forward|back) (?:[1-9]|1[0-9]|20)',
    r'grip (?:open|close)',r'home',r'stove (?:on|off)',
    r'wait (?:0\.[1-9]|[1-9](?:\.[0-9])?|10(?:\.0)?)',r'yaw [+-]?(?:[1-9]|[1-8][0-9]|90)',
    rf'check (?:{ITEM} {SITE}|grip (?:{ITEM}|empty)|{LAYER} (?:open|closed)|stove (?:on|off))',
    rf'near {ITEM} {HORIZONTAL} (?:{ITEM}|plate|stove) (?:[5-9]|[12][0-9]|30)',
    rf'offset {ITEM} {HORIZONTAL} (?:[3-9]|1[0-9]|20)',
    rf'keep {ITEM}',rf'swap {ITEM} {ITEM}',rf'stow {ITEM}',rf'clear (?:{LAYER}|plate|stove|cabinet)',r'then')
class Script(list):
    pass

def build_plan(raw,text,v):
    if raw.strip().upper()=='STOP':raise ValueError('未识别完整任务或包含不支持的操作')
    lines=[' '.join(line.lower().split()) for line in raw.splitlines() if line.strip()]
    if not 1<=len(lines)<=24:raise ValueError('请把任务拆成较短的指令')
    for i,line in enumerate(lines):
        if not any(re.fullmatch(rule,line) for rule in PATTERNS):
            raise ValueError(f'第 {i+1} 行元操作或参数无效，未执行')
    seq=[line.split() for line in lines]
    # A requested open-and-fill does not authorize an extra close. Keep a
    # requested close, including its order, and drop only a spurious suffix.
    if (len(seq)>1 and seq[-1][0]=='close' and not re.search('关|推回|合上|close|shut',text,re.I)
        and any(c[0] in ('place','setdown') and c[2]==seq[-1][1] for c in seq)):
        seq.pop()
        if seq[-1]==['then']:seq.pop()
    if (seq and seq[0][0]=='open' and any(c[0] in ('place','setdown') and c[2]==seq[0][1] for c in seq)
        and not re.search(r'先|然后|再|\bthen\b',text,re.I) and ['then'] not in seq):
        # Access will be scheduled after staging any object hidden by the open drawer.
        if not any(c[0] in ('wait','check','move','yaw') for c in seq):seq.pop(0)
    if re.search(r'不要松开|不要放下|别松开|保持夹持|without releasing',text,re.I):
        if any(c[0] in ('setdown','place','return','near','offset') for c in seq):
            raise ValueError('计划包含放下动作，与保持夹持冲突')
        text=re.sub(r'不要松开|不要放下|别松开|保持夹持|without releasing','',text,flags=re.I)
    if re.search(r'原位|原来的位置|original position',text,re.I):
        if seq[-1][0] in ('setdown','place') and seq[-1][2]=='table':
            k=seq[-1][1]
            seq[-1]=['return',k]
            if len(seq)>1 and seq[-2]==['carry',k,'table']:del seq[-2]
        if not any(c[0]=='return' for c in seq):raise ValueError('没有明确放回原位的动作')
    if sum(c[0]=='swap' for c in seq)>1:raise ValueError('请指定一次交换')
    if any(c[0]=='push' for c in seq) and len(seq)>1:
        raise ValueError('推盘需要现场检查通道，请单独输入推盘要求')
    if any(c[0]=='rack' for c in seq):
        if not re.search('酒架|酒瓶架|wine rack',text,re.I) or not re.search('瓶|bottle',text,re.I):
            raise ValueError('请明确要把酒瓶放上酒架')
        if v.held not in (None,'bottle') or any(v.extension(l)>.02 for l in DRAWERS):
            raise ValueError('请先放下其他物品并关好抽屉')
        if not v.held and v.ws.resting_on('bottle')!='table':raise ValueError('请先把直立酒瓶放到桌面')
        if seq not in ([['rack','bottle']],[['pick','bottle'],['rack','bottle']]) or re.search('不要|别放|拿下|取下|取出|remove|from',text,re.I):
            raise ValueError('目前只支持把桌上的直立酒瓶放上酒架')
        return Script([['rack','bottle']])
    if re.search('酒架|架子|wine rack',text,re.I):raise ValueError('请单独输入“把酒瓶放上酒架”')
    for c in seq:
        if c[0] in ('pick','lift','place','near','offset','carry','setdown') and not (
                v.held==c[1] or re.search(OBJ_PAT[c[1]],text,re.I) or re.search(r'里面的东西|里的东西|里面的物品|里的物品',text)):
            raise ValueError('未指定要搬运的'+NAMES[c[1]]+'，已停止')
    if any(c[0]=='stove' for c in seq):
        if not re.search(r'灶|炉|火|stove|burner',text,re.I) or not re.search('打开|开启|开火|点火|关|熄|开炉|开灶|turn|switch',text,re.I):
            raise ValueError('未明确要求转动炉灶旋钮')
        for c in seq:
            if c==['stove','on'] and not re.search('开|点火|turn on|switch on',text,re.I):raise ValueError('未要求开炉灶')
            if c==['stove','off'] and not re.search('关|熄|turn off|switch off',text,re.I):raise ValueError('未要求关炉灶')
    if re.search(r'(?:停留|等待|停|等|悬停|保持).{0,6}秒|\bwait\b',text,re.I) and not any(c[0]=='wait' for c in seq):
        raise ValueError('缺少等待动作，请指定 0.1 至 10 秒')
    if re.search('检查|确认是否|verify|check ',text,re.I) and not any(c[0]=='check' for c in seq):
        raise ValueError('未识别出要检查的条件')
    digits={'半':.5,**dict(zip('一二三四五六七八九十',range(1,11))),'两':2}
    times=re.findall(r'(\d+(?:\.\d+)?|[半一二两三四五六七八九十])\s*(?:秒|seconds?\b|secs?\b)',text,re.I)
    waits=[float(c[1]) for c in seq if c[0]=='wait']
    if waits and not re.search(r'秒|等|停|wait|second',text,re.I):raise ValueError('未要求等待')
    if times and waits!=[digits[t] if t in digits else float(t) for t in times]:
        raise ValueError('等待时间与指令不符，请用数字指定每次等待的秒数')
    for c in seq:
        if c[0]=='yaw':
            clockwise=re.search(r'(?<!逆)顺时针|(?<!counter)(?<!counter-)\bclockwise\b',text,re.I)
            reverse=re.search(r'逆时针|counter[- ]?clockwise|anticlockwise',text,re.I)
            if bool(clockwise)!=bool(reverse) and (int(c[1])<0)!=bool(clockwise):
                raise ValueError('旋转方向与要求不一致')
            angles=re.findall(r'(\d+)\s*(?:度|°|degrees?\b)',text,re.I)
            if len(angles)==1 and abs(int(c[1]))!=int(angles[0]):raise ValueError('旋转角度与要求不一致')
    # Normalize complete transfers into goals to enable obstacle clearing, scheduling and search.
    normalized=[]
    i=0
    while i<len(seq):
        c=seq[i]
        if c[0]=='pick':c=['lift',*c[1:]]
        if (c[0]=='carry' and i+1<len(seq) and seq[i+1]==['setdown',*c[1:]]):
            c=['place',*c[1:]]
            i+=1
        if c[0]=='setdown':c=['place',*c[1:]]
        if c[0]=='place' and normalized and normalized[-1]==['lift',c[1]]:normalized.pop()
        normalized.append(c)
        i+=1
    custom={'push','carry','wait','yaw','check','offset','stove'}
    # A wait or assertion after a completed goal should not disable state search.
    end=len(normalized)
    while end and normalized[end-1][0] in ('wait','check','then','home'):
        end-=1
    prefix=normalized[:end]
    tail=[c for c in normalized[end:] if c[0]!='then']
    if (prefix and tail and all(c[0] in SPECIAL|{'open','close','place','then'} for c in prefix)
        and any(c[0] not in ('keep','then') for c in prefix)):
        if ['home'] in tail and not re.search('待命|回位|归位|回家|home|standby',text,re.I):
            raise ValueError('未要求返回待命位置')
        route=goal_plan('\n'.join(' '.join(c) for c in prefix),text,v)
        return route.finish_with(tail)
    if not any(c[0] in custom for c in normalized):
        plan=goal_plan('\n'.join(' '.join(c) for c in normalized),text,v)
    else:
        try:plan=ordered(seq,text,v)
        except Blocked as ex:raise ValueError(str(ex)) from ex
    return plan

def ordered(seq,text,v):
    """Compile ordered motion and assertion clauses, carrying symbolic state across them."""
    if any(c[0] in SPECIAL for c in seq) or re.search('别动|不要|不碰|不能|禁止|不许|别开|do not|without',text,re.I):
        raise ValueError('请将带限制的整理目标与逐步控制分开输入')
    task=TaskPlan(v,text)
    carry=None
    for idx,c in enumerate(seq):
        op=c[0]
        if op=='then':continue
        if op=='check':
            task.add(*c)
            continue
        if op=='wait':
            if not re.search(r'秒|等|停|wait|second',text,re.I):raise ValueError('未要求等待')
            task.add(*c)
            continue
        if op=='push':
            if not re.search('盘|plate',text,re.I) or not re.search('炉|灶|stove',text,re.I) or not re.search('推|push',text,re.I):raise ValueError('请明确推盘的目标')
            if task.held or task.opened or task.contents('plate'):raise ValueError('请先腾空盘子、放下手里物品并关好抽屉')
            import numpy as np
            p=v.pos('plate')[:2]
            goal=v.a.data.site('main_table_stove_front_region').xpos.copy()[:2]
            axis=goal-p
            for item in ('bowl','cheese','bottle'):
                if task.on[item]!='table':continue
                delta=v.pos(item)[:2]-p
                distance=np.linalg.norm(delta-axis*np.clip(delta@axis/max(axis@axis,1e-8),0,1))
                if distance<.17:
                    if item=='cheese':
                        task.ws.destination(item,'table',np.array([.075,.17]))
                        task.add('park',item,'flank')
                    else:task.park(item)
            task.add(*c)
            continue
        if op=='stove':
            if task.held:raise ValueError('转旋钮需要空爪，请先指定物品放置位置')
            task.add(*c)
            continue
        if op=='yaw':
            if not re.search('转|旋|偏航|rotate|yaw|turn',text,re.I):raise ValueError('未要求旋转')
            if task.held:raise ValueError('单独旋腕目前只支持空爪')
            task.add(*c)
            continue
        if op in ('pick','lift','carry','place','setdown','near','offset','return'):
            k=c[1]
            if k!=v.held and not re.search(OBJ_PAT[k],text,re.I):raise ValueError('未指明需要操作的'+NAMES[k])
        if op in ('pick','lift'):
            if task.held:raise ValueError('手中已有物品，无法再次抓取')
            # Reserve access before occupying the only gripper. Respect barriers
            # such as an explicit wait, even when opening is implicit.
            next_target=next((a for a in seq[idx+1:] if a[0] not in ('wait','check','then')),None)
            if next_target and next_target[0]=='carry' and next_target[1]==k:
                dest=next_target[2]
                if dest in DRAWERS and task.on[k]!=dest:
                    if task.on[k] in DRAWERS:task.park(k)
                    if task.obstructed(k,dest):
                        if dest in task.opened:task.access(dest,False)
                        task.park(k)
                    task.access(dest)
            task.goal(['lift',*c[1:]])
        elif op in ('carry','place','setdown'):
            dest=c[2]
            if dest=='bowl' and k!='cheese':raise ValueError('当前只有奶酪可放入空碗')
            if dest in DEST_PAT and not re.search(DEST_PAT[dest],text,re.I):raise ValueError('未指定'+NAMES[dest])
            if op!='place' and task.held!=k:raise ValueError('需要先抓住'+NAMES[k])
            if op=='place' and not task.held:
                task.goal(c)
                continue
            if task.held!=k:raise ValueError('手中物品和指令不一致')
            if dest in DRAWERS:
                task.ws.fits(k,dest)
                if dest not in task.opened:raise ValueError('请在抓取前先打开'+NAMES[dest])
            if dest in ('bowl','plate','stove') and task.contents(dest):raise ValueError('请先腾空'+NAMES[dest])
            if op=='carry':
                carry=dest
                task.add(*c)
            else:
                if carry and carry!=dest:raise ValueError('搬运与放置位置不一致，请明确目标')
                task.add('setdown',k,dest)
                task.on[k]=dest
                task.held=carry=None
        elif op=='offset':
            if task.held or task.on[k]!='table':raise ValueError('仅支持空爪挪动桌面物品')
            task.add(*c)
        else:
            if op in ('open','close') and not re.search(DEST_PAT[c[1]],text,re.I):
                raise ValueError('请明确抽屉层数')
            if op=='near' and c[1]==c[3]:raise ValueError('不能以目标本身为参照')
            if op=='return':carry=None
            task.goal(c)
    if not task.steps:raise ValueError('目标已满足')
    return Script(task.steps)
