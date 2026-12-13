from pathlib import Path
from tempfile import TemporaryDirectory
from PyQt5.QtGui import QImage
from app import Store

with TemporaryDirectory() as folder:
    root = Path(folder)
    store = Store(root)
    image = QImage(store.current()['file'])
    assert not image.isNull() and image.hasAlphaChannel()
    assert store.s['reminders'] == []
    store.s['size'] = 150
    store.save()
    assert Store(root, resume=True).s['size'] == 150
print('OK: default outfit, clean profile, settings round trip')
