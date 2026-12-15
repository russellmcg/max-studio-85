# Isolated cold-start benchmark only, never used by Max's recognizer.
import json,time,wave
from pathlib import Path
import numpy as np
def sample():
    from brain.mouth import _synthesize_builtin
    return _synthesize_builtin("One two three, testing the broadcast microphone.")

from brain import ears,config
s=Path(__file__).resolve().parents[1]
p=next(x for x in (Path.home()/'.cache/huggingface/hub'/('models--Systran--faster-whisper-'+config.STT_MODEL)/'snapshots').iterdir() if (x/'model.bin').exists())
t=time.perf_counter();r=ears.Transcriber(str(p));setup=(time.perf_counter()-t)*1000
x=np.frombuffer(sample(),'<i2').astype('float32')/32768
r.transcribe(x);print(json.dumps(dict(setup_ms=round(setup,2),device=r.device)))
