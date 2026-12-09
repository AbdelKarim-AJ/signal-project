"""Authenticated image encryption rendered as a lossless RGB noise PNG.

The encrypted PNG pixels carry the complete envelope; no sidecar or PNG text
metadata is needed. Decryption restores the exact original file bytes.
"""
import io
import math
import os
import struct
import warnings

from PIL import Image, ImageOps

from .audio_io import AudioError
from .text_modem import _aes, _key, AuthenticationError

MAGIC=b'IMGAES01'
MAX_FILE=20*1024*1024
MAX_PIXELS=20_000_000
FORMATS={'PNG':'png','JPEG':'jpg','WEBP':'webp','BMP':'bmp','GIF':'gif','TIFF':'tiff'}


def inspect_image(data,limit=MAX_FILE):
    if not data or len(data)>limit:
        raise AudioError('Choose an image file up to 20 MB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as im:
                if im.format not in FORMATS or im.width*im.height>MAX_PIXELS:
                    raise AudioError('Use PNG, JPEG, WEBP, BMP, GIF or TIFF up to 20 megapixels.')
                info={'format':im.format,'extension':FORMATS[im.format],
                      'width':im.width,'height':im.height,'bytes':len(data)}
                im.verify()
        return info
    except AudioError:raise
    except Exception as e:
        raise AudioError('This image is damaged or unsupported.') from e


def preview_png(data,edge=480):
    inspect_image(data,limit=MAX_FILE+2*1024*1024)
    try:
        with Image.open(io.BytesIO(data)) as im:
            preview=ImageOps.exif_transpose(im).convert('RGB')
            preview.thumbnail((edge,edge))
            out=io.BytesIO();preview.save(out,format='PNG')
            return out.getvalue()
    except Exception as e:
        raise AudioError('This image could not be displayed.') from e


def encrypt_image(data,password):
    info=inspect_image(data)
    salt,nonce=os.urandom(16),os.urandom(12)
    header=MAGIC+struct.pack('>I',len(data)+16)+salt+nonce
    envelope=header+_aes()(_key(password,salt)).encrypt(nonce,data,header)
    width=min(2048,max(128,math.ceil(math.sqrt(len(envelope)/3))))
    height=max(128,math.ceil(len(envelope)/(width*3)))
    pixels=envelope+os.urandom(width*height*3-len(envelope))
    image=Image.frombytes('RGB',(width,height),pixels)
    out=io.BytesIO();image.save(out,format='PNG',compress_level=1)
    info=dict(info,encrypted_width=width,encrypted_height=height,
              encrypted_bytes=len(out.getvalue()))
    return out.getvalue(),info


def decrypt_image(data,password):
    # Cipher PNG is larger than the 20 MB original limit due to RGB/padding/PNG.
    if not data or len(data)>MAX_FILE+2*1024*1024:
        raise AudioError('Choose an encrypted PNG made by this app (up to 22 MB).')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as im:
                if im.format!='PNG' or im.mode!='RGB' or im.width*im.height>MAX_PIXELS:
                    raise AudioError('Open the original encrypted RGB PNG made by this app.')
                raw=im.tobytes()
    except AudioError:raise
    except Exception as e:
        raise AudioError('The encrypted PNG is damaged or unsupported.') from e
    if len(raw)<56 or raw[:8]!=MAGIC:
        raise AudioError('This is not an encrypted image from this app, or its pixels were changed.')
    length=struct.unpack('>I',raw[8:12])[0]
    if not 17<=length<=MAX_FILE+16 or len(raw)<40+length:
        raise AudioError('The encrypted image header is damaged.')
    header=raw[:40];salt=raw[12:28];nonce=raw[28:40]
    AESGCM=_aes()
    try:
        original=AESGCM(_key(password,salt)).decrypt(nonce,raw[40:40+length],header)
    except AudioError:raise
    except Exception as e:
        raise AuthenticationError('Password incorrect or encrypted image was changed.') from e
    return original,inspect_image(original)
