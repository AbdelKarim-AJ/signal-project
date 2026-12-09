"""Offline speech enhancement with the pretrained MIT-licensed DTLN model.

Inference follows breizhn/DTLN real_time_processing_onnx.py (Nils L. Westhausen).
Two recurrent stages run locally on CPU. No audio is uploaded, no model is
trained, and no speaker identity is selected. See models/dtln/LICENSE.
"""
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

from .audio_io import AudioError
from .transforms import fft, ifft

MODEL_DIR = Path(__file__).resolve().parent.parent / 'models' / 'dtln'
RATE, BLOCK, HOP = 16000, 512, 128
DELAY = BLOCK-HOP


def _sessions(model_dir):
    try:
        import onnxruntime as ort
    except (ImportError, OSError) as e:
        raise AudioError('Auto Denoise needs ONNX Runtime. In the project Terminal run: '
                         '.\\.venv\\Scripts\\python.exe -m pip install -r requirements-ai.txt') from e
    try:
        manifest = json.loads((model_dir / 'manifest.json').read_text())
        for name in ('model_1.onnx', 'model_2.onnx'):
            content = (model_dir / name).read_bytes()
            if hashlib.sha256(content).hexdigest() != manifest['files'][name]['sha256']:
                raise ValueError('Model checksum mismatch')
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        return [ort.InferenceSession(str(model_dir/name), sess_options=options,
                                    providers=['CPUExecutionProvider'])
                for name in ('model_1.onnx','model_2.onnx')]
    except Exception as e:
        raise AudioError('The bundled DTLN model is missing or damaged. Copy the models '
                         'folder from the update ZIP into the project, then try again.') from e


def _enhance_16k(x, sessions):
    """Preserve length, flush the OLA tail, and remove the known 384-sample delay."""
    feeds = [{i.name: np.zeros([d if isinstance(d,int) else 1 for d in i.shape],np.float32)
              for i in session.get_inputs()} for session in sessions]
    names = [[i.name for i in s.get_inputs()] for s in sessions]
    count = math.ceil((len(x)+DELAY)/HOP)
    padded = np.pad(x,(0,count*HOP-len(x))).astype(np.float32)
    in_buffer = np.zeros(BLOCK,np.float32)
    out_buffer = np.zeros(BLOCK,np.float32)
    output = np.zeros(count*HOP,np.float32)
    for idx in range(count):
        in_buffer[:-HOP] = in_buffer[HOP:]
        in_buffer[-HOP:] = padded[idx*HOP:(idx+1)*HOP]
        spectrum = fft(in_buffer)[:BLOCK//2+1]
        magnitude = np.abs(spectrum).reshape(1,1,-1).astype(np.float32)
        feeds[0][names[0][0]] = magnitude
        mask, state = sessions[0].run(None,feeds[0])
        feeds[0][names[0][1]] = state
        estimated = (magnitude*mask).reshape(-1)*np.exp(1j*np.angle(spectrum))
        full = np.r_[estimated,np.conj(estimated[-2:0:-1])]
        block = ifft(full).real.reshape(1,1,BLOCK).astype(np.float32)
        feeds[1][names[1][0]] = block
        processed, state = sessions[1].run(None,feeds[1])
        feeds[1][names[1][1]] = state
        out_buffer[:-HOP] = out_buffer[HOP:]
        out_buffer[-HOP:] = 0
        out_buffer += processed.reshape(BLOCK)
        output[idx*HOP:(idx+1)*HOP] = out_buffer[:HOP]
    return output[DELAY:DELAY+len(x)].astype(float)


def enhance(samples, rate, strength=1.0, model_dir=None):
    """Mono audio at the app's supported rates; output has original rate and length.

    strength is an aligned dry/wet mix, not a promise about quality. Model audio
    is band-limited by its fixed 16 kHz rate, even when returned at 44.1/48 kHz.
    Recurrent state is reset for every recording. Sessions have no network calls.
    """
    x = np.asarray(samples,dtype=float)
    if (x.ndim != 1 or len(x) < 2 or not np.all(np.isfinite(x))
            or not 8000 <= rate <= 96000 or not 0 <= strength <= 1):
        raise AudioError('Auto Denoise needs finite mono audio at 8–96 kHz and strength 0–100%.')
    if strength == 0 or not np.any(x):
        return x.copy()
    sessions = _sessions(Path(model_dir) if model_dir is not None else MODEL_DIR)
    scale = max(1.0,float(np.max(np.abs(x))))
    divisor = math.gcd(int(rate),RATE)
    at_16k = resample_poly(x/scale,RATE//divisor,int(rate)//divisor)
    cleaned = _enhance_16k(at_16k,sessions)
    back = resample_poly(cleaned,int(rate)//divisor,RATE//divisor)*scale
    back = np.pad(back,(0,max(0,len(x)-len(back))))[:len(x)]
    if not np.all(np.isfinite(back)):
        raise AudioError('The AI model produced invalid samples.')
    return (1-strength)*x + strength*back
