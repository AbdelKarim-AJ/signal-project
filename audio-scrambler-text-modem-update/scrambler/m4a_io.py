"""Optional local M4A/AAC decoding via FFmpeg, with bounded output.

Prefer an existing FFmpeg on PATH; otherwise imageio-ffmpeg supplies its binary.
This module never installs software or uploads audio.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np


def is_m4a(data):
    # ISO-BMFF (AAC/ALAC in M4A/MP4) or ADTS AAC; do not depend on a filename.
    return ((len(data)>=12 and data[4:8]==b'ftyp') or
            (len(data)>=2 and data[0]==0xff and data[1]&0xf6==0xf0))


def decoder_path():
    from .audio_io import AudioError
    installed=shutil.which('ffmpeg')
    if installed:
        return installed
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError, OSError) as e:
        raise AudioError('M4A/AAC needs a one-time decoder install. In the project Terminal run: '
                         '.\\.venv\\Scripts\\python.exe -m pip install -r requirements-m4a.txt') from e


def decode(data, max_seconds):
    from .audio_io import AudioError
    if len(data)>50*1024*1024:
        raise AudioError('The file is larger than 50 MB.')
    executable=decoder_path()
    rate=48000
    with tempfile.TemporaryDirectory(prefix='audio-scrambler-m4a-') as folder:
        source=Path(folder)/('input.m4a' if data[4:8]==b'ftyp' else 'input.aac')
        source.write_bytes(data)
        command=[executable,'-nostdin','-hide_banner','-loglevel','error',
                 '-protocol_whitelist','file,pipe','-i',str(source),
                 '-map','0:a:0','-vn','-ac','1','-ar',str(rate),
                 '-t',str(max_seconds+1),'-f','f32le','pipe:1']
        options={'capture_output':True,'timeout':90}
        if sys.platform=='win32':
            options['creationflags']=subprocess.CREATE_NO_WINDOW
        try:
            result=subprocess.run(command,**options)
        except subprocess.TimeoutExpired as e:
            raise AudioError('M4A decoding took too long. Try a shorter recording.') from e
        except OSError as e:
            raise AudioError('The M4A decoder could not start. Reinstall requirements-m4a.txt.') from e
    if result.returncode or not result.stdout or len(result.stdout)%4:
        raise AudioError("This file isn't readable audio. The M4A/AAC may be damaged or contain no audio.")
    samples=np.frombuffer(result.stdout,dtype='<f4').astype(float)
    if len(samples)>max_seconds*rate:
        raise AudioError(f'Recordings are limited to {max_seconds} seconds.')
    if not np.all(np.isfinite(samples)):
        raise AudioError('The recording contains invalid samples.')
    return samples,rate
