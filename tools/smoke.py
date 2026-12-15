"""Use only the current checkout. Run the GPU models sequentially."""
import argparse
import gc
import os
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT/'outputs')
sys.path.insert(0, str(ROOT/'outputs'))
from panda import Panda, np, get_libero_path
from vla_sim import Scene, Policy
from semantic_plan import Planner, build_plan, state, Route
from semantic_motion import Driver
from panda_ops import preview

def test_dual():
    sim = Panda(dual=True)
    try:
        sim.step()
        assert len(sim.env.robots)==2 and all(np.isfinite(sim.tip(i)).all() for i in range(2))
        print('PASS dual Panda')
    finally:
        sim.close()

def test_task(scene, use_qwen):
    driver = Driver(scene)
    if use_qwen:
        text = '把酒瓶放进第一层抽屉，等两秒，检查酒瓶是否在第一层'
        model = Planner()
        try:
            print(model.ready)
            raw = model.plan(text, state(driver), scene.frames()[0].tobytes())['plan']
        finally:
            model.close()
    else:
        text, raw = '把奶酪放入黑碗', 'PICK cheese\nCARRY cheese bowl\nSETDOWN cheese bowl'
    plan = build_plan(raw, text, driver)
    print(text, raw, plan, sep='\n')
    expected = [op for _,op in preview(plan, driver.held)]
    actual = []
    driver.on_op = lambda i,op:actual.append(op)
    for i, command in enumerate(plan):
        cycles = sum(1 for _ in driver.operate(command))
        if isinstance(plan, Route):
            plan.verify(driver, i)
        print(command, cycles, state(driver))
    assert actual==expected and driver.held is None
    if use_qwen:
        assert driver.ws.drawer_region('bottle','top') and driver.upright('bottle')
        assert ['wait','2'] in plan and ['check','bottle','top'] in plan
    else:
        assert scene.check()
    print('PASS', len(actual), 'primitives, preview and execution agree')

def test_smol(scene):
    policy = Policy()
    try:
        result = policy.infer(scene,scene.frames())
        actions = np.asarray(result['actions'])
        assert actions.shape==(10,7) and np.isfinite(actions).all()
        scene.step(actions[0])
        print('PASS SmolVLA two-camera inference:',actions.shape)
    finally:
        policy.close()

if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', nargs='?', default='full', choices=['full','core','smol','qwen'])
    mode = parser.parse_args().mode
    assert Path(get_libero_path('assets')).resolve().is_relative_to(ROOT)
    test_dual()
    gc.collect()
    scene = Scene(0,1)
    try:
        assert scene.overview().shape==(600,800,3)
        if mode in ('full','smol'):
            test_smol(scene)
        if mode=='full':
            scene.close()
            scene=Scene(0,1)
        if mode!='smol':
            test_task(scene,mode!='core')
    finally:
        scene.close()
