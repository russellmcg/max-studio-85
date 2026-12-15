"""Local speech using the bundled prompt and a pinned OmniVoice model."""
from functools import lru_cache
from pathlib import Path
from threading import Lock
from concurrent.futures import ThreadPoolExecutor
import numpy as np

REVISION = "c5fdb5ccb189668d56333f77ba2629f4cd7535f4"
_lock = Lock()
# Keep CUDA handles and warm-up on the same thread for every reply.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="max-tts")

def assets():
    from huggingface_hub import snapshot_download
    from huggingface_hub.constants import HF_HUB_CACHE
    folder = Path(HF_HUB_CACHE) / "models--k2-fsa--OmniVoice" / "snapshots" / REVISION
    required = ("config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
                "audio_tokenizer/config.json", "audio_tokenizer/model.safetensors",
                "audio_tokenizer/preprocessor_config.json")
    if all((folder / name).is_file() for name in required):
        return str(folder)
    return snapshot_download("k2-fsa/OmniVoice", revision=REVISION)

@lru_cache(maxsize=1)
def load():
    import torch
    from omnivoice import OmniVoice
    from omnivoice.models.omnivoice import VoiceClonePrompt
    gpu = torch.cuda.is_available() and torch.cuda.mem_get_info()[0] >= 4 * 1024**3
    if not gpu:
        torch.set_num_threads(min(8, torch.get_num_threads()))
    model = OmniVoice.from_pretrained(assets(), device_map="cuda:0" if gpu else "cpu",
                                     dtype=torch.float16 if gpu else torch.float32)
    with np.load(Path(__file__).with_name("presenter.npz"), allow_pickle=False) as data:
        prompt = VoiceClonePrompt(ref_audio_tokens=torch.from_numpy(data["tokens"]).long(),
                                  ref_text=str(data["text"]), ref_rms=float(data["rms"]))
    return model, prompt

def prepare():
    """Load the model in the background under the same lock as synthesis."""
    model, _ = load_locked()
    if model.device.type == "cuda":
        # Exercise the decoder before the first request and keep the wake reply ready.
        speak("You're on the air. What's up?")


def load_locked():
    with _lock:
        return load()


def speak(text):
    if text == "You're on the air. What's up?":
        return wake_audio()
    return synthesize(text)


@lru_cache(maxsize=1)
def wake_audio():
    return synthesize("You're on the air. What's up?")


def _generate(model, prompt, text):
    """Called under _lock. Replay only the deterministic transformer pass.

    OmniVoice updates its input buffers in place at each of ten iterations.
    Keep those exact buffers alive for one generation and leave sampling,
    decoding and effects untouched. Never reuse a graph across utterances.
    """
    import torch
    def generate():
        return model.generate(text=text, voice_clone_prompt=prompt, num_step=10)[0]

    if model.device.type != 'cuda' or getattr(model, '_max_no_graph', False):
        return generate()
    original = model.forward
    graph = inputs = result = None

    def replay(*args, **kw):
        nonlocal graph, inputs, result
        if (args or set(kw) != {'input_ids','attention_mask','audio_mask'}
                or kw['input_ids'].shape[0] != 2 or kw['input_ids'].shape[-1] > 1536):
            return original(*args, **kw)
        if inputs is None or any(inputs[k] is not v for k,v in kw.items()):
            inputs = kw
            graph = torch.cuda.CUDAGraph()
            graph.capture_begin(capture_error_mode='thread_local')
            try:
                result = original(**kw)
            finally:
                graph.capture_end()
        graph.replay()
        return result

    # Warm kernels once using regular execution before capturing on a side stream.
    if not hasattr(model, '_max_stream'):
        warm = torch.cuda.Stream(device=model.device, priority=-1)
        warm.wait_stream(torch.cuda.current_stream(model.device))
        with torch.cuda.stream(warm):
            audio = generate()
        model._max_stream = warm
        return audio

    stream = model._max_stream
    caller = torch.cuda.current_stream(model.device)
    stream.wait_stream(caller)
    try:
        with torch.cuda.stream(stream):
            model.forward = replay
            try:
                return generate()
            finally:
                model.forward = original
    except (RuntimeError, AttributeError) as exc:
        model._max_no_graph = True
        print(f"GPU replay unavailable, using regular speech synthesis ({type(exc).__name__})")
    finally:
        caller.wait_stream(stream)
    return generate()


def synthesize(text):
    from scipy.signal import resample_poly
    with _lock:
        model, prompt = load()
        if model.device.type == 'cuda':
            samples = _worker.submit(_generate, model, prompt, text).result()
        else:
            samples = _generate(model, prompt, text)
        samples = resample_poly(np.asarray(samples).reshape(-1),16000,model.sampling_rate)
        if not samples.size or not np.isfinite(samples).all():
            raise ValueError("Invalid speech output")
        return (np.clip(samples,-1,1)*32767).astype("<i2").tobytes()
