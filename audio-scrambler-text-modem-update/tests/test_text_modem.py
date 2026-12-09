import sys
import numpy as np
import pytest
from scipy.signal import resample_poly, butter, sosfilt
from scrambler import text_modem as m, audio_io


@pytest.mark.parametrize('text',['Hello Abdel Karim','مرحبا كيفك؟','Hi 👋 مرحبا','ج'*64])
def test_arabic_english_emoji_and_max_length(text):
    signal,info=m.build_signal(text,'secret')
    decoded,stats=m.receive_signal(signal,m.RATE,'secret')
    assert decoded==text and stats['corrected_bits']==0
    assert info['duration']<60 and info['bytes']==len(text.encode('utf-8'))


def test_fresh_encryption_wrong_password_and_tamper():
    a=m.encrypt_message('Hello','password');b=m.encrypt_message('Hello','password')
    assert a!=b and b'Hello' not in a
    with pytest.raises(m.AuthenticationError):m.decrypt_message(a,'wrong')
    bad=bytearray(a);bad[-8]^=1
    with pytest.raises(audio_io.AudioError,match='CRC'):m.decrypt_message(bytes(bad),'password')


def test_secded_interleaved_burst_and_double_error():
    raw=bytes(range(64));bits=m.fec_encode(raw)
    bits[:8]^=1
    decoded,n=m.fec_decode(bits)
    assert decoded==raw and n==8
    bits=m.fec_encode(raw);bits[0]^=1;bits[8]^=1
    with pytest.raises(audio_io.AudioError,match='bit errors'):m.fec_decode(bits)


def test_single_bit_error_in_actual_tone_signal():
    text='Correct one bit';packet=m.encrypt_message(text,'pw');bits=m.fec_encode(packet)
    signal=m.modulate(packet)
    i=40;start=int(.3*m.RATE)+(len(m.SYNC)+i)*m.SYMBOL
    f=m.F0 if bits[i] else m.F1
    signal[start:start+m.SYMBOL]=.35*np.sin(2*np.pi*f*np.arange(m.SYMBOL)/m.RATE)
    result,stats=m.receive_signal(signal,m.RATE,'pw')
    assert result==text and stats['corrected_bits']==1


@pytest.mark.parametrize('condition',['delay','noise','echo','bandpass','clipping','44100','48000','clock_fast','clock_slow'])
def test_acoustic_channel_simulations(condition):
    signal,_=m.build_signal('مرحبا Acoustic 123','pw')
    rate=m.RATE
    if condition=='noise':
        n=np.random.default_rng(1).normal(size=len(signal));n*=np.sqrt(np.mean(signal**2)/np.mean(n*n))
        signal=signal+n # 0 dB broadband SNR before the tone detector
    elif condition=='echo':
        delay=round(.045*rate);signal=np.pad(signal,(0,delay))+.3*np.pad(signal,(delay,0))
    elif condition=='bandpass':signal=sosfilt(butter(3,[700,3000],btype='bandpass',fs=rate,output='sos'),signal)
    elif condition=='clipping':signal=np.clip(signal,-.12,.12)
    elif condition in ('44100','48000'):
        rate=int(condition);signal=resample_poly(signal,rate//100,m.RATE//100)
    elif condition=='clock_fast':signal=resample_poly(signal,1001,1000)
    elif condition=='clock_slow':signal=resample_poly(signal,999,1000)
    signal=np.pad(signal,(int(.237*rate)+23,0))*.05
    assert m.receive_signal(signal,rate,'pw')[0]=='مرحبا Acoustic 123'


def test_partial_signal_and_no_signal():
    x,_=m.build_signal('partial','pw')
    with pytest.raises(m.NeedMore):m.demodulate(x[:m.RATE*2],m.RATE)
    with pytest.raises(m.NoSignal):m.demodulate(np.zeros(m.RATE),m.RATE)
    with pytest.raises(m.NoSignal):m.demodulate(np.random.default_rng(4).normal(size=m.RATE*2),m.RATE)
    with pytest.raises(audio_io.AudioError):m.build_signal('ج'*65,'pw')
    with pytest.raises(audio_io.AudioError):m.build_signal('','pw')


def test_wav_roundtrip_stereo_and_optional_dependency(monkeypatch):
    x,_=m.build_signal('WAV signal','pw')
    data=audio_io.write_wav(x,m.RATE)
    y,rate=audio_io.read_audio(data)
    assert m.receive_signal(np.c_[y,y],rate,'pw')[0]=='WAV signal'
    monkeypatch.setitem(sys.modules,'cryptography.hazmat.primitives.ciphers.aead',None)
    with pytest.raises(audio_io.AudioError,match='requirements-text'):m.build_signal('Hi','pw')
