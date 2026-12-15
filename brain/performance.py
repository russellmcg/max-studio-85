"""Per-turn stage timings. All values except counts and rates are milliseconds."""
from collections import deque
from contextvars import ContextVar
import ctypes
import math
import os
import subprocess
import threading
import time

current = ContextVar("turn_metrics", default=None)
lock = threading.RLock()
completed = deque(maxlen=200)
inputs = {}
hardware = {}
buffer_ms = 20
headset_interrupt = False

def capture_input(ended, **data):
    with lock:
        inputs[ended] = data
        if len(inputs)>128:
            del inputs[next(iter(inputs))]

class Trace:
    def __init__(self, end):
        self.end = end
        self.named = {}
        with lock:
            self.data = inputs.pop(end,{})
        self.voice_turn = "stt_ms" in self.data

    def mark(self, key):
        with lock:
            return self.named.setdefault(key,time.perf_counter())

    def duration(self,key,start,end):
        with lock:
            if start in self.named and end in self.named:
                self.data[key]=round(1000*(self.named[end]-self.named[start]),2)

    def finish(self):
        for field,a,b in [
                ("ai_first_token_ms","llm","token"),("voice_first_audio_ms","tts","raw"),
                ("effects_first_delay_ms","raw","processed"),("generation_ms","llm","generated"),
                ("buffer_ms","processed","dac")]:
            self.duration(field,a,b)
        with lock:
            if self.voice_turn and "dac_wall" in self.named:
                self.data["end_to_end_ms"]=round(1000*(self.named["dac_wall"]-self.end),2)
            self.data["time"]=time.time()
            completed.append(self.data.copy())

def mark(key):
    trace=current.get()
    if trace:
        trace.mark(key)

def snapshot():
    with lock:
        values=sorted(row["end_to_end_ms"] for row in completed if "end_to_end_ms" in row and not row.get("failed") and not row.get("interrupted"))
        return {"latest":dict(completed[-1]) if completed else {}, "samples":len(values),
                "average_ms":round(sum(values)/len(values),1) if values else None,
                "p95_ms":values[math.ceil(.95*len(values))-1] if values else None,
                "hardware":hardware.copy(),"buffer_ms":buffer_ms,"headset_interrupt":headset_interrupt}

def monitor():
    def sample():
        previous=None
        while True:
            data={}
            if os.name=="nt":
                times=[ctypes.c_ulonglong() for _ in range(3)]
                if ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(n) for n in times)):
                    idle,kernel,user=(n.value for n in times)
                    total=kernel+user
                    if previous and total>previous[0]:
                        data["cpu_pct"]=round(100*(1-(idle-previous[1])/(total-previous[0])),1)
                    previous=(total,idle)
            try:
                result=subprocess.run(["nvidia-smi","--query-gpu=utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=2,
                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),check=True)
                gpu,used,total=map(int,result.stdout.splitlines()[0].split(","))
                data.update(gpu_pct=gpu,vram_mib=used,vram_total_mib=total)
            except (OSError,ValueError,IndexError,subprocess.SubprocessError):
                pass
            with lock:
                hardware.clear()
                hardware.update(data)
            time.sleep(2)
    threading.Thread(target=sample,name="performance-sampler",daemon=True).start()
