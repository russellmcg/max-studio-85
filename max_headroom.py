"""Broadcast effects: seeded, streaming adaptation of the supplied pip_broadcast_v5 processor.

Mono little-endian PCM16, 8–96 kHz. Use Stream(rate, Config(...)).feed(bytes)
and finish(), or process(pcm, rate, config). See docs/max-headroom.md.
"""
from dataclasses import asdict, dataclass, fields
import json
import math

import numpy as np
from scipy.signal import butter, sosfilt


@dataclass(frozen=True)
class Config:
    enabled: bool = True
    master: int = 75
    pitch: int = 100
    stutter: int = 75
    repetition: int = 75
    acceleration: int = 65
    slowdown: int = 65
    glitch: int = 55
    eq: int = 60
    seed: int = 85

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name == "enabled":
                if type(value) is not bool:
                    raise ValueError("enabled must be a boolean")
            else:
                maximum = 2147483647 if field.name == "seed" else 100
                if type(value) is not int or not 0 <= value <= maximum:
                    raise ValueError(f"{field.name} must be an integer between 0 and {maximum}")

    def to_json(self):
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or set(data) - set(cls.__dataclass_fields__):
            raise ValueError("Unknown effects configuration")
        return cls(**data)


PRESETS = {name: Config(master=value) for name, value in
           (("Clean", 0), ("Subtle", 20), ("Playful", 45), ("Classic Max", 75),
            ("Maximum Malfunction", 100))}


def varispeed(x, ratio):
    positions = np.arange(0, len(x), ratio)
    return np.interp(positions, np.arange(len(x)), x)


class Stream:
    """One stream per utterance. Chunk boundaries do not change the output."""
    def __init__(self, rate, config=None):
        if not isinstance(rate, int) or not 8000 <= rate <= 96000:
            raise ValueError("Expected an 8000–96000 Hz sample rate")
        self.rate = rate
        self.c = config or Config()
        self.rng = np.random.default_rng(self.c.seed)
        self.bypass = not self.c.enabled or not self.c.master or not any(
            (self.c.pitch, self.c.stutter and self.c.repetition, self.c.acceleration,
             self.c.slowdown, self.c.glitch, self.c.eq))
        self.strength = self.c.master / 75
        self.hop = round(rate * .020)
        self.pending = bytearray()
        self.closed = False
        self.previous = 0.
        self.peak = .02
        self.quiet = 1.
        self.position = 0
        self.sweep_at = self.sweep_length = self.sweep_gap = 0
        self.amp = self.phase = self.duration_error = 0.
        self.speed = 1.
        self.last_sample = 0.
        self.prev_shift = 0.
        self.repeat_gap = self.glitch_gap = 0
        self.record = []
        self.fragment_low = self.fragment_high = 0.
        self.remaining = 0
        self.history = np.zeros(self.hop)
        self.tail = np.empty(0)
        self.fade = max(2, round(rate * .002))
        self.sos = butter(2, [180, min(6500, rate*.45)], btype="bandpass", fs=rate, output="sos")
        self.zi = np.zeros((len(self.sos), 2))
        self.events = []

    def feed(self, pcm):
        if self.closed:
            raise ValueError("Stream already finished")
        self.pending.extend(pcm)
        step = 2*self.hop
        count = len(self.pending)//step*step
        data = bytes(self.pending[:count])
        del self.pending[:count]
        if self.bypass:
            return data
        return b"".join(self._frame(data[i:i+step]) for i in range(0, count, step))

    def finish(self):
        if self.closed:
            return b""
        if len(self.pending) % 2:
            raise ValueError("Incomplete PCM16 sample")
        self.closed = True
        data = bytes(self.pending)
        self.pending.clear()
        if self.bypass:
            return data
        return (self._frame(data) if data else b"") + self._encode(self.tail)

    @staticmethod
    def _encode(x):
        return np.clip(np.rint(x*32768), -32768, 32767).astype("<i2").tobytes()

    def _tempo(self, x, ratio):
        # Pitch-synchronous insertion/removal of a waveform period on voiced audio.
        # Carry sub-period timing debt between frames instead of shifting pitch.
        source = np.concatenate((self.history, x))
        self.history = source[-self.hop:]
        if len(x) < self.hop or abs(ratio-1) < .005:
            self.duration_error = 0.
            return x
        self.duration_error += len(x)*(1/ratio-1)
        size = round(.009*self.rate)
        window = source[-size:]
        shortest, longest = round(.002*self.rate), round(.013*self.rate)
        if abs(self.duration_error) < shortest:
            return x
        earlier = source[-(size+longest):-shortest]
        corr = np.correlate(earlier, window, mode="valid")
        sums = np.r_[0., np.cumsum(earlier**2)]
        power = (sums[size:]-sums[:-size])*np.dot(window, window)
        scores = corr / np.sqrt(np.maximum(power, 1e-12))
        best = int(np.argmax(scores))
        period = longest-best
        if scores[best] < .65 or abs(self.duration_error) < period:
            self.duration_error = np.clip(self.duration_error, -longest, longest)
            return x
        # Overlap the join over 2 ms. The unmodified trailing samples join the next hop.
        cut = len(source)-size
        delta = period if self.duration_error > 0 else -period
        if cut-delta < 0 or cut-delta+self.fade > len(source):
            return x
        ramp = np.linspace(0, 1, self.fade)
        join = source[cut:cut+self.fade]*(1-ramp)+source[cut-delta:cut-delta+self.fade]*ramp
        self.duration_error -= delta
        return np.r_[x[:-size], join, source[cut-delta+self.fade:]]

    def _frame(self, pcm):
        x = np.frombuffer(pcm, dtype="<i2").astype(float)/32768
        c, rng, gain = self.c, self.rng, self.strength
        rms = float(np.sqrt(np.mean(x*x)))
        self.peak = max(rms, .998*self.peak)
        active = rms > max(.007, .035*self.peak)
        onset = active and (self.quiet >= .06 or rms > 1.25*self.previous)
        # v5's 20 ms RMS detector, weighted toward entries, stressed attacks and releases.
        accent = 1.8 if onset else (.25 if active else 0.)
        if active and not self.sweep_at and not self.sweep_gap and rng.random() < .19*gain*(1.4 if onset else 1):
            self.sweep_length = int(rng.integers(10, 31))
            self.sweep_at = 1
            sweep = min(6.5, rng.uniform(2.5,6.5)*gain) * rng.choice([-1,1],p=[.35,.65])
            self.amp = sweep*c.pitch/100
            speed_control = c.acceleration if sweep > 0 else c.slowdown
            self.speed = 2**(sweep * speed_control / (65*12))
            self.events.append((self.position, "sweep", round(self.amp,2)))
        shape = 0.
        if self.sweep_at:
            shape = max(0., math.sin(math.pi*(self.sweep_at-1)/(self.sweep_length-1)))**.7
            self.sweep_at += 1
            if self.sweep_at > self.sweep_length:
                self.sweep_at = 0
                self.sweep_gap = int(rng.integers(5,21))
        self.sweep_gap = max(0,self.sweep_gap-1)
        shift = self.amp*shape
        ratio = 2**(shift/12)
        target_speed = 1+(self.speed-1)*shape
        # Compensate pitched varispeed with vowel-period stretching where speech is periodic.
        x = self._tempo(x, target_speed/ratio if active else 1.)
        start_shift = self.prev_shift
        rates = 2**(np.linspace(start_shift,shift,len(x))/12)
        mapping = self.phase+np.cumsum(1/rates)
        positions = np.arange(1, math.floor(mapping[-1])+1)
        y = np.interp(positions, np.r_[self.phase,mapping], np.r_[self.last_sample,x])
        self.phase = mapping[-1] % 1
        self.last_sample, self.prev_shift = x[-1], shift
        if c.eq and len(y):
            filtered,self.zi = sosfilt(self.sos,y,zi=self.zi)
            wet = min(.28,.12*gain*c.eq/60)
            y = (1-wet)*y+wet*filtered
        self.repeat_gap = max(0,self.repeat_gap-1)
        self.glitch_gap = max(0,self.glitch_gap-1)
        if active and not self.remaining and not self.repeat_gap and c.stutter and c.repetition:
            chance = .05*accent*gain*c.stutter/75
            if rng.random() < chance:
                long = rng.random() < .24*gain*c.repetition/75
                ms = rng.uniform(100,230) if long else rng.uniform(35,90)
                self.fragment_low = self.fragment_high = shift
                self.remaining = round(ms*self.rate/1000)
                self.record = []
                self.events.append((self.position,"word" if long else "micro",round(ms)))
        if active and not self.glitch_gap and rng.random() < .0025*accent*gain*c.glitch/55 and len(y)>8:
            width = max(4,int(len(y)*min(.88,.5*gain)))
            gate = np.sin(np.linspace(0,np.pi,width))**.5
            y[:width] *= 1-min(1.,.97*gain)*gate
            self.glitch_gap = 24
            self.events.append((self.position,"dropout",width))
        if self.remaining:
            self.fragment_low = min(self.fragment_low, start_shift, shift)
            self.fragment_high = max(self.fragment_high, start_shift, shift)
            take = min(len(y),self.remaining)
            self.record.append(y[:take].copy())
            self.remaining -= take
            if not self.remaining:
                frag = np.concatenate(self.record)
                copies = [y[:take]]
                count = int(rng.integers(2,min(5,2+round(3*gain*c.repetition/100))+1))
                amplitude = min(6.5,6.5*gain*c.pitch/100)
                direction = rng.choice([-1,1])
                for semitones in np.linspace(-amplitude,amplitude,count)*direction:
                    # The recorded fragment may already contain a sweep. Bound the combined shift.
                    jump = np.clip(semitones, -amplitude-self.fragment_low, amplitude-self.fragment_high)
                    copies.append(varispeed(frag,2**(jump/12)))
                copies.append(y[take:])
                y = self._splice(copies)
                self.record = []
                self.repeat_gap = round(rng.uniform(2.3,4.4)/(.02*max(.2,gain*c.stutter/75)))
                self.events.append((self.position,"repetitions",count))
        self.previous = rms
        self.quiet = 0 if active else self.quiet+.02
        self.position += len(pcm)//2
        combined = np.r_[self.tail,y]
        n = min(self.fade,len(combined))
        self.tail = combined[-n:].copy() if n else combined
        return self._encode(combined[:-n]) if n else b""

    def _splice(self, parts):
        out = parts[0]
        for part in parts[1:]:
            if not len(part):
                continue
            n = min(len(out),len(part),self.fade)
            if n:
                w = np.linspace(0,1,n)
                out = np.r_[out[:-n],out[-n:]*(1-w)+part[:n]*w,part[n:]]
            else:
                out = np.r_[out,part]
        # If the insertion ends at a packet boundary, return smoothly to the source endpoint.
        if len(out) and len(parts[0]):
            target = parts[-1][-1] if len(parts[-1]) else parts[0][-1]
            n = min(self.fade,len(out))
            out[-n:] += np.linspace(0,1,n)*(target-out[-1])
        return out


def process(pcm, rate, config=None):
    """Process one complete PCM16 clip, returning bytes. No I/O or voice generation."""
    engine = Stream(rate, config)
    return engine.feed(pcm)+engine.finish()

