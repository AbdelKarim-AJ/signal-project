"""DeepFilterNet3 using the official self-contained deep-filter CPU engine.

Models and engine are upstream MIT/Apache-2.0, see models/deepfilternet3/.
Local temporary WAVs are removed after processing. No recording is uploaded.
"""
import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np
from scipy.signal import resample_poly, stft, istft
from scipy.ndimage import gaussian_filter
import soundfile as sf

from .audio_io import AudioError

ROOT = Path(__file__).resolve().parent.parent
MODEL = 'models/deepfilternet3/DeepFilterNet3_onnx.tar.gz'


def _verified_files(root=ROOT, engine=None):
    try:
        manifest = json.loads((root/'models/deepfilternet3/manifest.json').read_text())
        names = [MODEL] + ([] if engine is not None else ['tools/deep-filter.exe'])
        for name in names:
            path = root/name
            info = manifest['files'][name]
            if path.stat().st_size != info['size'] or hashlib.sha256(path.read_bytes()).hexdigest() != info['sha256']:
                raise ValueError('Checksum mismatch')
    except Exception as e:
        raise AudioError('AI Strong files are missing or damaged. Copy both models and tools '
                         'folders from the newest update ZIP into the project.') from e
    if engine is None:
        if platform.system() != 'Windows' or platform.machine().lower() not in ('amd64','x86_64'):
            raise AudioError('This AI Strong package includes the Windows 64-bit engine. '
                             'Use the manual filters on other platforms.')
        engine = root/'tools/deep-filter.exe'
    return Path(engine), root/MODEL


def suppress_residual(clean, reference, rate=48000):
    """Stable offline spectral floor estimate from likely pauses in the source.

    No recurrent state: later pauses cannot disable this stage. Only engages
    when the reference has enough lower-energy frames and useful level contrast.
    It is a noise estimate, not speaker detection; music/variable noise may fail.
    """
    clean = np.asarray(clean, dtype=float)
    reference = np.asarray(reference, dtype=float)
    if len(clean) < rate // 2:
        return clean.copy()
    nfft, hop = 2048, 512
    _, _, raw = stft(reference, fs=rate, nperseg=nfft, noverlap=nfft-hop,
                     boundary='zeros', padded=True)
    _, _, spectrum = stft(clean, fs=rate, nperseg=nfft, noverlap=nfft-hop,
                          boundary='zeros', padded=True)
    # Ignore boundary frames when selecting the noise profile.
    energy = np.mean(np.abs(raw)**2, axis=0)
    interior = energy[2:-2]
    if len(interior) < 20 or np.max(interior) < 1e-18:
        return clean.copy()
    threshold = np.percentile(interior, 25)
    quiet = energy <= threshold
    quiet[:2] = False
    quiet[-2:] = False
    if np.count_nonzero(quiet)*hop < rate*.2:
        return clean.copy()
    # Constant-level audio does not establish a credible pause profile.
    if np.percentile(interior, 90) < 2.5*max(float(np.median(energy[quiet])),1e-18):
        return clean.copy()
    power = np.abs(spectrum)**2
    # Higher percentile resists an early clean pause hiding later leaked noise.
    floor = np.percentile(power[:,quiet], 75, axis=1, keepdims=True)
    gain = np.sqrt(np.clip(1 - 1.25*floor/(power + 1e-20), .004, 1))
    gain = gaussian_filter(gain, sigma=(1.0, 1.5))
    _, result = istft(spectrum*gain, fs=rate, nperseg=nfft, noverlap=nfft-hop,
                      input_onesided=True, boundary=True)
    return result[:len(clean)]


def enhance(samples, rate, strength=1.0, postfilter=True, *, _engine=None):
    """Return aligned mono audio at original rate/length, with optional dry/wet mix.

    _engine is only used by QA to run the same upstream release on Linux.
    The shipped Windows app always uses its checksum-verified bundled engine.
    """
    x=np.asarray(samples,dtype=float)
    if (x.ndim!=1 or len(x)<2 or not np.all(np.isfinite(x))
            or not 8000<=rate<=96000 or not 0<=strength<=1):
        raise AudioError('AI Strong needs finite mono audio at 8–96 kHz and strength 0–100%.')
    if strength==0 or not np.any(x):
        return x.copy()
    engine, model = _verified_files(engine=_engine)
    scale=max(1.,float(np.max(np.abs(x))))
    divisor=math.gcd(int(rate),48000)
    source=resample_poly(x/scale,48000//divisor,int(rate)//divisor)
    # Resampling may overshoot even when the original was full-scale.
    headroom=max(1.,float(np.max(np.abs(source))))
    source=source/headroom
    with tempfile.TemporaryDirectory(prefix='audio-scrambler-ai-') as folder:
        folder=Path(folder);target=folder/'output';target.mkdir()
        input_path=folder/'input.wav'
        # The upstream CLI trims compensated delay without flushing its tail.
        # Feed 100 ms of trailing zeros and a complete final hop, then trim.
        padded = np.pad(source, (0, 4800 + (-len(source)) % 480))
        sf.write(input_path,padded,48000,subtype='FLOAT')
        command=[str(engine),'-m',str(model),'-D','-o',str(target)]
        if postfilter:
            command.extend(['--pf', '--pf-beta', '0.05'])
        command.append(str(input_path))
        options={'capture_output':True,'text':True,'errors':'replace','timeout':240}
        if platform.system()=='Windows':
            options['creationflags']=subprocess.CREATE_NO_WINDOW
        try:
            result=subprocess.run(command,**options)
        except subprocess.TimeoutExpired as e:
            raise AudioError('AI Strong took too long. Try a shorter recording.') from e
        except OSError as e:
            raise AudioError('The official AI Strong engine could not start. '
                             'Keep tools/deep-filter.exe in the project. '+str(e)) from e
        if result.returncode:
            details=(result.stderr or result.stdout)[-700:]
            raise AudioError('AI Strong engine failed: '+details)
        outputs=list(target.glob('*.wav'))
        if len(outputs)!=1:
            raise AudioError('AI Strong did not create one output WAV.')
        clean,out_rate=sf.read(outputs[0],dtype='float64')
    if out_rate!=48000 or clean.ndim!=1 or not np.all(np.isfinite(clean)):
        raise AudioError('AI Strong returned invalid audio.')
    # -D compensates model/STFT delay. Slight end padding is possible due to hops.
    if len(clean)<len(source):
        raise AudioError('AI Strong returned incomplete audio.')
    clean=clean[:len(source)]
    if postfilter:
        clean=suppress_residual(clean,source)
    clean=clean*scale*headroom
    back=resample_poly(clean,int(rate)//divisor,48000//divisor)
    if len(back)<len(x):
        raise AudioError('AI Strong returned an incomplete resampled recording.')
    return (1-strength)*x+strength*back[:len(x)]
