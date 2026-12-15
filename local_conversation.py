"""Local Ollama transport for Max. The existing RobotBrain still owns the dialogue."""
import asyncio
import json
import logging
from brain import diagnostics as diag
import os
import re
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace as NS

import urllib.request
import urllib.error

BASE = 'http://127.0.0.1:11434/api/'
FILE = Path(os.environ['LOCALAPPDATA']) / 'MaxStudioPublic' / 'ollama.json'
import live_information as live
from online_research import Research
DEFAULT = dict(live_required=True,live_audit=False,model='qwen3:4b-instruct', context=4096, keep_alive=-1,
               temperature=0.85, top_p=0.9, streaming=True, thinking=False,
               casual_tokens=150, complex_tokens=500)
MODELS = ('qwen3:4b-instruct','qwen3:8b')
LIMITS = dict(context=(4096,32768), keep_alive=(-1,86400), temperature=(0,2),
              top_p=(0.01,1), casual_tokens=(16,2048), complex_tokens=(16,2048))
COMPLEX = re.compile(r'\b(in detail|step.by.step|compare|analy[sz]e|in depth|walk me through|detailed|explain how)\b', re.I)
lock = threading.RLock()
owned = set()
stopping = threading.Event()

def validate(changes):
    if not isinstance(changes,dict) or changes.keys()-DEFAULT.keys():
        raise ValueError('Unknown Ollama setting')
    cfg = dict(DEFAULT, **changes)
    if cfg['model'] not in MODELS:
        raise ValueError('Choose an installed Qwen model')
    for key in ('streaming','thinking','live_required','live_audit'):
        if type(cfg[key]) is not bool: raise ValueError(key+' requires a checkbox value')
    for key,(lo,hi) in LIMITS.items():
        val=cfg[key]
        types=(float,int) if key in ('temperature','top_p') else (int,)
        if type(val) not in types or not lo<=val<=hi: raise ValueError(f'{key} must be within {lo} to {hi}')
    return cfg

def settings():
    try: return validate(json.loads(FILE.read_text('utf8')))
    except FileNotFoundError: return dict(DEFAULT)

def post(route, body):
    with request(route,body) as r:return json.load(r)

def request(route,body):
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req=urllib.request.Request(BASE+route,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    return op.open(req,timeout=90)

def unload(model):
    post('generate',dict(model=model,keep_alive=0,stream=False))
    owned.discard(model)

def prepare(s):
    for name in owned.copy()-{s['model']}:
        unload(name)
    owned.add(s['model'])

def warm():
    try:
        with lock:
            if stopping.is_set():return
            s=settings()
            prepare(s)
            post('generate',dict(model=s['model'],keep_alive=s['keep_alive'],options=dict(num_ctx=s['context']),stream=False))
    except Exception as e: logging.warning('Max Ollama preload: %s',e)

def shutdown():
    stopping.set()
    for name in owned.copy():
        try:unload(name)
        except Exception as e:logging.warning('Max Ollama unload: %s',e)

def convert(messages):
    out=[]; names={}
    for item in messages:
        m=dict(item)
        if isinstance(m.get('content'),list):
            parts=m['content']
            m['content']='\n'.join(p['text'] for p in parts if p['type']=='text')
            imgs=[p['image_url']['url'].partition(',')[2] for p in parts if p['type']=='image_url']
            if imgs:m['images']=imgs
        if m.get('tool_calls'):
            calls=[]
            for tc in m['tool_calls']:
                f=dict(tc['function']);names[tc['id']]=f['name']
                if isinstance(f['arguments'],str):f['arguments']=json.loads(f['arguments'])
                calls.append(dict(function=f))
            m['tool_calls']=calls
        if m.get('role')=='tool':m['tool_name']=names.get(m.pop('tool_call_id',''),'')
        out.append(m)
    return out

def lean_schema(x):
    if isinstance(x,list):return [lean_schema(v) for v in x]
    if not isinstance(x,dict):return x
    return {k:(v.split('. ')[0][:200] if k=='description' and isinstance(v,str) else lean_schema(v)) for k,v in x.items()}

def chat_request(body):
    # Trim only the outbound view; never modify RobotBrain.history. Keep tool exchanges together.
    while True:
        try:
            diag.mark('ollama_submit');diag.meta(ai_provider='Ollama',ai_model=body['model'])
            return request('chat',body)
        except urllib.error.HTTPError as e:
            reason=e.read(1024).decode('utf8','replace')
            if e.code==400 and 'context' in reason.lower():
                msgs=body['messages']
                split=next((i for i in range(2,len(msgs)) if msgs[i]['role']=='user' and not msgs[i].get('images')),None)
                if split is not None:
                    body['messages']=[msgs[0],*msgs[split:]]
                    continue
            raise LocalError(f'Ollama HTTP {e.code}: {reason}') from e

class LocalError(Exception):pass

def chunks(**req):
    msgs=convert(req['messages'])
    with lock:
        if stopping.is_set():return
        s=settings(); q=next((m['content'] for m in reversed(msgs) if m['role']=='user'),'')
        body=dict(model=s['model'],messages=msgs,stream=s['streaming'],think=s['thinking'],keep_alive=s['keep_alive'],
                  options=dict(num_ctx=s['context'],temperature=s['temperature'],top_p=s['top_p'],
                               num_predict=s['complex_tokens'] if COMPLEX.search(q.split('\n')[0]) else s['casual_tokens']))
        # Self-contained language and arithmetic turns need no device or internet schemas.
        simple = (len(msgs)==2 and msgs[-1]['role']=='user' and not msgs[-1].get('images')
                  and not live.LIVE.search(q) and live._LOCAL_TASK.fullmatch(q.lower().strip()))
        if not simple and isinstance(req.get('tools'),list):body['tools']=lean_schema(req['tools'])
        try:
            prepare(s)
            start=time.perf_counter();first=True
            with chat_request(body) as r:
                n=0
                for line in r:
                    if not line:continue
                    row=json.loads(line)
                    if row.get('error'):raise LocalError(row['error'])
                    if row.get('done'):
                        diag.event(diag.ctx.get(),'ollama_done',last=True)
                        diag.meta(tokens=row.get('eval_count'),tokens_per_second=round(row.get('eval_count',0)*1e9/max(1,row.get('eval_duration',0)),2),load_ms=row.get('load_duration',0)/1e6)
                    msg=row.get('message',{}); calls=[]
                    for tc in msg.get('tool_calls') or []:
                        fn=tc['function']
                        calls.append(NS(index=n,id=uuid.uuid4().hex,function=NS(name=fn['name'],arguments=json.dumps(fn.get('arguments',{})))))
                        n+=1
                    if first and (msg.get('content') or calls):
                        diag.mark('token')
                        print(f"  (Ollama {s['model']} first token {(time.perf_counter()-start)*1000:.0f} ms)")
                        first=False
                    yield NS(choices=[NS(delta=NS(content=msg.get('content',''),tool_calls=calls))])
        except urllib.error.HTTPError as e:
            try:reason=json.loads(e.read(1024)).get('error','')
            except ValueError:reason=''
            raise LocalError(f'Ollama HTTP {e.code}: {reason}') from e
        except (OSError,ValueError,KeyError) as e:raise LocalError(str(e)) from e

def install(core):
    import atexit
    base=core.RobotBrain
    class LocalBrain(base):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw)
            self.research = Research()
            self.original_client=self.client
            self.client=NS(chat=NS(completions=NS(create=self.create)))
        def _converse(self,on_emotion,cancelled):
            # A physical robot's camera can also supply the frame. Use the same observer
            # and speaker roles, independent of the current-information routing preference.

            parts=self.history[-1]['content']
            question=parts[0]['text'] if isinstance(parts,list) else parts
            previous=getattr(self,'_live_prior','')
            line,a=self.research.decide(question,self.history,previous,settings()['live_required'])
            if line is not None:
                self._live_prior=question if not previous or not re.search(r'\b(they|their|them)\b',question,re.I) else previous
                live.audit(question,line,a,settings()['live_audit'])
                if cancelled.is_set():raise core.Interrupted()
                self.emotion='skeptical' if line==live.FAIL else 'neutral'
                if on_emotion:on_emotion(self.emotion)
                yield line
                return
            self._live_prior=''
            yield from super()._converse(on_emotion,cancelled)
        def create(self,**req):
            # Keep the configured multimodal provider for physical robot frames.
            if any(isinstance(m.get('content'),list) and any(p.get('type')=='image_url' for p in m['content']) for m in req['messages']):
                raise LocalError("Images require a vision model.")
            return chunks(**req)
        def reply(self,*a,**kw):
            try:yield from super().reply(*a,**kw)
            except LocalError as e:
                diag.err('LocalError');self.abandon();logging.warning('Local conversation failed: %s',e)
                self.emotion='sad'
                if kw.get('on_emotion'):kw['on_emotion']('sad')
                yield 'My local conversation model is unavailable. Check Ollama in Studio settings.'
    core.RobotBrain=LocalBrain
    old=core._console_command
    async def command(action,payload):
        if action=='ollama_settings':
            if 'settings' in payload:
                new=validate(payload['settings'])
                FILE.parent.mkdir(parents=True,exist_ok=True)
                tmp=FILE.with_suffix('.tmp');tmp.write_text(json.dumps(new,indent=2),'utf8');tmp.replace(FILE)
                threading.Thread(target=warm,daemon=True).start()
            return dict(settings=settings(),models=MODELS)
        return await old(action,payload)
    core._console_command=command
    handle=core.handle_console_line
    async def line(cmd):
        if cmd.strip().lower()=='quit':await asyncio.to_thread(shutdown)
        return await handle(cmd)
    core.handle_console_line=line
    atexit.register(shutdown)
    threading.Thread(target=warm,daemon=True).start()
