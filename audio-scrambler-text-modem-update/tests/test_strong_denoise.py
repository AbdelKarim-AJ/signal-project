from pathlib import Path
import hashlib,json
import numpy as np
import pytest
from scrambler import strong_denoise,cleanup,pipeline,audio_io

ENGINE=Path('/workspace/scratch/4bbbcfc23003/qa/deep-filter')


def test_bundle_integrity():
    root=strong_denoise.ROOT
    manifest=json.loads((root/'models/deepfilternet3/manifest.json').read_text())
    for name,info in manifest['files'].items():
        data=(root/name).read_bytes()
        assert len(data)==info['size']
        assert hashlib.sha256(data).hexdigest()==info['sha256']
    assert (root/'tools/deep-filter.exe').read_bytes()[:2]==b'MZ'


def test_validation_bypass_and_silence():
    x=np.ones(200)*.1
    assert np.array_equal(strong_denoise.enhance(x,16000,0),x)
    assert np.all(strong_denoise.enhance(np.zeros(200),16000)==0)
    for x in ([],[1,np.nan],[[1,2]]):
        with pytest.raises(audio_io.AudioError): strong_denoise.enhance(x,16000)


@pytest.mark.parametrize('rate',[8000,16000,44100,48000,96000])
def test_official_engine_rate_length_and_recovery(rate):
    if not ENGINE.exists(): pytest.skip('Linux official QA engine not installed')
    x=np.random.default_rng(2).normal(0,.04,int(rate*.2)+17)
    y=strong_denoise.enhance(x,rate,_engine=ENGINE)
    assert len(y)==len(x) and np.all(np.isfinite(y))
    assert not np.allclose(x,y)
    enc,meta=pipeline.encrypt(y,rate,'pw')
    enc,_,m=audio_io.read_encrypted(audio_io.write_wav(enc,rate,meta))
    out=pipeline.decrypt(enc,m,'pw')
    assert cleanup.metrics(y,out)['snr']>80


def test_strength_blend_and_tail():
    if not ENGINE.exists(): pytest.skip('Linux official QA engine not installed')
    # Tail is nonzero in input: it must survive framing and retain exact length.
    x=np.random.default_rng(4).normal(0,.05,17003)
    full=strong_denoise.enhance(x,16000,_engine=ENGINE)
    mixed=strong_denoise.enhance(x,16000,.3,_engine=ENGINE)
    assert np.allclose(mixed,.7*x+.3*full)
    assert np.any(abs(full[-512:])>1e-8)


def test_windows_command_and_padding(monkeypatch):
    from types import SimpleNamespace
    calls=[]
    monkeypatch.setattr(strong_denoise.platform,'system',lambda:'Windows')
    monkeypatch.setattr(strong_denoise.platform,'machine',lambda:'AMD64')
    monkeypatch.setattr(strong_denoise.subprocess,'CREATE_NO_WINDOW',0x08000000,raising=False)
    def run(command,**options):
        import soundfile as sf
        calls.append((command,options))
        x,r=sf.read(command[-1]);assert len(x)%480==0
        target=Path(command[command.index('-o')+1]);sf.write(target/'input.wav',x,r,subtype='FLOAT')
        return SimpleNamespace(returncode=0,stdout='',stderr='')
    monkeypatch.setattr(strong_denoise.subprocess,'run',run)
    x=np.random.default_rng(1).normal(0,.01,1001)
    y=strong_denoise.enhance(x,48000)
    assert np.allclose(y,x,atol=1e-8)
    command,options=calls[0]
    assert command[0].endswith('deep-filter.exe') and '--pf' in command and '-D' in command
    assert options['creationflags']==0x08000000


def test_residual_floor_during_pause_and_speech_restart():
    rate=48000
    t=np.arange(8*rate)/rate
    speech=.2*np.sin(2*np.pi*700*t)
    speech[rate*2:rate*5]=0
    noise=np.random.default_rng(71).normal(0,.012,len(t))
    reference=speech+noise
    # Simulate an AI output which leaks the background from a pause onward.
    leaked=speech+noise*np.where(t<2,.05,1)
    out=strong_denoise.suppress_residual(leaked,reference)
    pause=slice(rate*3,rate*4)
    restart=slice(rate*6,rate*7)
    assert len(out)==len(reference) and np.all(np.isfinite(out))
    assert np.mean(out[pause]**2) < np.mean(leaked[pause]**2)*.5
    assert cleanup.metrics(speech[restart],out[restart])['snr'] > cleanup.metrics(speech[restart],leaked[restart])['snr']


def test_residual_stage_leaves_uninformative_reference_alone():
    x=np.ones(48000)*.1
    assert np.array_equal(strong_denoise.suppress_residual(x,x),x)
    short=np.ones(1000)*.1
    assert np.array_equal(strong_denoise.suppress_residual(short,short),short)
