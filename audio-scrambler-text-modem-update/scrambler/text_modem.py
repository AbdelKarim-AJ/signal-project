"""Password-encrypted UTF-8 messages over an audible 2-FSK acoustic channel.

TXM1 protocol, rate 100 symbols/s, 1200/2200 Hz, SECDED(13,8), interleaving.
The local demo uses this exact waveform/decoder; physical reception uses a mic.
This is a student acoustic modem, not an audited communications product.
"""
import hashlib
import math
import os
import struct
import zlib

import numpy as np
from scipy.signal import resample_poly

from .audio_io import AudioError

RATE, SYMBOL, F0, F1 = 16000, 160, 1200, 2200
MAX_BYTES = 128
MAGIC = b'TXM1'
SYNC = np.r_[np.tile([0,1],24), np.unpackbits(np.frombuffer(bytes.fromhex('d391c5a7'),np.uint8))].astype(np.uint8)
DATA_POS = np.array([3,5,6,7,9,10,11,12])-1


class NoSignal(AudioError): pass
class NeedMore(AudioError): pass
class AuthenticationError(AudioError): pass


def _aes():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM
    except ImportError as e:
        raise AudioError('Text and image encryption need a one-time install: '
                         '.\\.venv\\Scripts\\python.exe -m pip install -r requirements-text.txt') from e


def _key(password,salt):
    if not password or len(password)>256:
        raise AudioError('Enter a password (1–256 characters).')
    return hashlib.scrypt(password.encode('utf-8'),salt=salt,n=2**14,r=8,p=1,dklen=32)


def encrypt_message(text,password):
    encoded=text.encode('utf-8')
    if not 1<=len(encoded)<=MAX_BYTES:
        raise AudioError(f'Message must contain 1–{MAX_BYTES} UTF-8 bytes (Arabic uses more than one byte per letter).')
    header=MAGIC+struct.pack('>H',len(encoded))
    salt,nonce=os.urandom(16),os.urandom(12)
    body=header+salt+nonce+_aes()(_key(password,salt)).encrypt(nonce,encoded,header)
    return body+struct.pack('>I',zlib.crc32(body))


def decrypt_message(packet,password):
    if len(packet)<55 or packet[:4]!=MAGIC:
        raise AudioError('Invalid text modem packet.')
    size=struct.unpack('>H',packet[4:6])[0]
    if not 1<=size<=MAX_BYTES or len(packet)!=54+size:
        raise AudioError('Invalid message length.')
    if zlib.crc32(packet[:-4])!=struct.unpack('>I',packet[-4:])[0]:
        raise AudioError('Transmission damaged: CRC failed. Replay the signal.')
    AESGCM=_aes()
    try:
        data=AESGCM(_key(password,packet[6:22])).decrypt(packet[22:34],packet[34:-4],packet[:6])
    except AudioError:
        raise
    except Exception as e:
        # AES-GCM deliberately gives no plaintext on authentication failure.
        raise AuthenticationError('Password incorrect or message authentication failed.') from e
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError as e:
        raise AudioError('Received text is not valid UTF-8.') from e


def fec_encode(data):
    bits=np.unpackbits(np.frombuffer(data,np.uint8)).reshape(-1,8)
    words=np.zeros((len(bits),13),np.uint8)
    words[:,DATA_POS]=bits
    positions=np.arange(1,13)
    for p in (1,2,4,8):
        words[:,p-1]=np.bitwise_xor.reduce(words[:,:12][:,(positions&p)!=0],axis=1)
    words[:,12]=np.bitwise_xor.reduce(words[:,:12],axis=1)
    # Interleave eight codewords: consecutive channel errors hit separate bytes.
    pad=(-len(words))%8
    words=np.pad(words,((0,pad),(0,0)))
    return words.reshape(-1,8,13).transpose(0,2,1).reshape(-1)


def fec_decode(bits):
    bits=np.asarray(bits,np.uint8)
    if len(bits)%104:
        raise NeedMore('Waiting for a complete data block.')
    words=bits.reshape(-1,13,8).transpose(0,2,1).reshape(-1,13).copy()
    positions=np.arange(1,13)
    syndrome=np.zeros(len(words),np.uint8)
    for p in (1,2,4,8):
        syndrome|=np.bitwise_xor.reduce(words[:,:12][:,(positions&p)!=0],axis=1)*p
    parity=np.bitwise_xor.reduce(words,axis=1)
    if np.any((syndrome!=0)&(parity==0)) or np.any(syndrome>12):
        raise AudioError('Too many bit errors. Move closer, reduce background noise and replay.')
    corrected=int(np.count_nonzero(parity))
    idx=np.flatnonzero((syndrome!=0)&(parity==1))
    words[idx,syndrome[idx]-1]^=1
    return np.packbits(words[:,DATA_POS].reshape(-1)).tobytes(),corrected


def modulate(packet):
    bits=np.r_[SYNC,fec_encode(packet)]
    time=np.arange(SYMBOL)/RATE
    tones=np.array([np.sin(2*np.pi*f*time) for f in (F0,F1)])
    # Integer tone cycles per symbol keep the sine phase continuous at boundaries.
    waveform=.35*tones[bits].reshape(-1)
    return np.pad(waveform,(int(.3*RATE),int(.3*RATE))).astype(np.float32)


def build_signal(text,password):
    packet=encrypt_message(text,password)
    signal=modulate(packet)
    return signal,{'bytes':len(text.encode('utf-8')),'packet_bytes':len(packet),
        'duration':len(signal)/RATE,'coded_bits':len(fec_encode(packet)),
        'cipher_hex':packet[34:-4].hex(),'binary':''.join(f'{b:08b}' for b in packet)}


def _tone_scores(x):
    # Energy in a sliding 70%-symbol window: phase-independent quadrature detector.
    width=int(.7*SYMBOL)
    t=np.arange(len(x))/RATE
    energies=[]
    for frequency in (F0,F1):
        integral=np.r_[0,np.cumsum(x*np.exp(-2j*np.pi*frequency*t))]
        energies.append(np.abs(integral[width:]-integral[:-width])**2)
    return (energies[1]-energies[0])/(energies[1]+energies[0]+1e-18),width


def _sync_candidates(scores,width):
    signs=SYNC.astype(float)*2-1
    found=[]
    for phase in range(0,SYMBOL,16):
        indices=np.arange(phase,len(scores),SYMBOL,dtype=int)
        if len(indices)<len(SYNC):continue
        quality=np.correlate(scores[indices],signs,mode='valid')/len(SYNC)
        for j in np.argsort(quality)[-3:]:
            if quality[j]>.76:
                # scores index is window start; convert to nominal symbol start.
                start=float(indices[j]-(SYMBOL-width)/2)
                found.append((float(quality[j]),start))
    chosen=[]
    for quality,start in sorted(found,reverse=True):
        if all(abs(start-old[1])>SYMBOL/2 for old in chosen):
            chosen.append((quality,start))
        if len(chosen)==4:break
    return chosen


def demodulate(samples,rate):
    x=np.asarray(samples,float)
    if x.ndim==2:x=x.mean(axis=1)
    if x.ndim!=1 or not np.all(np.isfinite(x)) or not 8000<=rate<=96000:
        raise AudioError('Use finite mono/stereo modem audio at 8–96 kHz.')
    if len(x)>rate*60:
        raise AudioError('Receive recordings are limited to 60 seconds.')
    divisor=math.gcd(int(rate),RATE)
    x=resample_poly(x,RATE//divisor,int(rate)//divisor)
    if len(x)<RATE//2 or np.max(np.abs(x),initial=0)<1e-7:
        raise NoSignal('No modem signal yet. Listen before playing Send.')
    x=x-np.mean(x)
    x/=max(float(np.max(np.abs(x))),1e-12)
    scores,width=_tone_scores(x)
    candidates=_sync_candidates(scores,width)
    if not candidates:
        raise NoSignal('No valid start signal found. Replay from the beginning.')
    incomplete=False
    # Retry small symbol-clock variations and timing shifts; CRC selects the valid
    # packet. This tolerates modest playback/recording clock differences.
    for quality,start in candidates:
        for drift in (0,.0005,-.0005,.001,-.001,.0015,-.0015,.002,-.002):
            symbol=SYMBOL*(1+drift)
            for shift in (0,-8,8,-16,16):
                payload=start+len(SYNC)*symbol+shift
                def decisions(count):
                    centers=payload+np.arange(count)*symbol+(symbol-width)/2
                    indices=np.rint(centers).astype(int)
                    if indices[-1]>=len(scores):raise NeedMore('Signal found; waiting for the rest of the message.')
                    if indices[0]<0:raise NoSignal('Incomplete start signal.')
                    return (scores[indices]>0).astype(np.uint8)
                try:
                    header,_=fec_decode(decisions(104))
                    if header[:4]!=MAGIC:continue
                    size=struct.unpack('>H',header[4:6])[0]
                    if not 1<=size<=MAX_BYTES:continue
                    n=54+size
                    packet,corrected=fec_decode(decisions(math.ceil(n/8)*104))
                    packet=packet[:n]
                    if zlib.crc32(packet[:-4])!=struct.unpack('>I',packet[-4:])[0]:continue
                    return packet,{'corrected_bits':corrected,'sync_quality':quality,
                        'packet_bytes':n,'clock_adjustment':drift}
                except NeedMore:
                    incomplete=True
                except AudioError:
                    continue
    if incomplete:
        raise NeedMore('Signal found; waiting for the complete message. Keep listening or replay.')
    raise AudioError('Signal detected but corrupted. Move laptops closer and replay; do not denoise the signal.')


def receive_signal(samples,rate,password):
    packet,stats=demodulate(samples,rate)
    return decrypt_message(packet,password),stats
