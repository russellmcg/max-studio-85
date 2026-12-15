"""Windows PCM playback. The device callback consumes processed audio at the hardware clock."""
import asyncio
import queue
import time
import numpy as np
from . import echo

class OutputUnavailable(Exception):
    """Raised only before a stream has consumed any audio."""

class Standby:
    """Open the speaker while the answer is generated. Never consume a reply early."""
    conservative = False
    def __init__(self, rate, block_ms):
        import sounddevice as sd
        self.handlers = None
        self.stream = sd.RawOutputStream(samplerate=rate,channels=1,dtype="int16",
            blocksize=max(1,round(rate*block_ms/1000)),latency="low" if self.conservative else .040,
            callback=self.write,finished_callback=self.finished)
        try:
            self.stream.start()
        except BaseException:
            self.stream.close()
            raise

    def write(self,out,frames,timing,status):
        if status and status.output_underflow:
            # Restore the device's normal buffering on subsequent turns.
            Standby.conservative = True
        handlers=self.handlers
        if handlers is None:
            out[:]=bytes(len(out))
        else:
            handlers[0](out,frames,timing,status)

    def finished(self):
        if self.handlers:
            self.handlers[1]()

def release_unused(future):
    if not future.cancelled() and future.exception() is None:
        standby=future.result()
        if standby.handlers is None:
            asyncio.get_running_loop().run_in_executor(None,standby.stream.close)

async def play(reply,first,block_ms,rate,muted=lambda:False):
    import sounddevice as sd
    loop=asyncio.get_running_loop()
    done=asyncio.Event()
    reply.output_stop=asyncio.Event()
    pending=memoryview(first)
    played=0
    audible=False
    mouth_time=0
    sent=set()

    def schedule_mouth(level):
        task=loop.create_task(reply._send_mouth(level))
        sent.add(task)
        task.add_done_callback(sent.discard)

    def present(offset,wall,data,level):
        nonlocal mouth_time
        if done.is_set() or reply.cancel.is_set():
            return
        reply.track.play_from(offset,wall,offset+len(data))
        if wall>=mouth_time:
            schedule_mouth(level)
            mouth_time=wall+.035

    def callback(out,frames,timing,status):
        nonlocal pending,played,audible
        out[:]=bytes(len(out))
        if reply.cancel.is_set():
            raise sd.CallbackAbort
        pos=0
        final=False
        while pos<len(out):
            if not pending:
                try:
                    chunk=reply.audio.get_nowait()
                except queue.Empty:
                    break
                if chunk is None:
                    final=True
                    break
                pending=memoryview(chunk)
                continue
            n=min(len(pending),len(out)-pos)
            out[pos:pos+n]=pending[:n]
            pos+=n
            pending=pending[n:]
        if muted():out[:]=bytes(len(out))
        # Tap exactly the final speaker reference, including underrun silence.
        if rate == echo.RATE:
            echo.runtime.reference(out,time.perf_counter()+max(0,timing.outputBufferDacTime-timing.currentTime))
        if pos:
            lag=max(0,timing.outputBufferDacTime-timing.currentTime)
            wall=time.time()+lag
            if not played:
                reply.tl.mark("speaking")
                if hasattr(reply,"trace"):reply.trace.named.update(dac=time.perf_counter()+lag,dac_wall=wall)
            pcm=bytes(out[:pos])
            x=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
            if not audible:
                nz=np.flatnonzero(x)
                if len(nz):
                    audible=True
                    from . import diagnostics
                    diagnostics.event(getattr(reply,"diag",None),"dac",time.perf_counter_ns()+round(1e9*(lag+int(nz[0])/rate)))
            level=float(np.sqrt(np.mean(x*x)))
            # Update the track when this callback's samples reach the DAC.
            def enqueue(offset=played,when=wall,data=pcm,rms=level):
                loop.call_later(max(0,when-time.time()),present,offset,when,data,rms)
            loop.call_soon_threadsafe(enqueue)
            played+=pos
        if final:
            raise sd.CallbackStop

    def finished():
        loop.call_soon_threadsafe(done.set)

    def open_stream():
        stream=sd.RawOutputStream(samplerate=rate,channels=1,dtype="int16",
            blocksize=max(1,round(rate*block_ms/1000)),latency="low",callback=callback,
            finished_callback=finished)
        try:
            stream.start()
        except BaseException:
            stream.close()
            raise
        return stream
    try:
        ready=getattr(reply,"standby",None)
        standby=None
        if ready is not None:
            try:standby=await asyncio.shield(ready)
            except Exception:pass  # Retry normally after a transient device failure.
        if standby and standby.stream.active:
            stream=standby.stream
            standby.handlers=(callback,finished)
        else:
            stream=await asyncio.to_thread(open_stream)
    except Exception as exc:
        if not played:raise OutputUnavailable(str(exc)) from exc
        raise
    ended=asyncio.create_task(done.wait())
    stopped=asyncio.create_task(reply.output_stop.wait())
    try:
        await asyncio.wait((ended,stopped),return_when=asyncio.FIRST_COMPLETED)
        if stopped.done() and not done.is_set():
            await asyncio.to_thread(stream.abort)
            echo.runtime.discard_after(time.perf_counter())
    finally:
        ended.cancel()
        stopped.cancel()
        reply.output_stop=None
        done.set()
        await asyncio.to_thread(stream.close)
        from . import diagnostics
        diagnostics.event(getattr(reply,"diag",None),"play_end",last=True)
        for task in tuple(sent):
            task.cancel()
        await reply._send_mouth(-1)
