"""Image encryption UI: a standalone cipher PNG moves between sender/receiver."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFileDialog, QLabel, QTabWidget, QVBoxLayout, QWidget

from scrambler import image_crypto
from scrambler.audio_io import AudioError
from .widgets import button, card, equal_row, label, password_field, row


class Images(QWidget):
    uses_recording=False

    def __init__(self,window):
        super().__init__();self.window_=window
        self.original=self.encrypted=self.incoming=self.restored=None
        self.tx_revision=self.rx_revision=0
        self.source_revision=0
        self.restored_extension='png'
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(16)
        layout.addWidget(row(label('Images','pageTitle'),None,label('AES-256-GCM','statusBadge')))
        layout.addWidget(label('Turn a picture into an encrypted noise PNG. Open that PNG with the password to recover the original.','muted',wrap=True))
        self.tabs=QTabWidget();sender=QWidget();receiver=QWidget()
        send=QVBoxLayout(sender);receive=QVBoxLayout(receiver)
        for panel in (send,receive):panel.setContentsMargins(0,18,0,0);panel.setSpacing(16)
        self.tabs.addTab(sender,'1  Encrypt image');self.tabs.addTab(receiver,'2  Open and decrypt')
        layout.addWidget(self.tabs)
        self.choose=button('Choose image…',on_click=self.open_image)
        self.source_name=label('PNG, JPEG, WEBP, BMP, GIF or TIFF · up to 20 MB','muted',wrap=True)
        self.tx_password=password_field(self.encrypt);self.tx_password.setPlaceholderText('Choose an image password')
        self.encrypt_button=button('Encrypt image','primary',self.encrypt);self.encrypt_button.setEnabled(False)
        send.addWidget(card(row(self.choose,self.source_name),row(self.tx_password,self.encrypt_button)))
        self.original_preview=self.preview_box('Your original image')
        self.encrypted_preview=self.preview_box('Encrypted PNG appears here')
        send.addWidget(equal_row(card(label('Original','title'),self.original_preview),
                                 card(label('Encrypted image','title'),self.encrypted_preview)))
        self.tx_status=label('Choose a picture and a password to begin.','muted',wrap=True)
        self.save_encrypted_button=button('Save encrypted PNG…','primary',self.save_encrypted)
        self.use_button=button('Try receiver on this laptop',on_click=self.use_encrypted)
        self.save_encrypted_button.setEnabled(False);self.use_button.setEnabled(False)
        send.addWidget(card(self.tx_status,row(self.save_encrypted_button,self.use_button,None),
            label('Transfer the encrypted PNG as a file. Keep its pixels unchanged; resizing, photo compression '
                  'or conversion to JPEG prevents recovery.','muted',wrap=True)))
        send.addStretch()
        self.open=button('Open encrypted PNG…',on_click=self.open_encrypted)
        self.incoming_name=label('Choose an encrypted PNG made by this app.','muted',wrap=True)
        self.rx_password=password_field(self.decrypt);self.rx_password.setPlaceholderText('Enter the same image password')
        self.decrypt_button=button('Decrypt image','primary',self.decrypt);self.decrypt_button.setEnabled(False)
        receive.addWidget(card(row(self.open,self.incoming_name),row(self.rx_password,self.decrypt_button)))
        self.restored_preview=self.preview_box('Recovered image appears here')
        self.restored_preview.setMinimumHeight(280)
        self.rx_status=label('No image received yet.','muted',wrap=True)
        self.save_restored_button=button('Save original image…','primary',self.save_restored)
        self.save_restored_button.setEnabled(False)
        receive.addWidget(card(label('Recovered original','title'),self.restored_preview,self.rx_status,
                               row(self.save_restored_button,None)))
        receive.addStretch();layout.addStretch()
        self.tx_password.textChanged.connect(self.invalidate_encrypted)
        self.rx_password.textChanged.connect(self.invalidate_restored)

    @staticmethod
    def preview_box(text):
        box=QLabel(text);box.setObjectName('imagePreview');box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.setMinimumSize(240,220)
        return box

    @staticmethod
    def put_preview(box,data):
        pixmap=QPixmap();pixmap.loadFromData(data,'PNG')
        box.setPixmap(pixmap.scaled(max(240,box.width()-24),220,
            Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))

    def clear(self):pass
    def shutdown(self):pass

    def invalidate_encrypted(self):
        self.tx_revision+=1;self.encrypted=None
        self.encrypt_button.setEnabled(self.original is not None and bool(self.tx_password.text()))
        self.encrypted_preview.clear();self.encrypted_preview.setText('Encrypted PNG appears here')
        self.save_encrypted_button.setEnabled(False);self.use_button.setEnabled(False)
        self.tx_status.setText('Ready to encrypt.' if self.original is not None else 'Choose a picture and a password to begin.')

    def invalidate_restored(self):
        self.rx_revision+=1;self.restored=None
        self.restored_preview.clear();self.restored_preview.setText('Recovered image appears here')
        self.save_restored_button.setEnabled(False)
        self.decrypt_button.setEnabled(self.incoming is not None and bool(self.rx_password.text()))

    def run_job(self,trigger,work,done,status):
        def wrapped():
            try:return work(),None
            except (AudioError,OSError) as e:return None,str(e)
        def finish(value):
            result,error=value
            if trigger is self.encrypt_button:
                trigger.setEnabled(self.original is not None and bool(self.tx_password.text()))
            elif trigger is self.decrypt_button:
                trigger.setEnabled(self.incoming is not None and bool(self.rx_password.text()))
            if error:
                status.setText(error);self.window_.fail(error)
            else:done(result)
        self.window_.runner.run(trigger,wrapped,finish)

    def open_image(self):
        path=self.window_.ask_open('Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff);;All files (*)')
        if path:self.load_image(path)

    def load_image(self,path):
        self.source_revision+=1
        revision=self.source_revision
        self.original=None;self.invalidate_encrypted()
        self.original_preview.clear();self.original_preview.setText("Loading image…")
        try:
            if path.stat().st_size>image_crypto.MAX_FILE:raise AudioError('Choose an image file up to 20 MB.')
            data=path.read_bytes()
        except OSError as e:return self.window_.fail(str(e))
        except AudioError as e:return self.window_.fail(str(e))
        def work():return image_crypto.inspect_image(data),image_crypto.preview_png(data)
        def done(result):
            if revision!=self.source_revision:return
            info,preview=result;self.original=data
            self.source_name.setText(f'{path.name} · {info["width"]} × {info["height"]} · {len(data)/1024:.0f} KB')
            self.put_preview(self.original_preview,preview)
            self.encrypt_button.setEnabled(bool(self.tx_password.text()))
            self.tx_status.setText('Ready to encrypt. The original file stays unchanged.')
        self.run_job(self.choose,work,done,self.tx_status)

    def encrypt(self):
        if not self.encrypt_button.isEnabled() or self.original is None:return
        data,password=self.original,self.tx_password.text();revision=self.tx_revision
        self.tx_status.setText('Encrypting image…')
        def work():
            cipher,info=image_crypto.encrypt_image(data,password)
            return cipher,info,image_crypto.preview_png(cipher)
        def done(result):
            if revision!=self.tx_revision:return
            self.encrypted,info,preview=result
            self.put_preview(self.encrypted_preview,preview)
            self.tx_status.setText(f'Encrypted PNG ready · {info["encrypted_width"]} × {info["encrypted_height"]} pixels · '
                f'{info["encrypted_bytes"]/1024:.0f} KB. Password required to recover the exact original file.')
            self.save_encrypted_button.setEnabled(True);self.use_button.setEnabled(True)
        self.run_job(self.encrypt_button,work,done,self.tx_status)

    def use_encrypted(self):
        if self.encrypted is None:return
        self.stage_incoming(self.encrypted,'Encrypted PNG from this laptop')
        if not self.rx_password.text():self.rx_password.setText(self.tx_password.text())
        self.tabs.setCurrentIndex(1)

    def stage_incoming(self,data,name):
        self.incoming=data;self.invalidate_restored();self.incoming_name.setText(name)
        self.rx_status.setText('Encrypted PNG loaded. Enter the password and press Decrypt image.')

    def open_encrypted(self):
        path=self.window_.ask_open('Encrypted image (*.png)')
        if path:self.load_encrypted(path)

    def load_encrypted(self,path):
        try:
            if path.stat().st_size>image_crypto.MAX_FILE+2*1024*1024:
                raise AudioError('Encrypted PNG must be up to 22 MB.')
            self.stage_incoming(path.read_bytes(),path.name)
            self.tabs.setCurrentIndex(1)
        except (OSError,AudioError) as e:self.window_.fail(str(e))

    def decrypt(self):
        if not self.decrypt_button.isEnabled() or self.incoming is None:return
        self.invalidate_restored();revision=self.rx_revision
        data,password=self.incoming,self.rx_password.text()
        self.rx_status.setText('Decrypting and authenticating image…')
        def work():
            original,info=image_crypto.decrypt_image(data,password)
            return original,info,image_crypto.preview_png(original)
        def done(result):
            if revision!=self.rx_revision:return
            self.restored,info,preview=result;self.restored_extension=info['extension']
            self.put_preview(self.restored_preview,preview)
            self.rx_status.setText(f'Original recovered · {info["width"]} × {info["height"]} · {info["format"]}. '
                                  'Restored file bytes match the original; no recompression.')
            self.save_restored_button.setEnabled(True)
        self.run_job(self.decrypt_button,work,done,self.rx_status)

    def save_bytes(self,name,data,filters):
        path,_=QFileDialog.getSaveFileName(self,'Save',str(Path(self.window_.folder)/name),filters)
        if not path:return
        try:Path(path).write_bytes(data);self.window_.folder=str(Path(path).parent)
        except OSError as e:self.window_.fail(f'The file could not be saved: {e}')

    def save_encrypted(self):
        if self.encrypted is not None:self.save_bytes('encrypted-image.png',self.encrypted,'PNG (*.png)')

    def save_restored(self):
        if self.restored is not None:
            ext=self.restored_extension
            self.save_bytes('restored-image.'+ext,self.restored,f'Original image (*.{ext});;All files (*)')
