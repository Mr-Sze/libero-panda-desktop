"""Local interactive workstation. Launch with run.cmd or python control.py."""
import os
os.environ['PYGAME_HIDE_SUPPORT_PROMPT']='1'
os.environ['OPENBLAS_NUM_THREADS']='1'
import pygame as pg
import numpy as np
import mujoco as mj
from functools import lru_cache
from panda import Panda, TASKS
import sys

W,H,V,BAR = 1240,760,926,62
BG,PANEL,TEXT,SUB,EDGE = '#101922','#162330','#eef5fd','#a8becf','#344452'
ACC = ('#45dfc8','#ff956c','#9bbbf9')
FONT = os.path.join(os.environ.get('WINDIR','C:/Windows'),'Fonts','msyh')

@lru_cache(None)
def font(size,bold):
    return pg.font.Font(FONT+('bd' if bold else '')+'.ttc',size)


class Desk:
    def __init__(self,dual=False):
        pg.display.init()
        pg.font.init()
        icon_path=os.path.join(os.path.dirname(__file__),'Panda.ico')
        if os.path.isfile(icon_path):
            from PIL import Image
            with Image.open(icon_path) as icon:
                icon_rgba=icon.convert('RGBA').resize((64,64),Image.Resampling.LANCZOS)
                pg.display.set_icon(pg.image.fromstring(icon_rgba.tobytes(),icon_rgba.size,'RGBA'))
        pg.display.set_caption('LIBERO   /   Franka Panda')
        self.canvas=pg.Surface((W,H))
        self.cam=mj.MjvCamera()
        self.sel=0
        self.running=True
        self.buttons=[]
        self.mouse=(-1,-1)
        self.drag=False
        self.tap=set()
        self.sim=None
        dw,dh=pg.display.get_desktop_sizes()[0]
        scale=min(1.,(dw-50)/W,(dh-95)/H)
        self.window=pg.display.set_mode((int(W*scale),int(H*scale)),pg.RESIZABLE)
        self.fit()
        self.load(dual,0)

    def load(self,dual,task):
        self.window.fill(BG)
        im=font(21,True).render('正在加载  LIBERO  /  Panda …',True,TEXT)
        self.window.blit(im,im.get_rect(center=self.rect.center))
        pg.display.flip()
        pg.event.pump()
        if self.sim:
            self.renderer.close()
            self.sim.close()
        self.sim=Panda(dual,task)
        self.sim.model.vis.headlight.ambient[:]=.45
        self.sel=0
        self.renderer=mj.Renderer(self.sim.model,height=H-BAR,width=V)
        self.view()
        self.target=None
        self.zgoal=None
        self.tap.clear()
        self.drag=False

    def fit(self):
        w,h=self.window.get_size()
        s=min(w/W,h/H)
        self.rect=pg.Rect(0,0,max(1,int(s*W)),max(1,int(s*H)))
        self.rect.center=w//2,h//2

    def logical(self,pos):
        return ((pos[0]-self.rect.x)*W/self.rect.w,(pos[1]-self.rect.y)*H/self.rect.h)

    def view(self,top=False):
        self.cam.lookat[:]=[0,0,.955 if top else 1.10]
        self.cam.azimuth=270
        self.cam.elevation=-89.9 if top else -46
        self.cam.distance=1.33 if top else (1.99 if self.sim.dual else 1.73)

    @property
    def selected(self):
        return [0,1] if self.sel==2 else [self.sel]

    def action(self,key):
        a=self.sim
        if key in ('1','2','3','tab','r','x','q','e'):
            self.zgoal=None
        if key in ('raise_arm','lower_arm'):
            heights=np.array([a.tip(i)[2] for i in self.selected])
            if key=='raise_arm':
                self.zgoal=np.where(heights<1.043,1.045,heights+.050)
            else:
                self.zgoal=np.minimum(heights,.910)
            self.zticks=85
        elif key=='f':
            self.zgoal=.910 if self.sim.tip(self.selected[0])[2]>1.0 else 1.045
            self.zticks=85
        elif key=='escape':
            self.running=False
        elif key in ('1','2','3','tab') and a.dual:
            self.sel=(1 if self.sel==0 else 0) if key=='tab' else int(key)-1
            self.target=None
        elif key=='r':
            self.target=None
            a.reset()
        elif key=='v':
            self.view(self.cam.elevation>-88)
        elif key=='c':
            self.view()
        elif key=='m':
            self.load(not a.dual,a.task)
        elif key in ('n','b'):
            self.load(a.dual,(a.task+(1 if key=='n' else -1))%len(TASKS))
        elif key=='space':
            new=not all(a.closed[i] for i in self.selected)
            for i in self.selected:
                a.closed[i]=new
        elif key=='x':
            self.target=None
        elif key in 'wasdqejlikuo' and len(key)==1:
            self.tap.add(key)

    def axes(self):
        cameras=self.renderer.scene.camera
        c=cameras[0]
        pos=(c.pos+cameras[1].pos)/2
        f=(H-BAR)*c.frustum_near/(c.frustum_top-c.frustum_bottom)
        return pos,c.forward,c.up,np.cross(c.forward,c.up),f

    def project(self,xyz):
        pos,forward,up,right,f=self.axes()
        ray=xyz-pos
        k=f/max(.01,ray@forward)
        return round(V/2+k*(ray@right)),round((H+BAR)/2-k*(ray@up))

    def click_scene(self,p):
        if self.sel==2:
            return
        a=self.sim
        pos,forward,up,right,f=self.axes()
        ray=forward+((p[0]-V/2)*right+((H+BAR)/2-p[1])*up)/f
        if ray[2]>=-.01:
            return
        pt=(pos+ray*(.90-pos[2])/ray[2])[:2]
        best=19
        for name in ['cream_cheese_1_pos','akita_black_bowl_1_pos','plate_1_pos','wine_bottle_1_pos']:
            item=a.obs[name]
            if a.closed[self.sel] and np.linalg.norm(item-a.tip(self.sel))<.065:
                continue
            dist=np.linalg.norm(np.subtract(self.project(item),p))
            if dist<best:
                pt=item[:2].copy()
                best=dist
        if abs(pt[0])<=.5 and abs(pt[1])<=.6:
            self.target=pt
            self.ttl=85

    def events(self):
        for e in pg.event.get():
            if e.type==pg.QUIT:
                self.running=False
            elif e.type==pg.WINDOWSIZECHANGED:
                self.fit()
            elif e.type==pg.KEYDOWN:
                self.action(pg.key.name(e.key))
            elif e.type==pg.MOUSEWHEEL and self.mouse[0]<V:
                self.cam.distance=np.clip(self.cam.distance*.91**e.y,.77,2.65)
            elif e.type==pg.MOUSEBUTTONDOWN:
                p=self.logical(e.pos)
                if e.button==1:
                    for rect,key in self.buttons:
                        if rect.collidepoint(p):
                            self.action(key)
                            break
                    else:
                        if 0<p[0]<V and BAR<p[1]<H-65:
                            self.click_scene(p)
                if e.button==3 and p[0]<V:
                    self.drag=True
            elif e.type==pg.MOUSEBUTTONUP and e.button==3:
                self.drag=False
            elif e.type==pg.MOUSEMOTION and self.drag:
                self.cam.azimuth-=e.rel[0]*.35
                self.cam.elevation=np.clip(self.cam.elevation-e.rel[1]*.3,-89.9,-12)
            elif e.type==pg.WINDOWFOCUSLOST:
                self.drag=False
                self.target=None
                self.zgoal=None
                self.tap.clear()
        self.mouse=self.logical(pg.mouse.get_pos())

    def advance(self):
        keys=pg.key.get_pressed()
        def hit(c):
            return int(c in self.tap or keys[ord(c)])
        axis=np.deg2rad(self.cam.azimuth)
        f=np.array([np.cos(axis),np.sin(axis)])
        right=np.array([f[1],-f[0]])
        slow=keys[pg.K_LSHIFT] or keys[pg.K_RSHIFT]
        vel=np.zeros((self.sim.n,6))
        move=f*(hit('w')-hit('s'))+right*(hit('d')-hit('a'))
        tilt=f*(hit('l')-hit('j'))+right*(hit('i')-hit('k'))
        if move.any():
            self.target=None
        for i in self.selected:
            vel[i,:2]=move
            vel[i,2]=hit('e')-hit('q')
            vel[i,3:5]=tilt*.55
            vel[i,5]=(hit('u')-hit('o'))*.55
        vel*=.12 if slow else .56
        if self.zgoal is not None:
            self.zticks-=1
            dz=self.zgoal-np.array([self.sim.tip(i)[2] for i in self.selected])
            if self.zticks<=0 or np.max(abs(dz))<.0015 or hit("e") or hit("q"):
                self.zgoal=None
            else:
                vel[self.selected,2]=np.clip(dz*11,-.50,.50)
        if self.target is not None:
            delta=self.target-self.sim.tip(self.sel)[:2]
            self.ttl-=1
            if np.linalg.norm(delta)<.0018 or self.ttl<=0:
                self.target=None
            else:
                vel[self.sel,:2]=np.clip(delta*10,-.55,.55)
        self.tap.clear()
        self.sim.step(vel)

    def label(self,text,x,y,size=16,color=TEXT,bold=False,anchor='midleft'):
        img=font(size,bold).render(text,True,color)
        self.canvas.blit(img,img.get_rect(**{anchor:(x,y)}))

    def box(self,rect,color,rad=8,width=0):
        pg.draw.rect(self.canvas,color,rect,width,border_radius=rad)

    def button(self,x,y,w,h,key,title,active=False,tint=None):
        rect=pg.Rect(x,y,w,h)
        hover=rect.collidepoint(self.mouse)
        accent=tint or ACC[self.sel]
        self.box(rect,accent if active else ('#395268' if hover else '#233545'))
        if hover:
            self.box(rect,accent,8,1)
        self.label(title,*rect.center,15,BG if active else TEXT,active,'center')
        self.buttons.append((rect,key))

    def draw(self):
        a=self.sim
        s=self.canvas
        s.fill(BG)
        label,button=self.label,self.button
        color=ACC[self.sel]
        x=V+21
        self.buttons=[]
        eye=self.selected[0]
        r=self.renderer
        r.update_scene(a.data,camera=f'robot{eye}_eye_in_hand',scene_option=a.opt)
        rect=mj.MjrRect(0,0,272,158)
        eye_img=np.empty((158,272,3),dtype=np.uint8)
        mj.mjr_render(rect,r.scene,r._mjr_context)
        mj.mjr_readPixels(eye_img,None,rect,r._mjr_context)
        r.update_scene(a.data,camera=self.cam,scene_option=a.opt)
        rgb=r.render()
        s.blit(pg.image.frombuffer(rgb,(V,H-BAR),'RGB'),(0,BAR))
        s.set_clip((0,BAR,V,H-BAR-65))
        for i in range(a.n):
            p=a.tip(i)
            u,v=self.project(p)
            if i in self.selected:
                pg.draw.circle(s,ACC[i],(u,v),13,2)
                tx,ty=self.project([*p[:2],.902])
                pg.draw.circle(s,BG,(tx,ty),6,2)
                pg.draw.circle(s,ACC[i],(tx,ty),4)
            if a.dual:
                self.box((u-11,v-64,23,23),ACC[i] if i in self.selected else BG,6)
                label('AB'[i],u,v-53,14,BG if i in self.selected else TEXT,True,'center')
        if self.target is not None:
            tx,ty=self.project([*self.target,.902])
            pg.draw.circle(s,color,(tx,ty),10,2)
            pg.draw.line(s,color,(tx-5,ty),(tx+5,ty),2)
            pg.draw.line(s,color,(tx,ty-5),(tx,ty+5),2)
        s.set_clip(None)
        self.box((0,0,W,BAR),BG,0)
        self.box((V,BAR,W-V,H-BAR),PANEL,0)
        self.box((23,19,7,23),ACC[0],3)
        self.box((34,25,7,17),ACC[1],3)
        label('LIBERO',54,30,22,TEXT,True)
        label('Franka Panda',157,32,17,SUB)
        label('自定义双臂' if a.dual else '标准单臂',321,32,15,color,True)
        button(V-318,13,102,36,'v','俯视   V' if self.cam.elevation>-88 else '侧视   V')
        button(V-206,13,94,36,'c','视角   C')
        button(V-102,13,85,36,'r','重置   R')
        label('手动控制',x,31,19,TEXT,True)
        button(W-164,13,143,36,'m','切到单臂   M' if a.dual else '切到双臂   M')
        if a.dual:
            for j,title in enumerate(['1   A 臂','2   B 臂','3   双臂']):
                button(x+j*94,81,84,39,str(j+1),title,j==self.sel,ACC[j])
        else:
            label('Panda    /    7 轴机械臂',x,100,16,TEXT,True)
            pg.draw.circle(s,color,(W-78,100),4)
            label('就绪',W-64,100,14,color)
        label('腕部相机'+('    ·    '+'AB'[eye]+' 臂' if a.dual else ''),x,148,14,SUB)
        label(f'开度  {a.width(eye)*1000:.0f} mm',W-22,148,14,color,False,'midright')
        s.blit(pg.image.frombuffer(eye_img[::-1].tobytes(),(272,158),'RGB'),(x,168))
        label('距桌面',x,348,14,SUB)
        label(f'{(a.tip(eye)[2]-.90)*1000:.0f} mm',W-22,348,15,TEXT,True,'midright')
        button(x,373,72,43,'raise_arm','↑ 上升')
        button(x+80,373,72,43,'lower_arm','↓ 下降')
        button(x+160,373,112,43,'space','松开  Space' if all(a.closed[i] for i in self.selected) else '夹紧  Space',True)
        for k,(left,right) in enumerate([('W A S D','平面移动'),('Q  /  E','下降 / 上升'),('F','低位 / 抬起'),
                ('I K  /  J L','俯仰 / 翻滚'),('U  /  O','水平旋转'),('Shift','按住慢移'),
                ('左键  /  X','平移到点 / 停止'),('右键拖动  /  滚轮','旋转 / 缩放')]):
            y=439+31*k
            if self.sel==2 and k==6:
                left,right='鼠标定位','单臂选中时可用'
            label(left,x,y,15,TEXT,True)
            label(right,W-23,y,14,SUB,False,'midright')
        self.box((x,682,272,1),EDGE,0)
        label('Tab  切换机械臂' if a.dual else '点击桌面可平移夹爪',x,719,14,SUB)
        label('Esc  退出',W-23,719,14,SUB,False,'midright')
        self.box((0,H-65,V,65),BG,0)
        label(f'GOAL   {a.task+1:02d} / 10',22,H-33,16,ACC[0],True)
        self.box((153,H-44,1,23),EDGE,0)
        label(TASKS[a.task][1],173,H-33,18,TEXT,True)
        label('完成' if a.success else ('移动中' if self.target is not None or self.zgoal is not None else '进行中'),V-279,H-33,15,ACC[0] if a.success else SUB)
        button(V-211,H-51,93,37,'b','上一项  B')
        button(V-108,H-51,92,37,'n','下一项  N')
        if self.rect.size==(W,H):
            self.window.blit(s,self.rect)
        else:
            self.window.fill(BG)
            self.window.blit(pg.transform.smoothscale(s,self.rect.size),self.rect)
        pg.display.flip()

    def run(self):
        clock=pg.time.Clock()
        self.draw()
        while self.running:
            clock.tick(20)
            self.events()
            self.advance()
            self.draw()

    def close(self):
        self.renderer.close()
        self.sim.close()
        pg.quit()


if __name__=='__main__':
    app=Desk('--dual' in sys.argv)
    try:
        app.run()
    finally:
        app.close()




