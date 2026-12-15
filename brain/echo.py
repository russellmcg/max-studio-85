"""Local computer speaker echo reference. Timestamps are in perf_counter seconds.

The mic and speaker can be different Windows devices. Match their actual clocks
and estimate several delayed echo paths from the played waveform. All analysis
runs on the input worker; the PortAudio callbacks only hand off small PCM blocks.
Robot speakers do not report DAC timing and are intentionally excluded.
"""
from collections import deque
import math
import threading
import time

import numpy as np
from scipy.signal import correlate

RATE = 16000


class AcousticEcho:
    def __init__(self, delay_ms=240):
        self.delay = int(delay_ms * RATE / 1000)
        self._lock = threading.Lock()
        self._history = deque(maxlen=128)
        self._next = None
        self._metrics = dict(reference_blocks=0, mic_blocks=0, cancelled_blocks=0,
                             erle_db=None, matched_delay_ms=None, last_dsp_ms=None)

    def reference(self, pcm, dac_time):
        if not pcm:
            return
        data = bytes(pcm)
        with self._lock:
            # Timestamp jitter of independent callbacks should not splice samples
            # from contiguous output blocks, but genuine device gaps must remain.
            if self._next is not None and abs(dac_time-self._next) < .004:
                dac_time = self._next
            self._history.append((dac_time, data))
            self._next = dac_time + len(data) / (2*RATE)
            self._metrics['reference_blocks'] += 1

    def discard_after(self, when):
        """A stream abort discards queued but not-yet-audible output samples."""
        with self._lock:
            kept = deque(maxlen=self._history.maxlen)
            for t, pcm in self._history:
                count = max(0, min(len(pcm)//2, round((when-t)*RATE)))
                if count:
                    kept.append((t, pcm[:2*count]))
            self._history = kept
            self._next = None

    def snapshot(self):
        with self._lock:
            return dict(self._metrics, implementation='timestamped sparse adaptive echo filter',
                        scope='Windows computer playback and computer microphone')

    def _bank(self, when, n):
        start = when-self.delay/RATE
        # Allow a 10 ms clock discrepancy for separate WDM/WASAPI endpoints.
        end = when+n/RATE+.010
        with self._lock:
            self._metrics['mic_blocks'] += 1
            recent = tuple((t,p) for t,p in self._history if t<end and t+len(p)/(2*RATE)>start)
        if not recent:
            return None
        bank = np.zeros(n+self.delay+160, np.float32)
        for t, pcm in recent:
            buf = np.frombuffer(pcm,dtype='<i2')
            i = round((t-start)*RATE)
            lo,hi = max(0,i),min(len(bank),i+len(buf))
            if hi>lo:
                bank[lo:hi] = buf[lo-i:hi-i] / 32768.0
        return bank

    def clean(self, mic, adc_time):
        mic = np.asarray(mic,dtype=np.float32)
        n = len(mic)
        if n < 64:
            return mic
        st = time.perf_counter()
        ref = self._bank(adc_time,n)
        if ref is None or np.max(abs(ref)) < .002:
            return mic
        total = float(mic @ mic)
        if total < 1.e-9:
            return mic
        residual = mic.copy()
        cumulative = np.r_[0.,np.cumsum(ref.astype(np.float64)**2)]
        energy = cumulative[n:]-cumulative[:-n]
        inv = 1/np.sqrt(np.maximum(energy,n*.0008**2))
        peaks=[]; paths=[]
        # Matching pursuit handles direct sound and early reflections, including
        # inverted polarity. Only waveform-correlated energy is subtracted.
        for k in range(6):
            power=float(residual @ residual)
            if power <= total*1.e-5:
                break
            dots=correlate(ref,residual,mode='valid',method='fft')
            normalized=abs(dots)*inv/math.sqrt(power)
            at=int(np.argmax(normalized)); conf=float(normalized[at])
            if conf < (.48 if k==0 else .28) or energy[at] < n*.001**2:
                break
            gain=float(dots[at]/energy[at])
            if abs(gain)>3.0:
                break
            paths.append(at)
            residual -= gain * ref[at:at+n]
            peaks.append(conf)
        if not peaks:
            return mic
        ratio=max(1.e-8,float(residual@residual)/total)
        # Suppress residual room tails only on echo-dominated frames. Independent
        # near-end speech stays in residual and feeds the regular VAD/recognizer.
        if ratio < .055 and peaks[0]>.88:
            residual *= max(.07,ratio/.055)
        with self._lock:
            self._metrics.update(cancelled_blocks=self._metrics['cancelled_blocks']+1,
                erle_db=round(-10*math.log10(ratio),2),
                matched_delay_ms=round((self.delay-paths[0])*1000/RATE,2),
                last_dsp_ms=round((time.perf_counter()-st)*1000,2))
        return residual

runtime = AcousticEcho()

