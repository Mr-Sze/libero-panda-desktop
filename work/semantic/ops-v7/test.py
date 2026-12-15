import sys
sys.path.insert(0,'../work/semantic/ops-v7')
"""Regression tests for task compilation. Run from outputs using the simulator Python."""
from semantic_plan import build_plan
class Fake:
    def __init__(self,held=None,open=(),**where):
        self.ws=self
        self.held=held
        self.origin_surface='table'
        self.open=open
        self.where=where
    def resting_on(self,k):return self.where.get(k,'table')
    def extension(self,l):return .159 if l in self.open else 0
    def bounds(self,k):
        x={'bottle':-.20,'cheese':.02,'bowl':-.10}[k]
        return [x-.05,.12 if k=='cheese' else -.06],[x+.05,.18 if k=='cheese' else .03]
    def drawer_space(self,l,preview):return [-.08,-.165],[.125,-.019],0,0
    def fits(self,k,l):pass
    def check_closing(self,l,contents):
        if 'bottle' in contents:raise ValueError('bottle')
def check(request,raw,expected,**state):
    try:seq=','.join(' '.join(c) for c in build_plan(raw.replace(',','\n'),request,Fake(**state)))
    except ValueError:
        if expected is not None:raise
        seq=None
    assert expected==seq,(request,expected,seq)
    print('PASS',request,seq)
check('将瓶子放在柜子第一层','PLACE bottle top','open top,place bottle top')
check('将瓶子放在柜子第一层','PLACE bottle top','place bottle top',open=['top'])
check('把酒瓶收进第一格','PLACE bottle top','return bottle,open top,place bottle top',held='bottle')
check('把酒瓶放到柜顶','PLACE bottle cabinet','place bottle cabinet')
check('把酒瓶放进第一层','PLACE bowl top',None)
check('把酒瓶放进第一层','PLACE bottle cabinet',None)
check('把酒瓶放进第一层','PLACE bottle middle',None)
check('把酒瓶放进第一层再关上','PLACE bottle top,CLOSE top',None)
check('把酒瓶放进第一层再关上','PLACE bottle top',None)
check('把酒瓶放进第一层，不要关上抽屉','PLACE bottle top','open top,place bottle top')
check('把酒瓶放进第一层，不要关上抽屉','PLACE bottle top,CLOSE top',None)
check('把黑碗放入第一层','PLACE bowl top','park bowl,open top,place bowl top')
check('将第二层的奶酪放回桌上','PLACE cheese table','open middle,place cheese table',cheese='middle')
check('把酒瓶从第1层放到第2层','PLACE bottle middle','park bottle,close top,open middle,place bottle middle',bottle='top',open=['top'])
check('把奶酪放到第二层，再关上','PLACE cheese middle,CLOSE middle','open middle,place cheese middle,close middle')
check('只开第一层，不碰碗','OPEN top','open top')
check('关上第一层','CLOSE top',None,bottle='top',open=['top'])
check('把酒瓶放进抽屉','PLACE bottle top',None)
check('把东西放在架子上','PLACE bottle cabinet',None)
check('把苹果放到盘子上','STOP',None)
check('把酒瓶放在盘子上','PLACE bottle plate','place cheese table,place bottle plate',cheese='plate')
check('把酒瓶放在盘子上，不动奶酪','PLACE bottle plate,KEEP cheese',None,cheese='plate')
check('腾空盘子','CLEAR plate','place cheese table',cheese='plate')
check('腾空盘子，别动奶酪','CLEAR plate,KEEP cheese','place bottle table',bottle='plate')
check('把奶酪和酒瓶互换位置','SWAP cheese bottle','place cheese table,place bottle plate,place cheese stove',cheese='plate',bottle='stove')
check('把奶酪和酒瓶互换位置','SWAP cheese bottle',None)
check('把奶酪收进任意能关上的抽屉','STOW cheese','open top,place cheese top,close top')
check('把奶酪收进任意能关上的抽屉','STOW cheese','place cheese middle,close middle',open=('middle',))
check('把酒瓶收进任意能关上的抽屉','STOW bottle',None)
check('先把奶酪放上盘子，然后把它放到炉灶上','PLACE cheese plate,THEN,PLACE cheese stove','place cheese plate,place cheese stove')
check('把奶酪和酒瓶都放到盘子上','PLACE cheese plate,PLACE bottle plate',None)
check('把奶酪放进第一层后再关好','PLACE cheese top,THEN,CLOSE top','open top,place cheese top,close top')
check('腾空第一层抽屉','CLEAR top','open top,park cheese',cheese='top')
check('拿起酒瓶','LIFT bottle','open top,lift bottle',bottle='top')
check('拿起酒瓶','CLEAR stove',None,bowl='stove')
check('把酒瓶放在盘子上','PLACE bottle plate,KEEP cheese',None)
check('只打开柜子第一层，别动碗','OPEN top,KEEP bowl','open top')
check('把奶酪收进任意能关上的抽屉','STOW cheese','close middle',open=['middle'],cheese='middle')
v=Fake()
plan=build_plan('STOW cheese','把奶酪收进任意能关上的抽屉',v)
alt=plan.retry(v,0)
assert alt==[['open','middle'],['place','cheese','middle'],['close','middle']],alt
print('PASS alternate drawer',alt)
v=Fake(cheese='plate',bottle='stove')
r=build_plan('SWAP cheese bottle','把酒瓶和奶酪互换位置',v)
assert r.retry(v,0)[0]==['place','bottle','table']
print('PASS alternative exchange')
check('拿起酒瓶，在盘子上方停两秒再放下，检查是否放稳','PICK bottle,CARRY bottle plate,WAIT 2,SETDOWN bottle plate,CHECK bottle plate','lift bottle,carry bottle plate,wait 2,setdown bottle plate,check bottle plate')
check('把瓶子移到盘子上方，不要松开','PICK bottle,CARRY bottle plate','lift bottle,carry bottle plate')
check('把瓶子移到盘子上方，不要松开','PICK bottle,CARRY bottle plate,SETDOWN bottle plate',None)
check('抓起酒瓶抬高8厘米，停一秒再放回原位','PICK bottle 8,WAIT 1,SETDOWN bottle table','lift bottle 8,wait 1,return bottle')
check('移到奶酪上方，顺时针转30度，再回到待命位置','ABOVE cheese,YAW -30,HOME','above cheese,yaw -30,home')
check('将瓶子放在柜子第一层','PICK bottle,CARRY bottle top,SETDOWN bottle top','open top,place bottle top')
check('打开炉灶，等待一秒，再关闭炉灶','STOVE on,WAIT 1,STOVE off','stove on,wait 1,stove off')
check('把瓶子放到炉灶上','STOVE on',None)
check('关闭炉灶','STOVE on',None)
check('等待十秒','WAIT 100',None)
check('拿起奶酪','PICK cheese 25',None)
check('拿起苹果','PICK apple',None)
check('转两圈','YAW 720',None)
check('拿起酒瓶','PICK bottle,import os',None)
check('挪动奶酪','OFFSET cheese up 1',None)
check('打开第一层','OPEN top,PICK bowl',None)
check('把夹爪合上','GRIP close','grip close')
check('把奶酪向左挪5厘米','OFFSET cheese left 5','offset cheese left 5')
check('打开第一层抽屉并把黑碗放进去','OPEN top,PICK bowl,CARRY bowl top,SETDOWN bowl top,CLOSE top','park bowl,open top,place bowl top')
check('拿起酒瓶，在第一层上方停2秒再放下','PICK bottle,CARRY bottle top,WAIT 2,SETDOWN bottle top','open top,lift bottle,carry bottle top,wait 2,setdown bottle top')
check('把酒瓶放上酒架','RACK bottle','rack bottle')
check('把酒瓶从酒架上拿下来','RACK bottle',None)
check('把酒瓶放到柜顶','RACK bottle',None)
check('把奶酪收进任意能关上的抽屉，等一秒再回待命位','STOW cheese,THEN,WAIT 1,HOME','open top,place cheese top,close top,wait 1,home')
check('清空盘子，等半秒','CLEAR plate,WAIT 0.5','place cheese table,wait 0.5',cheese='plate')
check('把酒瓶放到第一层后等1秒并检查放置','PICK bottle,CARRY bottle top,SETDOWN bottle top,WAIT 1,CHECK bottle top','open top,place bottle top,wait 1,check bottle top')
check('等一秒','WAIT 2',None)
check('等待2秒再等三秒','WAIT 3,WAIT 2',None)
check('顺时针转30度','YAW 30',None)
check('逆时针转30度','YAW 90',None)
check('逆时针转30度','YAW 30','yaw 30')
r=build_plan('STOW cheese\nWAIT 1\nHOME','把奶酪收进任意能关上的抽屉，等1秒回待命位',Fake())
assert r.retry(Fake(),0)==[['open','middle'],['place','cheese','middle'],['close','middle'],['wait','1'],['home']]
print('PASS retry with terminal steps')
