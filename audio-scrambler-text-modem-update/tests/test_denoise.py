import sys
from types import SimpleNamespace
import numpy as np
import pytest
from scrambler import denoise, audio_io, pipeline, cleanup


class IdentitySession:
    def __init__(self, stage):
        self.stage=stage
    def get_inputs(self):
        return [SimpleNamespace(name='audio',shape=[1,1,257 if self.stage==1 else 512]),
                SimpleNamespace(name='state',shape=[1,2,128,2])]
    def run(self, _, feeds):
        # Rectangular overlap-add has four overlapping frames.
        return [np.ones_like(feeds['audio']) if self.stage==1 else feeds['audio']/4,
                feeds['state']]


@pytest.mark.parametrize('n',[2,127,128,129,513,16001])
def test_delay_alignment_and_tail(n):
    x=np.random.default_rng(n).normal(0,.1,n)
    y=denoise._enhance_16k(x,[IdentitySession(1),IdentitySession(2)])
    assert len(y)==n
    assert np.allclose(y,x,atol=1e-7)
    assert abs(y[-1]-x[-1])<1e-7


@pytest.mark.parametrize('rate',[8000,16000,44100,48000,96000])
def test_real_model_supported_rates_and_roundtrip(rate):
    pytest.importorskip('onnxruntime')
    x=np.random.default_rng(2).normal(0,.05,int(rate*.2)+17)
    y=denoise.enhance(x,rate)
    assert len(y)==len(x) and np.all(np.isfinite(y))
    assert not np.allclose(y,x)
    encrypted,meta=pipeline.encrypt(y,rate,'pw')
    enc,_,m=audio_io.read_encrypted(audio_io.write_wav(encrypted,rate,meta))
    recovered=pipeline.decrypt(enc,m,'pw')
    assert cleanup.metrics(y,recovered)['snr']>80


def test_bypass_validation_and_missing_runtime(monkeypatch):
    x=np.ones(100)*.1
    assert np.array_equal(denoise.enhance(x,16000,0),x)
    assert np.all(denoise.enhance(np.zeros(200),44100)==0)
    for bad in ([np.nan,.1], [], [[1,2]]):
        with pytest.raises(audio_io.AudioError): denoise.enhance(bad,16000)
    monkeypatch.setitem(sys.modules,'onnxruntime',None)
    with pytest.raises(audio_io.AudioError,match='requirements-ai'):
        denoise.enhance(x,16000)


def test_missing_models_clear_error(tmp_path):
    pytest.importorskip('onnxruntime')
    with pytest.raises(audio_io.AudioError,match='missing or damaged'):
        denoise.enhance(np.ones(100),16000,model_dir=tmp_path)


def test_strength_mix_and_recurrent_reset():
    pytest.importorskip('onnxruntime')
    x=np.random.default_rng(5).normal(0,.05,8100)
    full=denoise.enhance(x,16000)
    mixed=denoise.enhance(x,16000,.4)
    assert np.allclose(mixed,.6*x+.4*full)
    assert np.array_equal(full,denoise.enhance(x,16000))
