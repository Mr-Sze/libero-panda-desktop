"""Generate antipodal top-down pinch poses from live MuJoCo collision boxes.
No object names, pre-recorded poses or category offsets are used to rank grasps.
"""
from dataclasses import dataclass
import numpy as np
from scipy.spatial.transform import Rotation as Rot

@dataclass
class Grasp:
    point:np.ndarray
    rotation:np.ndarray
    opening:float
    yaw:float
    score:float

def candidates(ws,object_id,down):
    d,m=ws.d,ws.m
    ids=ws.ids[object_id]
    lo,hi=ws.bounds(object_id)
    span=hi-lo
    mid=(lo+hi)*.5
    mats=d.geom_xmat[ids].reshape(-1,3,3)
    bb=m.geom_aabb[ids]
    xyz=d.geom_xpos[ids]+np.einsum('nij,nj->ni',mats,bb[:,:3])
    half=bb[:,3:]
    width_limit=.074
    # Directional cross-sections. Work in each box's own frame.
    def sections(p,axis):
        local=np.einsum('nji,nj->ni',mats,p-xyz)
        ray=mats.transpose(0,2,1)@axis
        safe=np.where(abs(ray)<1e-9,1.e-10,ray)
        a,b=(-half-local)/safe,(half-local)/safe
        u,w=np.minimum(a,b),np.maximum(a,b)
        left,right=u.max(1),w.min(1)
        merged=[]
        for n in np.argsort(left):
            if left[n]>=right[n]:continue
            l,r=left[n],right[n]
            nl=abs(ray[n,u[n].argmax()])
            nr=abs(ray[n,w[n].argmin()])
            if merged and l<=merged[-1][1]+.001:
                if r>merged[-1][1]:merged[-1][1],merged[-1][3]=r,nr
            else:merged.append([l,r,nl,nr])
        return merged
    # Sample both object-aligned and world-aligned jaw directions.
    angles=list(range(-90,91,15))
    for v in mats[0].T:
        if abs(v[2])<.1:
            angles.append(round(float((np.degrees(np.arctan2(-v[0],v[1]))+90)%180-90),2))
    proposals=[]
    # Keep the palm off the highest surface, fingertip pads inside the section.
    depth=min(.034,max(.006,span[2]*.56))
    for yaw in sorted(set(angles),key=abs):
        rot=Rot.from_euler('z',yaw,degrees=True).as_matrix()@down
        axis=rot[:,0]
        for delta in [0.,-.006,.006,-.012,.012]:
            p=mid.copy()
            p[2]=max(lo[2]+.011,hi[2]-depth+delta)
            if p[2]>hi[2]-.003:continue
            # The physical pad is roughly 4 mm above the grip site.
            for j,(l,r,nl,nr) in enumerate(sections(p+[0,0,.004],axis)):
                width=r-l
                if not .001<width<width_limit or min(nl,nr)<.65:continue
                center=(l+r)/2
                target=p+axis*center
                alignment=(nl+nr)*.5
                # Disfavor a thin edge near its lower end or an unstable tip pinch.
                thickness=min(width/.012,1)
                bias=.3*target[1]-.25*abs(center)
                quality=2*alignment+.3*thickness-.003*abs(yaw)-8*abs(delta)+bias
                if not any(np.linalg.norm(t.point-target)<.003 and abs(yaw-t.yaw)<4 for t in proposals):
                    proposals.append(Grasp(target,rot,width,yaw,quality))
    return sorted(proposals,key=lambda g:-g.score)

