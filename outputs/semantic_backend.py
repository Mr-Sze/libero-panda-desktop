"""Local Qwen3.5-9B vision planner using a private, short-lived llama.cpp process."""
from pathlib import Path
import os,io,base64,http.client,json,re,secrets,socket,subprocess,time,atexit
from PIL import Image
BASE=Path(__file__).resolve().parent.parent/'work'
ROOT=BASE/'semantic'
Q9=ROOT/'q9'
SERVER=Q9/'llama'/'llama-server.exe'
MODEL='Qwen3.5-9B-Q4_K_M.gguf'
AI='Qwen3.5-9B'
LOCAL='127.0.0.1'

class Planner:
    def __init__(self):
        self.p=None
        self.log=(Q9/'server.log').open('wb')
        self.token=secrets.token_hex(32)
        self.env={**os.environ,'LLAMA_API_KEY':self.token}
        try:
            self.launch()
        except BaseException:
            self.close()
            raise
        atexit.register(self.close)
    def launch(self):
        for f in (SERVER,Q9/MODEL,Q9/'mmproj-F16.gguf'):
            if not f.is_file():raise FileNotFoundError(str(f))
        # Reuse the device map verified on this laptop. Invalidate it on driver changes.
        cache=Q9/'devices.json'
        free=4900
        key=''
        try:
            result=subprocess.check_output(['nvidia-smi','--query-gpu=name,driver_version,memory.free','--format=csv,noheader,nounits'],timeout=6,creationflags=subprocess.CREATE_NO_WINDOW)
            key,mb=result.decode().splitlines()[0].rsplit(',',1)
            free=int(mb)
        except Exception:pass
        try:
            saved=json.loads(cache.read_text(encoding='utf-8-sig'))
            devices=saved['devices'] if key and saved['key']==key else ''
        except (ValueError,OSError,KeyError):devices=''
        if not devices:
            info=subprocess.run([str(SERVER),'--list-devices'],cwd=Q9,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,timeout=130)
            devices=info.stdout.decode(errors='replace')
            if key and 'NVIDIA' in devices:cache.write_text(json.dumps(dict(key=key,devices=devices)),encoding='utf8')
        self.log.write(devices.encode())
        card=re.search(r'(Vulkan\d+):\s*(NVIDIA [^\r\n]+?)\s*\(\d+ MiB',devices)
        name=card[2].strip() if card else 'CPU'
        layers=min(32,max(0,(free-1700)//130))
        modes=[(card[1],layers,True)] if card and layers>=8 else []
        if card and layers>=8:modes.append((card[1],max(8,layers-6),False))
        modes.append(('none',0,False))
        for device,n,visual in modes:
            with socket.socket() as sock:
                sock.bind((LOCAL,0))
                self.port=sock.getsockname()[1]
            args=[str(SERVER),'-m',MODEL,'--mmproj','mmproj-F16.gguf','--alias',AI,
                  '--host',LOCAL,'--port',str(self.port),'--no-webui','--offline','-np','1',
                  '-c','2048','-b','256','-ub','128','-t','6','-tb','7','--cache-ram','0',
                  '--reasoning','off','--jinja','--fit','off','-dev',device,'-ngl',str(n),
                  '--no-warmup','--image-max-tokens','128']
            args+=['--mmproj-device',device] if visual else ['--no-mmproj-offload']
            self.log.write(('\nStarting '+' '.join(args)+'\n').encode())
            self.log.flush()
            self.p=subprocess.Popen(args,cwd=Q9,env=self.env,creationflags=subprocess.CREATE_NO_WINDOW,
                                    stdin=subprocess.DEVNULL,stdout=self.log,stderr=subprocess.STDOUT)
            deadline=time.monotonic()+160
            while self.p.poll() is None and time.monotonic()<deadline:
                try:
                    if self.http('/health',timeout=2).get('status')=='ok':
                        self.ready=dict(gpu=name if n else 'CPU',layers=n,model=AI,vision_gpu=visual)
                        return
                except (OSError,http.client.HTTPException,ValueError,RuntimeError):pass
                time.sleep(.35)
            self.kill()
        raise RuntimeError('无法启动 Qwen3.5-9B，请查看 work/semantic/q9/server.log')
    def http(self,path,body=None,timeout=100):
        h=http.client.HTTPConnection(LOCAL,self.port,timeout=timeout)
        try:
            headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json'}
            h.request('POST' if body else 'GET',path,json.dumps(body).encode() if body else None,headers)
            response=h.getresponse()
            data=response.read().decode('utf8')
            if response.status!=200:raise RuntimeError(str(response.status)+' '+data[:350])
            return json.loads(data)
        finally:h.close()
    def plan(self,text,state,rgb):
        if len(rgb)!=256*256*3:raise ValueError('仿真画面尺寸错误')
        started=time.monotonic()
        img=io.BytesIO()
        Image.frombytes('RGB',(256,256),rgb).save(img,format='PNG')
        picture='data:image/png;base64,'+base64.b64encode(img.getvalue()).decode()
        system=(Q9/'rules9.txt').read_text(encoding='utf-8-sig')
        messages=[dict(role='system',content=system),dict(role='user',content=[
            dict(type='image_url',image_url=dict(url=picture)),
            dict(type='text',text='Scene state: '+state+'\nRequest: '+text)])]
        reply=self.http('/v1/chat/completions',dict(model=AI,messages=messages,temperature=0,
            max_tokens=90,stream=False,chat_template_kwargs={'enable_thinking':False}))
        choice=reply['choices'][0]
        if choice['finish_reason']=='length':raise ValueError('计划不完整，请精简指令')
        answer=(choice['message'].get('content') or '').strip()
        return dict(plan=answer,ms=round(1000*(time.monotonic()-started)),usage=reply.get('usage',{}))
    def kill(self):
        if self.p is not None and self.p.poll() is None:
            self.p.terminate()
            self.p.wait(timeout=6)
    def close(self):
        atexit.unregister(self.close)
        self.kill()
        self.log.close()

