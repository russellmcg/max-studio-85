"""Dashboard integration for Broadcast effects. Clean speech lives only in RAM."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import asdict
from functools import lru_cache
import hashlib
import io
import json
import os
from pathlib import Path
import struct
from time import perf_counter
from voice_characteristics import VoiceConfig, VoiceStream, process_voice
from threading import RLock
import wave

from max_headroom import Config, PRESETS, Stream, process

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "max-headroom-settings.json"

LOCK = RLock()
latest = None
clips = OrderedDict()
MAX_SECONDS = 180


def state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"config": asdict(PRESETS["Classic Max"]), "custom": {}}


def change(body):
    values = body.get("config")
    if not isinstance(values, dict):
        raise ValueError("Expected an effects configuration")
    dsp, voice = split_config(values)
    name = body.get("save")
    with LOCK:
        current = state()
        voice_values = values.get("voice", current["config"].get("voice", asdict(voice)))
        saved = dict(asdict(dsp), voice=asdict(VoiceConfig.parse(voice_values)))
        if name is not None:
            if not isinstance(name,str) or not name.strip() or len(name)>60 or name.strip() in PRESETS:
                raise ValueError("Choose a custom preset name of 1 to 60 characters")
            current["custom"][name.strip()] = saved
        current["config"] = saved
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(current,indent=2), encoding="utf-8")
        os.replace(tmp,STATE)
    return current


def split_config(values):
    effects = Config.from_dict({k:v for k,v in values.items() if k!="voice"})
    return effects, VoiceConfig.parse(values.get("voice", {}))


def catalog():
    return dict(state(), defaults={k:asdict(v) for k,v in PRESETS.items()})


from brain import diagnostics as diag

class Reply:
    """Snapshot settings at reply start; preserve sentence boundaries for identical A/B rendering."""
    def __init__(self):
        self.config, self.voice = split_config(state()["config"])
        self.parts = []
        self.size = 0

    def sentence(self, chunks, rate):
        engine = Stream(rate, segment_config(self.config,len(self.parts)))
        tone = VoiceStream(rate,self.voice)
        clean = bytearray()
        for chunk in chunks:
            self.size += len(chunk)
            if self.size <= 2*rate*MAX_SECONDS:
                clean.extend(chunk)
            data = diag.timer('broadcast_effects',engine.feed,diag.timer('voice_characteristics',tone.feed,chunk))
            if data:
                yield data
        tail = diag.timer('broadcast_effects',engine.feed,diag.timer('voice_characteristics',tone.finish)) + diag.timer('broadcast_effects',engine.finish)
        if tail:
            yield tail
        self.parts.append(bytes(clean))

    def publish(self,rate):
        global latest
        if 0 < self.size <= 2*rate*MAX_SECONDS:
            with LOCK:
                latest = (rate,tuple(self.parts))


def segment_config(cfg,index):
    return Config(**dict(asdict(cfg),seed=(cfg.seed+index)%2147483648))


def snapshot():
    with LOCK:
        clip = latest
    if not clip:
        return b""
    rate, parts = clip
    header = json.dumps([rate,[len(p) for p in parts]]).encode()
    return struct.pack("<I",len(header))+header+b"".join(parts)


def unpack(data):
    n = struct.unpack_from("<I",data)[0]
    rate,sizes = json.loads(data[4:4+n])
    offset = 4+n
    parts = []
    for size in sizes:
        parts.append(data[offset:offset+size])
        offset += size
    return rate,tuple(parts)


def register(source, read_latest):
    if source in ("example", "max_quote"):
        from brain.mouth import _synthesize_builtin
        line = "Testing the studio microphone. You're on the air." if source == "example" else "This is Max with your evening broadcast. Did anyone remember to turn the microphone on?"
        clip = (16000, (_synthesize_builtin(line),))
    elif source == "latest":
        raw = read_latest()
        if not raw:
            raise ValueError("No completed reply yet. Ask your robot a question or choose the example.")
        clip = unpack(raw)
    else:
        raise ValueError("Unknown audio source")
    digest = hashlib.sha256(str(clip[0]).encode())
    for part in clip[1]:
        digest.update(struct.pack("<I",len(part)))
        digest.update(part)
    key = digest.hexdigest()
    with LOCK:
        clips[key] = clip
        clips.move_to_end(key)
        while len(clips)>4:
            clips.popitem(last=False)
    return {"id":key,"seconds":sum(map(len,clip[1]))/(2*clip[0])}


@lru_cache(maxsize=3)
def _tone(clip, voice):
    rate, parts = clip
    if voice.neutral:
        return clip, 0.
    start = perf_counter()
    adjusted = tuple(process_voice(part,rate,voice) for part in parts)
    return (rate, adjusted), (perf_counter()-start)*1000


@lru_cache(maxsize=5)
def _render(clip, cfg):
    rate, parts = clip
    data = io.BytesIO()
    elapsed = 0.
    with wave.open(data,"wb") as f:
        f.setparams((1,2,rate,0,"NONE","not compressed"))
        for i,part in enumerate(parts):
            if cfg:
                start = perf_counter()
                part = process(part,rate,segment_config(cfg,i))
                elapsed += (perf_counter()-start)*1000
            f.writeframesraw(part)
    return data.getvalue(), elapsed


def render_timed(body):
    key = body.get("id")
    with LOCK:
        if not isinstance(key,str) or key not in clips:
            raise ValueError("Reload the source audio for this preview")
        clips.move_to_end(key)
        clip = clips[key]
    values = body.get("config")
    mode = body.get("stage", "original" if values is None else "full")
    if mode not in ("original","voice","full"):
        raise ValueError("Unknown preview stage")
    if mode == "original":
        wav, _ = _render(clip,None)
        return wav, 0., 0.
    if not isinstance(values,dict):
        raise ValueError("Expected preview settings")
    cfg, voice = split_config(values)
    clip, voice_ms = _tone(clip,voice)
    wav, fx_ms = _render(clip,cfg if mode=="full" else None)
    return wav, voice_ms, fx_ms


def render(body):
    return render_timed(body)[0]
