import io
import pytest
from PIL import Image,PngImagePlugin
from scrambler import image_crypto as c
from scrambler.audio_io import AudioError
from scrambler.text_modem import AuthenticationError


def sample(fmt):
    image=Image.new('RGB',(90,60),'#258ad5')
    for x in range(45):
        for y in range(30):image.putpixel((x,y),(x*5,y*7,80))
    out=io.BytesIO();image.save(out,format=fmt)
    return out.getvalue()


@pytest.mark.parametrize('fmt',['PNG','JPEG','WEBP','BMP','GIF','TIFF'])
def test_exact_original_bytes_are_restored_from_standalone_png(fmt):
    original=sample(fmt)
    cipher,info=c.encrypt_image(original,'كلمة سر password')
    with Image.open(io.BytesIO(cipher)) as im:
        assert im.format=='PNG' and im.mode=='RGB'
    restored,meta=c.decrypt_image(cipher,'كلمة سر password')
    assert restored==original and meta['format']==fmt
    assert c.preview_png(restored).startswith(b'\x89PNG')


def test_fresh_cipher_wrong_password_and_modified_pixels():
    original=sample('PNG');a,_=c.encrypt_image(original,'pw');b,_=c.encrypt_image(original,'pw')
    assert a!=b
    with pytest.raises(AuthenticationError):c.decrypt_image(a,'wrong')
    with Image.open(io.BytesIO(a)) as im:
        raw=bytearray(im.tobytes());raw[60]^=1
        damaged=Image.frombytes('RGB',im.size,bytes(raw));out=io.BytesIO();damaged.save(out,format='PNG')
    with pytest.raises(AuthenticationError):c.decrypt_image(out.getvalue(),'pw')


def test_png_metadata_and_compression_not_required():
    original=sample('JPEG');cipher,_=c.encrypt_image(original,'pw')
    with Image.open(io.BytesIO(cipher)) as im:
        out=io.BytesIO();im.save(out,format='PNG',compress_level=9)
    assert c.decrypt_image(out.getvalue(),'pw')[0]==original


def test_normal_or_broken_images_are_not_decrypted():
    for data in (b'not image',sample('PNG')):
        with pytest.raises(AudioError):c.decrypt_image(data,'pw')
    with pytest.raises(AudioError):c.encrypt_image(b'bad','pw')
    with pytest.raises(AudioError):c.encrypt_image(sample('PNG'),'')
