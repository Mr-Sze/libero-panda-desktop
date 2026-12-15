"""Offline SmolVLA inference over a local pipe. No remote code or dataset access."""
import os, sys, json, time
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'modules'),str(ROOT)]
os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HOME=str(ROOT/'hf'),TOKENIZERS_PARALLELISM='false',OMP_NUM_THREADS='2')
out=sys.stdout
sys.stdout=sys.stderr
import numpy as np
import torch
from safetensors.torch import load_file
from flow import VLAFlowMatching,resize_with_pad,pad_vector
from transformers.modeling_utils import no_init_weights

def send(**data):
    print(json.dumps(data,allow_nan=False),file=out,flush=True)

def load():
    base=ROOT/'smol'
    cfg=SimpleNamespace(**json.loads((base/'config.json').read_text()))
    cfg.vlm_model_name=str(ROOT/'vlm')
    cfg.load_vlm_weights=False
    cfg.compile_model=False
    assert torch.cuda.is_available(), 'CUDA is not available'
    torch.set_num_threads(2)
    with no_init_weights():
        net=VLAFlowMatching(cfg)
    weights={k.removeprefix('model.'):v for k,v in load_file(base/'model.safetensors').items()}
    net.load_state_dict(weights,strict=True,assign=True)
    net=net.eval().to('cuda')
    stats=load_file(next(base.glob('policy_preprocessor*.safetensors')),device='cuda')
    print('strict weights:',len(weights),stats['observation.state.mean'],stats['action.mean'],file=sys.stderr,flush=True)
    return net,stats

@torch.inference_mode()
def predict(net,stats,cmd,images):
    ids=net.vlm_with_expert.processor.tokenizer(cmd['task'].rstrip()+'\n',padding='max_length',max_length=48,truncation=True,return_tensors='pt')
    state=torch.tensor(cmd['state'],device='cuda',dtype=torch.float32).reshape(1,8)
    state=(state-stats['observation.state.mean'])/(stats['observation.state.std']+1e-8)
    frames=torch.from_numpy(images).to('cuda').permute(0,3,1,2).float()/255
    frames=resize_with_pad(frames,512,512)*2-1
    ok=torch.ones(1,dtype=torch.bool,device='cuda')
    act=net.sample_actions([frames[0:1],frames[1:2]],[ok,ok],ids.input_ids.cuda(),ids.attention_mask.bool().cuda(),pad_vector(state,32))
    act=act[0,:10,:7]*stats['action.std']+stats['action.mean']
    if not torch.isfinite(act).all():
        raise ValueError('nonfinite action')
    return act.cpu().numpy()

if __name__=='__main__':
    start=time.perf_counter()
    net,stats=load()
    send(ready=True,gpu=torch.cuda.get_device_name(),seconds=time.perf_counter()-start)
    if '--test' in sys.argv:
        cmd=dict(task='put the bowl on the plate',state=[-.2,0,1.17,3.1,0,0,.04,-.04])
        x=predict(net,stats,cmd,np.zeros((2,256,256,3),np.uint8))
        send(action=x[0].tolist(),peak=torch.cuda.max_memory_allocated())
    else:
        while line:=sys.stdin.buffer.readline():
            cmd=json.loads(line)
            if 'seed' in cmd:torch.manual_seed(cmd['seed'])
            w=cmd['size']
            data=sys.stdin.buffer.read(6*w*w)
            if len(data)!=6*w*w:break
            t=time.perf_counter()
            actions=predict(net,stats,cmd,np.frombuffer(data,dtype='uint8').reshape(2,w,w,3).copy())
            send(actions=actions.tolist(),ms=round(1000*(time.perf_counter()-t)),peak=torch.cuda.max_memory_allocated())

