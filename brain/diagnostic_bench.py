"""Run component probes away from the audio/event-loop thread. No recordings retained."""
import json, os, threading, time, wave
from pathlib import Path
import numpy as np
def sample():
    from brain.mouth import _synthesize_builtin
    return _synthesize_builtin("One two three, testing the broadcast microphone.")

from . import diagnostics as d
from collections import deque
results=deque(maxlen=60);lock=threading.Lock();busy=False
ROOT=Path(__file__).resolve().parents[1]
history=d.ROOT/'benchmarks.json'
try:results.extend(json.loads(history.read_text())[:60])
except (OSError,ValueError):pass
def control(core,p):
    global busy
    kind=p.get('component')
    if kind:
        if kind not in ('recognition','microphone','ollama','voice','characteristics','broadcast','spoken'):raise ValueError('Unknown component')
        if kind in ('microphone','spoken'):
            if p.get('cold'):raise ValueError('Use the component cold tests separately. A full spoken probe uses the running models.')
        if not lock.acquire(False):raise ValueError('Benchmark already running')
        busy=True
        threading.Thread(target=run,args=(core,kind,bool(p.get('cold')),bool(p.get('pause_renderer'))),daemon=True).start()
    return dict(results=list(results),busy=busy)
def run(core,k,cold,paused):
    global busy
    proc=None;restore=None
    row=dict(component=k,wall=time.time(),mode='cold' if cold else 'warm',renderer='normal',usage_start=d.hardware.copy())
    try:
        if core.thinking or core.speaking_now():raise ValueError('Wait for Max to finish speaking')
        import local_conversation as lc
        if k=='ollama':
            with lc.lock:
                s=lc.settings()
                try:
                    if cold:lc.unload(s['model'])
                    else:lc.prepare(s);lc.post('generate',dict(model=s['model'],stream=False,keep_alive=s['keep_alive'],options=dict(num_ctx=s['context'])))
                    start=time.perf_counter()
                    with lc.request('chat',dict(model=s['model'],messages=[dict(role='user',content='Name a color in one word.')],stream=True,think=False,options=dict(num_ctx=s['context'],num_predict=12),keep_alive=s['keep_alive'])) as r:
                        for line in r:
                            m=json.loads(line)
                            if m.get('message',{}).get('content'):row.setdefault('first_ms',round((time.perf_counter()-start)*1000,2))
                            if m.get('done'):row['provider_load_ms']=round(m.get('load_duration',0)/1e6,2)
                    lc.owned.add(s['model'])
                finally:
                    if cold:lc.warm()
        elif k=='microphone':
            import subprocess
            if core.ears is None or core.ears.source!='mac':raise ValueError('Enable the computer microphone')
            probe={'done':threading.Event()};start=time.perf_counter();d.input_probe[0]=probe
            try:
                subprocess.run(['powershell.exe','-NoProfile','-Command',"$s=New-Object -ComObject SAPI.SpVoice;[void]$s.Speak('Microphone timing check.')"],stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,timeout=8,check=True)
                if not probe['done'].wait(7):raise ValueError('Microphone test phrase was not recognized')
                r=probe['result'];row.update(trace_id=r['id'],endpoint_ms=r['ms'].get('endpoint'),stt_tail_ms=r['ms'].get('stt_tail'))
            finally:d.input_probe[0]=None
        elif k=='spoken':
            import subprocess
            if core.ears is None or core.ears.source!='mac':raise ValueError('Enable the computer mic first')
            previous={r['id'] for r in d.read(10)};start=time.perf_counter()
            # Fixed, non-private test phrase. Uses the existing default output and physical microphone.
            subprocess.run(['powershell.exe','-NoProfile','-Command',"$s=New-Object -ComObject SAPI.SpVoice;[void]$s.Speak('Hey Max. Name a color in one word.')"],stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,timeout=10,check=True)
            for _ in range(80):
                hits=[r for r in d.read(10) if r['method']=='microphone' and r['id'] not in previous and 'response' in r['ms'] and r['events'].get('speech_onset_est',0)>=int(start*1e9)]
                if hits:
                    row.update(trace_id=hits[0]['id'],response_ms=hits[0]['ms']['response'],match='next microphone turn after probe');break
                time.sleep(.25)
            else:raise ValueError('The microphone did not complete the probe in time')
        elif k=='recognition':
            from . import ears
            x=np.frombuffer(sample(),'<i2').astype(np.float32)/32768
            start=time.perf_counter()
            if cold:
                import sys,subprocess
                cmd=subprocess.run([sys.executable,'-m','brain.diagnostic_cold'],cwd=ROOT,env=dict(os.environ,HF_HUB_OFFLINE='1'),stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=35,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                row.update(json.loads(cmd.stdout.splitlines()[-1]))
            else:
                rec=getattr(core.ears,'transcriber',None)
                if rec is None:raise ValueError('Listening is off')
                row['setup_ms']=0;rec.transcribe(x);row['device']=rec.device
        elif k=='voice':
            if cold:raise ValueError('The voice provider does not expose a cold reset')
            start=time.perf_counter()
            for data in core.mouth.stream('This is a timing check.'):
                if data:row.setdefault('first_ms',round((time.perf_counter()-start)*1000,2))
        else:
            import fx_dashboard as fx
            from . import config
            pcm=sample()
            a,b=fx.split_config(fx.state()['config']);cls=fx.VoiceStream if k=='characteristics' else fx.Stream
            def once():
                f=cls(16000,b if k=='characteristics' else a)
                for i in range(0,len(pcm),640):f.feed(pcm[i:i+640])
                f.finish()
            if not cold:once()
            start=time.perf_counter();once()
        row['total_ms']=round((time.perf_counter()-start)*1000,2)
    except Exception as e:row['error']=type(e).__name__+' (benchmark unavailable)'
    finally:
        if proc:
            try:proc.resume()
            except Exception:pass
        if restore:restore.terminate()
        row['usage_end']=d.hardware.copy();results.appendleft(row)
        try:
            tmp=history.with_suffix('.tmp');tmp.write_text(json.dumps(list(results)));tmp.replace(history)
        finally:busy=False;lock.release()
