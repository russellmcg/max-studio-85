"""Local conversation diagnostics. Callback hot paths only touch in-memory state."""
from contextlib import closing
import asyncio, atexit, contextvars, json, math, os, queue, re, sqlite3, statistics, threading, time, uuid
from collections import OrderedDict
from pathlib import Path

ROOT=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'.local/share')))/'MaxStudioPublic'/'diagnostics'
DB=ROOT/'conversations.sqlite3'
CFG=ROOT/'settings.json'
cfg=dict(retention=14,transcripts=False,green=1000,amber=2000)
input_probe=[None];live_input=[None]; active={}; pending=OrderedDict(); tasks=queue.Queue(512); hardware={}; lost=0
ctx=contextvars.ContextVar('max_diagnostics',default=None)
ns=time.perf_counter_ns
def record(method):
    n=ns();return dict(id=uuid.uuid4().hex,method=method,origin_ns=n,wall_ns=time.time_ns(),events={},spans={},meta={'cache':'unknown'},usage=dict(hardware),status='active')
def event(t,k,n=None,last=False):
    if t is not None:
        n=ns() if n is None else int(n)
        if last:t['events'][k]=n
        else:t['events'].setdefault(k,n)
def mark(k):event(ctx.get(),k)
def err(kind):
    t=ctx.get()
    if t is not None:t['meta']['error']=str(kind)[:80]
def text(s):
    s=re.sub(r'(?i)(?:bearer\s+\S+|(?:sk-|gh[pousr]_|eyJ)[A-Za-z0-9_.-]{12,}|(?:password|api.?key|secret|token)\s*[:=]\s*\S+)','[redacted]',str(s))
    return s[:3000]
def span(t,key,a,b):
    if t is None:return
    if key.startswith('internet_'):t.setdefault('tool_requests',[]).append({'stage':key,'start_ns':a,'end_ns':b})
    s=t['spans'].setdefault(key,[a,b,0,0]);s[1]=b;s[2]+=b-a;s[3]+=1
def meta(**fields):
    t=ctx.get()
    if t is not None:t['meta'].update(fields)
from .request_clock import system_clock
def prompt(personality,history):
    # Keep the personality prefix reusable across turns while updating time every request.
    t=ctx.get();a=ns();system={'role':'system','content':personality.SYSTEM_PROMPT+'\n'+system_clock()};span(t,'personality_prompt_read',a,ns());a=ns();items=list(history);span(t,'conversation_history_read',a,ns());return [system,*items]
def timer(key,fn,*args):
    t=ctx.get()
    if t is None:return fn(*args)
    a=ns()
    try:return fn(*args)
    finally:span(t,key,a,ns())
def metrics(t):
    e=t['events'];out={}
    start='last_speech' if t['method']=='microphone' else 'question'
    for k,a,b in [('capture_to_vad','speech_onset_est','vad'),('endpoint','last_speech','endpoint'),('stt_first_partial','asr_start','partial'),('stt_elapsed','asr_start','final'),('stt_tail','endpoint','final'),('submission','last_speech','ollama_submit'),('ai_first_token','ollama_submit','token'),('ai_first_phrase','ollama_submit','phrase'),('ai_total','ollama_submit','ollama_done'),('tts_first_pcm','tts_start','pcm'),('playback_buffer','queued','dac'),('response',start,'dac'),('total','speech_onset_est' if t['method']=='microphone' else 'question','end')]:
        if a in e and b in e:out[k]=round((e[b]-e[a])/1e6,2)
    out.update({k:round(v[2]/1e6,2) for k,v in t['spans'].items()})
    # Sequential intervals along the observed path to first sound, never sum overlapping tasks.
    prev=e.get(start);parts={}
    if prev is not None:
        for k in ('endpoint','final','ollama_submit','token','phrase','pcm','queued','dac'):
            if k in e and e[k]>=prev:
                parts[k]=round((e[k]-prev)/1e6,2);prev=e[k]
    return out,max(parts,key=parts.get) if parts else None
def snapshot(t):
    r={**t,'events':t['events'].copy(),'meta':t['meta'].copy(),'spans':{k:v[:] for k,v in t['spans'].copy().items()}}
    r['event_wall_ns']={k:r['wall_ns']+(v-r['origin_ns']) for k,v in r['events'].items()}
    r['ms'],r['largest_interval_ending_at']=metrics(r)
    if not cfg['transcripts']:r.pop('question',None);r.pop('response',None)
    return r
def db():
    c=sqlite3.connect(DB,timeout=3);return c
def writer():
    global lost
    with closing(db()) as c:
        c.execute('pragma journal_mode=WAL');c.execute('pragma secure_delete=ON')
        c.execute('create table if not exists turns(id text primary key, wall real, data text)');c.execute('create index if not exists bytime on turns(wall)')
        while True:
            try:item=tasks.get(timeout=60)
            except queue.Empty:item='prune'
            try:
                if item is None:break
                if isinstance(item,tuple):
                    c.execute('delete from turns');c.commit();c.execute('pragma wal_checkpoint(truncate)');item[0].set()
                elif isinstance(item,dict):
                    c.execute('insert or replace into turns values(?,?,?)',(item['id'],item['wall_ns']/1e9,json.dumps(item)))
                c.execute('delete from turns where wall < ?',(time.time()-86400*cfg['retention'],));c.commit()
            except sqlite3.Error:lost+=1
def finish(t):
    global lost
    event(t,'end',last=True);t['status']='error' if 'error' in t['meta'] else t.get('status','done')
    if t['status']=='active':t['status']='done'
    active.pop(t['id'],None)
    if not t.get('cleared'):
        try:tasks.put_nowait(snapshot(t))
        except queue.Full:lost+=1
def read(limit=200,offset=0):
    with closing(db()) as c:return [json.loads(row[0]) for row in c.execute('select data from turns order by wall desc limit ? offset ?',(limit,offset))]
def sample():
    import subprocess
    try:import psutil
    except ImportError:psutil=None
    while True:
        try:
            h={}
            if psutil:
                h.update(cpu_pct=psutil.cpu_percent(),ram_used_mib=round(psutil.virtual_memory().used/1048576),brain_rss_mib=round(psutil.Process().memory_info().rss/1048576),unreal=any((p.info['name'] or '').lower()=='vicvector.exe' for p in psutil.process_iter(['name'])))
            s=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,memory.total','--format=csv,noheader,nounits'],creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,text=True,timeout=2)
            h['gpu_pct'],h['vram_mib'],h['vram_total_mib']=map(int,s.stdout.splitlines()[0].split(','))
            h['sample_wall']=time.time();hardware.update(h)
        except Exception:pass
        time.sleep(4)
def mic_step(seg,was,loud_at):
    now=ns()
    if not was and seg.speaking:
        seg._diag=record('microphone');live_input[0]=seg._diag;event(seg._diag,'speech_onset_est',getattr(seg,'_adc_ns',now));event(seg._diag,'vad',now)
    t=getattr(seg,'_diag',None)
    if t and seg._last_loud_at!=loud_at:event(t,'last_speech',getattr(seg,'_adc_ns',now)+32_000_000,last=True)
    if was and not seg.speaking and t:
        event(t,'endpoint');pending[seg.ended_at]=t
        while len(pending)>16:pending.popitem(last=False)
def install(core):
    import functools, sounddevice as sd
    from . import ears, thinking
    ROOT.mkdir(parents=True,exist_ok=True)
    if CFG.exists():cfg.update(json.loads(CFG.read_text()))
    th=threading.Thread(target=writer,daemon=True);th.start()
    def close():
        try:tasks.put(None,timeout=1);th.join(2)
        except queue.Full:pass
    atexit.register(close);threading.Thread(target=sample,daemon=True).start()
    step=ears.Segmenter._step
    def frame(seg,x):
        was=seg.speaking;last=getattr(seg,'_last_loud_at',None)
        out=step(seg,x);mic_step(seg,was,last)
        if hasattr(seg,'_adc_ns'):seg._adc_ns+=32_000_000
        return out
    ears.Segmenter._step=frame
    oldrec=ears.Ears._recognize
    def rec(e,x):
        t=getattr(e._segmenter,'_diag',None);event(t,'asr_start');ispart=threading.current_thread().name.startswith('partial-asr')
        result=oldrec(e,x)
        if ispart and result[0]:event(t,'partial')
        return result
    ears.Ears._recognize=rec
    oldinit=ears.Ears.__init__
    def init(e,*a,**kw):
        oldinit(e,*a,**kw);cb=e.on_utterance
        def heard(txt,a,b):
            t=pending.get(b);event(t,'final');live_input[0]=None
            if t:t['meta'].update(asr=core.config.STT_MODEL,asr_device=e.transcriber.device)
            return cb(txt,a,b)
        e.on_utterance=heard
    ears.Ears.__init__=init
    oldheard=core._handle_heard
    async def heard(item):
        probe=input_probe[0]
        if probe and re.search(r'\bmicrophone timing\b',item[0],re.I):
            t=pending.pop(item[2],None)
            if t:
                event(t,'question');t['meta']['benchmark']='microphone only';finish(t)
                probe['result']=snapshot(t);probe['done'].set();return
        token=ctx.set(pending.pop(item[2],None))
        try:return await oldheard(item)
        finally:ctx.reset(token)
    core._handle_heard=heard
    def wrapturn(fn,method):
        async def turn(question,*a,**kw):
            prev=ctx.get()
            if prev and prev['id'] in active:return await fn(question,*a,**kw)
            t=prev if prev and prev['status']=='active' else record(method)
            event(t,'question');active[t['id']]=t
            if cfg['transcripts']:t['question']=text(question)
            token=ctx.set(t)
            try:return await fn(question,*a,**kw)
            except BaseException as ex:err(type(ex).__name__);raise
            finally:ctx.reset(token);finish(t)
        return turn
    core.converse=wrapturn(core.converse,'typed');core.say=wrapturn(core.say,'fixed')
    B=core.SpokenReply;oi=B.__init__
    def br(r,*a,**kw):oi(r,*a,**kw);r.diag=ctx.get();r.track.diag=r.diag
    B.__init__=br
    for name in ('_think','_voice'):
        old=getattr(B,name)
        def thread(r,*a,_fn=old,**kw):
            token=ctx.set(r.diag)
            try:return _fn(r,*a,**kw)
            finally:
                if _fn.__name__=='_think' and r.diag and cfg['transcripts']:r.diag['response']=text(r.text)
                ctx.reset(token)
        setattr(B,name,thread)
    fix=B.speak_fixed
    def fixed(r,words):
        if r.diag and cfg['transcripts']:r.diag['response']=text(words)
        event(r.diag,'phrase');return fix(r,words)
    B.speak_fixed=fixed
    mark0=core.Timeline.mark
    def timeline(t,name):
        if name=='first sentence':mark('phrase')
        return mark0(t,name)
    core.Timeline.mark=timeline
    # Tap PortAudio's existing playback callback; don't change block sizes, mixing or playback.
    oldstream=sd._CallbackContext.start_stream
    def stream(c,typ,rate,channels,dtype,cb,blocking,**kw):
        t=ctx.get()
        if t is None or typ is not sd.OutputStream:return oldstream(c,typ,rate,channels,dtype,cb,blocking,**kw)
        import numpy as np
        def observe(out,frames,timing,status):
            try:return cb(out,frames,timing,status)
            finally:
                if 'dac' not in t['events']:
                    ix=np.flatnonzero(np.any(abs(out)>0,axis=1))
                    if len(ix):event(t,'dac',ns()+int(1e9*(max(0,timing.outputBufferDacTime-timing.currentTime)+int(ix[0])/rate)))
        try:return oldstream(c,typ,rate,channels,dtype,observe,blocking,**kw)
        finally:event(t,'play_end',last=True)
    sd._CallbackContext.start_stream=stream
    for name,fn in list(core.ABILITIES.items()):
        if name in ('get_local_weather','get_nasa_news','get_espn_sports','lookup_public_source','read_wikipedia') or 'search' in name:
            core.ABILITIES[name]=functools.partial(timer,'internet_'+name,fn)
    # Measure actual network I/O separately from a cached tool result or the entire tool call.
    import urllib.request
    opener=urllib.request.OpenerDirector.open
    def open_url(self,*a,**kw):
        t=ctx.get()
        if t is None or not getattr(net,'inside',False):return opener(self,*a,**kw)
        t['meta']['cache']='network requested';start=ns()
        try:return opener(self,*a,**kw)
        finally:span(t,'internet_http_headers',start,ns())
    net=threading.local();urllib.request.OpenerDirector.open=open_url
    for name,fn in list(core.ABILITIES.items()):
        if isinstance(fn,functools.partial) and fn.func is timer:
            def tool(*a,_fn=fn,**kw):
                net.inside=True
                try:return _fn(*a,**kw)
                finally:net.inside=False
            core.ABILITIES[name]=tool
    oldcmd=core._console_command
    async def command(action,p):
        if action!='diagnostics':return await oldcmd(action,p)
        op=p.get('op','list')
        if op=='settings':
            d=p.get('settings',{})
            if set(d)!=set(cfg) or type(d['transcripts'])!=bool or any(type(d[k])!=int for k in ('retention','green','amber')) or not(1<=d['retention']<=365 and 0<d['green']<d['amber']<=60000):raise ValueError('Invalid diagnostic settings')
            tmp=CFG.with_suffix('.tmp');tmp.write_text(json.dumps(d));tmp.replace(CFG);cfg.update(d)
        if op=='clear':
            from . import diagnostic_bench as bench
            if bench.busy:raise ValueError('Wait for the benchmark to finish before clearing logs')
            bench.results.clear();bench.history.unlink(missing_ok=True)
            for t in active.copy().values():t['cleared']=True
            done=threading.Event();tasks.put_nowait((done,))
            if not await asyncio.to_thread(done.wait,4):raise ValueError('Storage busy')
        if op=='bench':
            from . import diagnostic_bench as bench
            return bench.control(core,p)
        rows=await asyncio.to_thread(read,min(500,max(1,int(p.get('limit',100)))),max(0,int(p.get('offset',0))))
        return dict(rows=rows,active=[snapshot(t) for t in active.copy().values()]+([snapshot(live_input[0])] if live_input[0] and ns()-live_input[0]['events'].get('last_speech',0)<3_000_000_000 else []),hardware=hardware.copy(),settings=cfg,dropped=lost)
    core._console_command=command
