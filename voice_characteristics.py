"""Local, duration-preserving vocal tone processing for mono little-endian PCM16."""
from collections import deque
from dataclasses import dataclass, fields
import math

import numpy as np
from scipy.fft import rfft, irfft
from scipy.signal import find_peaks


RANGES = {"base_pitch": (-6, 6), "bass": (-12, 6), "presence": (-6, 9),
          "formant": (-10, 10), "expansion": (0, 100), "nasal": (0, 100)}


@dataclass(frozen=True)
class VoiceConfig:
    # Older presets retain their sound until this stage is enabled.
    bypass: bool = True
    base_pitch: float = 1.7
    bass: float = -2.5
    presence: float = 3
    formant: float = 4
    expansion: float = 60
    nasal: float = 20

    def __post_init__(self):
        if type(self.bypass) is not bool:
            raise ValueError("Voice bypass must be a boolean")
        for key, (low, high) in RANGES.items():
            v = getattr(self, key)
            if type(v) not in (int, float) or not low <= v <= high:
                raise ValueError(f"{key} must be between {low} and {high}")

    @classmethod
    def parse(cls, obj):
        if not isinstance(obj, dict) or set(obj) - {f.name for f in fields(cls)}:
            raise ValueError("Invalid voice characteristics")
        return cls(**obj)

    @property
    def neutral(self):
        return self.bypass or not any(getattr(self,k) for k in RANGES)


class PitchTracker:
    """Normalized lag correlation with confidence gating and octave continuity."""
    def __init__(self, rate):
        self.decimate = max(1, round(rate/8000))
        self.rate = rate/self.decimate
        self.lo = math.floor(self.rate/480)
        self.hi = math.ceil(self.rate/64)
        self.last = None
        self.rejected = 0

    def __call__(self, frame):
        # Average before subsampling to attenuate high-frequency consonants.
        d = self.decimate
        x = frame[:len(frame)//d*d].reshape(-1,d).mean(axis=1)
        x -= x.mean()
        ref = x[self.hi:]
        energy = np.dot(ref,ref)
        if energy < len(ref)*1.6e-5:
            self.last = None
            return None
        candidates = x[:len(x)-self.lo]
        cross = np.correlate(candidates, ref, "valid")[::-1]
        sums = np.r_[0.,np.cumsum(candidates*candidates)]
        power = (sums[len(ref):]-sums[:-len(ref)])[::-1]
        corr = cross / np.sqrt(np.maximum(energy*power,1e-18))
        peaks = find_peaks(corr)[0]
        valid = peaks[corr[peaks] >= max(.78, corr.max()-.065)]
        if not len(valid):
            self.rejected += 1
            if self.rejected >= 3:
                self.last = None
            return None
        self.rejected = 0
        idx = valid[0]
        if self.last:
            costs = np.abs(np.log2((self.rate/(valid+self.lo))/self.last))
            nearest = np.argmin(costs)
            if costs[nearest] < .20:
                idx = valid[nearest]
        a,b,c = corr[idx-1:idx+2]
        lag = self.lo+idx+np.clip(.5*(a-c)/min(-1e-12,a-2*b+c),-.5,.5)
        measured = self.rate/lag
        if self.last and abs(math.log2(measured/self.last)) < .17:
            measured = .75*measured+.25*self.last
        self.last = measured
        return measured


class VoiceStream:
    """Feed arbitrary PCM16 packets, then finish. One instance per sentence."""
    def __init__(self, rate, config):
        if not isinstance(rate,int) or not 8000 <= rate <= 96000:
            raise ValueError("Expected 8–96 kHz PCM")
        self.rate, self.c = rate, config
        self.closed = False
        self.pending = bytearray()
        self.input_bytes = self.output_bytes = 0
        if config.neutral:
            return
        self.hop = round(rate*.012)
        self.n = 4*self.hop
        self.frame = np.zeros(self.n)
        self.ola = np.zeros(self.n)
        self.samples = np.arange(self.n,dtype=float)
        self.window = .5-.5*np.cos(2*np.pi*self.samples/self.n)
        self.skip = self.n-self.hop
        self.freq = np.fft.rfftfreq(self.n,1/rate)
        octaves = np.log2(np.maximum(1.,self.freq))
        def bump(center,width):
            return np.exp(-.5*((octaves-math.log2(center))/width)**2)
        db = config.bass/(1+(self.freq/180)**4)
        db += config.presence*bump(math.sqrt(2000*4000),.52)
        db += config.nasal/100*(2.8*bump(1050,.26)-.9*bump(1700,.33))
        self.filter = 10**(db/20)
        self.tracker = PitchTracker(rate)
        self.contour = deque(maxlen=round(4/.012))
        self.source_phase = self.output_phase = 0.
        self.semitones = None
        self.track_voice = any((config.base_pitch,config.expansion,config.formant))

    def _transpose(self,x,f0):
        pitch = 12*math.log2(f0)
        self.contour.append(pitch)
        deviation = pitch-float(np.median(self.contour))
        target = self.c.base_pitch + np.clip(deviation,-6,6)*self.c.expansion/100
        self.semitones = target if self.semitones is None else .65*self.semitones+.35*target
        ratio = 2**(self.semitones/12)
        # Pitch-synchronous overlap-add. Shift whole waveform grains in time;
        # their local spectra retain the source's vocal-tract resonances.
        period = self.rate/f0
        src_phase = self.source_phase+self.samples/period
        out_phase = self.output_phase+self.samples*ratio/period
        frac = out_phase % 1
        previous = src_phase-frac/ratio
        following = src_phase+(1-frac)/ratio
        offsets_a = (np.rint(previous)-previous)*period
        offsets_b = (np.rint(following)-following)*period
        w = .5-.5*np.cos(np.pi*frac)
        shifted = ((1-w)*np.interp(self.samples+offsets_a,self.samples,x)
                   + w*np.interp(self.samples+offsets_b,self.samples,x))
        self.source_phase = (self.source_phase+self.hop/period)%1
        self.output_phase = (self.output_phase+self.hop*ratio/period)%1
        return shifted

    def _block(self,block):
        h = self.hop
        self.frame[:-h] = self.frame[h:]
        self.frame[-h:] = block
        f0 = self.tracker(self.frame) if self.track_voice else None
        x = self.frame
        if f0 and (self.c.base_pitch or self.c.expansion):
            x = self._transpose(x,f0)
        elif not f0:
            self.source_phase = self.output_phase = 0.
            self.semitones = None
        spectrum = rfft(x*self.window)
        if f0 and self.c.formant:
            # Warp only the smooth log spectral envelope, retaining fine
            # harmonic structure, phase, timing and the fundamental.
            magnitude = np.abs(spectrum)
            logmag = np.log(np.maximum(magnitude,max(1e-8,magnitude.max()*1e-4)))
            cep = irfft(logmag,n=self.n)
            q = max(4,round(.62*self.rate/f0))
            cep[q:-q+1] = 0
            envelope = rfft(cep).real
            warped = np.interp(self.freq/(1+self.c.formant/100),self.freq,envelope)
            spectrum *= np.exp(np.clip(warped-envelope,-.85,.85))
        self.ola += irfft(spectrum*self.filter,n=self.n)*self.window/1.5
        out = self.ola[:h].copy()
        self.ola[:-h] = self.ola[h:]
        self.ola[-h:] = 0
        if self.skip:
            self.skip -= h
            return b""
        # A smooth peak knee affects only high peaks and prevents PCM wrap.
        hot = np.abs(out)>.94
        out[hot] = np.sign(out[hot])*(.94+.059*np.tanh((np.abs(out[hot])-.94)/.059))
        return np.clip(np.rint(out*32768),-32768,32767).astype("<i2").tobytes()

    def feed(self,pcm):
        if self.closed:
            raise ValueError("Voice stream already finished")
        self.input_bytes += len(pcm)
        if self.c.neutral:
            return pcm
        self.pending.extend(pcm)
        step = self.hop*2
        size = len(self.pending)//step*step
        data = np.frombuffer(bytes(self.pending[:size]),dtype="<i2").astype(float)/32768
        del self.pending[:size]
        result = b"".join(self._block(b) for b in data.reshape(-1,self.hop))
        self.output_bytes += len(result)
        return result

    def finish(self):
        if self.closed:
            return b""
        if self.input_bytes%2:
            raise ValueError("Incomplete PCM16 sample")
        self.closed = True
        if self.c.neutral:
            return b""
        need = self.input_bytes-self.output_bytes
        if not need:
            return b""
        step = self.hop*2
        data = bytes(self.pending).ljust(step,b"\0")
        out = bytearray(self._block(np.frombuffer(data,dtype="<i2").astype(float)/32768))
        while len(out)<need:
            out.extend(self._block(np.zeros(self.hop)))
        return bytes(out[:need])


def process_voice(pcm,rate,config):
    stream = VoiceStream(rate,config)
    return stream.feed(pcm)+stream.finish()

