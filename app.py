import ctypes
import copy
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys
import time
import uuid
from PyQt5 import QtCore, QtGui, QtWidgets
from companion import Companion, CompanionPanel, DEFAULTS

ROOT = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent
ASSETS = Path(getattr(sys, '_MEIPASS', ROOT)) / 'assets'
MIN_PET_SIZE = 80
MAX_PET_SIZE = 280
DEFAULT_PET_SIZE = 180
PET_SIZE_STEP = 10

STYLE = '''QWidget {font-family: "Microsoft YaHei UI"; font-size: 13px; color:#514554;}
QDialog {background:#fff8fb;} QLabel#title {font-size:25px; font-weight:600; color:#a34b71;}
QPushButton {background:#f7dbe7; border:1px solid #edbed1; border-radius:9px; padding:9px 14px;}
QPushButton:hover {background:#f1c5d8;} QPushButton:disabled {color:#aaa; background:#eee;}
QLineEdit,QPlainTextEdit,QComboBox,QListWidget {background:white; border:1px solid #ead5de; border-radius:8px; padding:7px;}
QListWidget::item {padding:8px;} QListWidget::item:selected {background:#f8dce7; color:#853755;}
QGroupBox {border:1px solid #eddae2; border-radius:10px; margin-top:15px; padding-top:16px;}
QGroupBox::title {subcontrol-origin:margin; left:12px; color:#a34b71;}
'''

def write_json(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, path)

class Store:
    def __init__(self, root=ROOT, resume=False):
        self.folder = root / 'data'
        self.folder.mkdir(parents=True, exist_ok=True)
        self.outfits = self.folder / 'outfits'
        self.outfits.mkdir(exist_ok=True)
        self.path = self.folder / 'settings.json'
        self.s = {'outfits': [], 'mode':'sequence', 'daily':False, 'startup_random':True, 'size':DEFAULT_PET_SIZE, 'motion':True,
                  'day':'', 'selected':'rose', 'seed':uuid.uuid4().hex}
        self.s.update(copy.deepcopy(DEFAULTS))
        if self.path.exists():
            self.s.update(json.loads(self.path.read_text(encoding='utf-8')))
        if self.s['movement'] not in ('固定','散步'): self.s['movement']='固定'
        replies=self.s.get('head_replies')
        replies=list(dict.fromkeys(line.strip() for line in replies if isinstance(line,str) and line.strip())) if isinstance(replies,list) else []
        self.s['head_replies']=replies or list(DEFAULTS['head_replies'])
        for obsolete in ('endpoint','model','key'):
            self.s.pop(obsolete,None)
        self.s['daily'] = False
        self.s['size'] = max(MIN_PET_SIZE,min(MAX_PET_SIZE,self.s['size']))
        if not self.s['outfits']:
            self.s['outfits'] = [{'id':'rose', 'name':'玫瑰与晨光', 'file':str(ASSETS / 'rose.png')}]
        # Resolve bundled paths after moving the application folder.
        self.s['outfits'][0]['file'] = str(ASSETS / 'rose.png')
        for outfit in self.s['outfits'][1:]:
            outfit['file'] = str(self.outfits / Path(outfit['file']).name)
        for outfit in self.s['outfits']:
            outfit.pop('category', None)
            outfit.setdefault('favorite', False)
        self.advance()
        if self.s['startup_random'] and not resume:
            self.randomize()

    def save(self):
        write_json(self.path, self.s)

    def advance(self, today=None):
        today = today or dt.date.today()
        day = today.isoformat()
        ids = [o['id'] for o in self.s['outfits']]
        changed = self.s['day'] != day
        if self.s['selected'] not in ids:
            self.s['selected'] = ids[0]
        if changed and self.s['daily'] and self.s['day']:
            old = dt.date.fromisoformat(self.s['day'])
            delta = max(1, (today-old).days)
            current = ids.index(self.s['selected'])
            if self.s['mode'] == 'sequence':
                self.s['selected'] = ids[(current+delta) % len(ids)]
            else:
                choices = [i for i in ids if i != self.s['selected']] or ids
                self.s['selected'] = random.Random(self.s['seed']+day).choice(choices)
        self.s['day'] = day
        self.save()
        return changed

    def select(self, outfit_id):
        self.s['selected'] = outfit_id
        self.s['day'] = dt.date.today().isoformat()
        self.save()

    def randomize(self):
        pool = [o for o in self.s['outfits'] if o.get('favorite')] if self.s['favorites_only'] else []
        ids = [o['id'] for o in (pool or self.s['outfits'])]
        choices = [oid for oid in ids if oid != self.s['selected']] or ids
        self.select(random.choice(choices))

    def current(self):
        return next(o for o in self.s['outfits'] if o['id'] == self.s['selected'])

    def add(self, pixmap, name):
        oid = uuid.uuid4().hex
        file = self.outfits / (oid+'.png')
        if not pixmap.save(str(file), 'PNG'):
            raise OSError('图片保存失败')
        self.s['outfits'].append({'id':oid, 'name':name, 'file':str(file), 'favorite':False})
        self.select(oid)

def has_transparency(pixmap):
    im = pixmap.toImage().convertToFormat(QtGui.QImage.Format_ARGB32)
    if not im.hasAlphaChannel():
        return False
    for y in range(0, im.height(), max(1, im.height()//64)):
        for x in range(0, im.width(), max(1, im.width()//64)):
            if QtGui.qAlpha(im.pixel(x,y)) < 250:
                return True
    return False

class ThumbSignals(QtCore.QObject):
    ready = QtCore.pyqtSignal(str, QtGui.QImage)


class ThumbJob(QtCore.QRunnable):
    def __init__(self, path, signals):
        super().__init__()
        self.path, self.signals = path, signals

    def run(self):
        # Only QImage is used outside the GUI thread.
        try:
            raw = Path(self.path).read_bytes()
        except OSError:
            raw = b''
        image = QtGui.QImage.fromData(raw).scaled(144,170,QtCore.Qt.KeepAspectRatio,QtCore.Qt.SmoothTransformation)
        self.signals.ready.emit(self.path, image)


class Wardrobe(QtWidgets.QDialog):
    def __init__(self, pet):
        super().__init__()
        self.pet, self.store = pet, pet.store
        self.setWindowTitle('暖暖的小衣柜')
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE)
        screen_height=QtWidgets.QApplication.primaryScreen().availableGeometry().height()
        self.resize(760,min(680,max(420,screen_height-80)))
        outer=QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        scroll=QtWidgets.QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        content=QtWidgets.QWidget(); scroll.setWidget(content); outer.addWidget(scroll)
        layout = QtWidgets.QVBoxLayout(content)
        title = QtWidgets.QLabel('暖暖的小衣柜'); title.setObjectName('title'); layout.addWidget(title)
        layout.addWidget(QtWidgets.QLabel('每次打开，遇见一套新的可爱。双击套装即可穿上。'))
        filters = QtWidgets.QHBoxLayout(); layout.addLayout(filters)
        self.search = QtWidgets.QLineEdit(); self.search.setPlaceholderText('搜索套装名字'); filters.addWidget(self.search)
        self.only_favorites = QtWidgets.QCheckBox('只看收藏'); filters.addWidget(self.only_favorites)
        self.search.textChanged.connect(self.refresh)
        self.only_favorites.toggled.connect(self.refresh)
        row = QtWidgets.QHBoxLayout(); layout.addLayout(row)
        self.list = QtWidgets.QListWidget(); self.list.setIconSize(QtCore.QSize(72,85)); row.addWidget(self.list, 1)
        self.preview = QtWidgets.QLabel(); self.preview.setFixedSize(240,260)
        self.preview.setAlignment(QtCore.Qt.AlignCenter); row.addWidget(self.preview)
        self.list.currentRowChanged.connect(self.preview_selected)
        self.list.itemDoubleClicked.connect(lambda _:self.wear())
        actions = QtWidgets.QHBoxLayout(); layout.addLayout(actions)
        for text, fn in [('穿上这套',self.wear),('随机换一套',pet.random_outfit),('添加 Q 版套装',self.import_image),('移出衣柜',self.remove)]:
            b = QtWidgets.QPushButton(text); b.clicked.connect(fn); actions.addWidget(b)
        organize = QtWidgets.QHBoxLayout(); layout.addLayout(organize)
        for text, fn in [('收藏 / 取消收藏', self.favorite), ('重命名', self.rename)]:
            b=QtWidgets.QPushButton(text); b.clicked.connect(fn); organize.addWidget(b)
        self.favorites_random=QtWidgets.QCheckBox('随机换装只选收藏'); self.favorites_random.setChecked(self.store.s['favorites_only']); organize.addWidget(self.favorites_random)
        self.favorites_random.toggled.connect(self.save_controls)
        settings = QtWidgets.QHBoxLayout(); layout.addLayout(settings)
        self.startup_random = QtWidgets.QCheckBox('每次启动随机换装'); self.startup_random.setChecked(self.store.s['startup_random']); settings.addWidget(self.startup_random)
        self.motion = QtWidgets.QCheckBox('轻晃与跳动'); self.motion.setChecked(self.store.s['motion']); settings.addWidget(self.motion)
        settings.addWidget(QtWidgets.QLabel('大小'))
        self.size = QtWidgets.QSlider(QtCore.Qt.Horizontal); self.size.setRange(MIN_PET_SIZE,MAX_PET_SIZE); self.size.setValue(self.store.s['size']); settings.addWidget(self.size)
        self.startup_random.toggled.connect(self.save_controls)
        self.motion.toggled.connect(self.save_controls); self.size.valueChanged.connect(self.save_controls)
        hint=QtWidgets.QLabel('添加新套装：先在聊天里生成并确认 Q 版透明图片，再把保存的图片拖到暖暖身上。\n也可以点击“添加 Q 版套装”选择图片，预览后加入衣柜。')
        hint.setWordWrap(True); layout.addWidget(hint)
        self.thumbs = {}
        self.pending = set()
        self.pool = QtCore.QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.signals = ThumbSignals(self)
        self.signals.ready.connect(self.thumb_ready, QtCore.Qt.QueuedConnection)
        self.refresh()

    def thumb_ready(self, path, image):
        self.pending.discard(path)
        if image.isNull() or not any(o['file']==path for o in self.store.s['outfits']): return
        icon = QtGui.QIcon(QtGui.QPixmap.fromImage(image))
        self.thumbs[path] = icon
        for item in self.thumb_items.get(path, []):
            item.setIcon(icon)

    def refresh(self, *_):
        self.thumb_items = {}
        paths = {o['file'] for o in self.store.s['outfits']}
        self.thumbs = {k:v for k,v in self.thumbs.items() if k in paths}
        current=self.list.currentItem()
        selected=current.data(QtCore.Qt.UserRole) if current else self.store.s['selected']
        query=self.search.text().strip().casefold()
        self.list.blockSignals(True)
        self.list.clear()
        for o in self.store.s['outfits']:
            if query and query not in o['name'].casefold(): continue
            if self.only_favorites.isChecked() and not o.get('favorite'): continue
            path = o['file']
            item = QtWidgets.QListWidgetItem(self.thumbs.get(path, QtGui.QIcon()), ('♥ ' if o.get('favorite') else '')+o['name'])
            self.thumb_items.setdefault(path, []).append(item)
            if path not in self.thumbs and path not in self.pending:
                self.pending.add(path)
                self.pool.start(ThumbJob(path, self.signals))
            item.setData(QtCore.Qt.UserRole, o['id']); self.list.addItem(item)
            if o['id']==selected: self.list.setCurrentItem(item)
        if self.list.currentRow()<0: self.list.setCurrentRow(0)
        self.list.blockSignals(False); self.preview_selected(self.list.currentRow())

    def selected_outfit(self):
        item=self.list.currentItem()
        return next((o for o in self.store.s['outfits'] if item and o['id']==item.data(QtCore.Qt.UserRole)),None)

    def favorite(self):
        o=self.selected_outfit()
        if o: o['favorite']=not o.get('favorite'); self.store.save(); self.refresh()

    def rename(self):
        o=self.selected_outfit()
        if not o: return
        value,ok=QtWidgets.QInputDialog.getText(self,'套装名字','名字',text=o['name'])
        if ok and value.strip(): o['name']=value.strip(); self.store.save(); self.refresh()

    def preview_selected(self, index):
        o=self.selected_outfit()
        if o:
            pix = QtGui.QPixmap(o['file'])
            self.preview.setPixmap(pix.scaled(230,250,QtCore.Qt.KeepAspectRatio,QtCore.Qt.SmoothTransformation))
        else: self.preview.clear()

    def save_controls(self):
        self.store.s.update(startup_random=self.startup_random.isChecked(),
                            motion=self.motion.isChecked(), size=self.size.value(), favorites_only=self.favorites_random.isChecked())
        self.store.save(); self.pet.resize_pet()

    def wear(self):
        item = self.list.currentItem()
        if item:
            self.store.select(item.data(QtCore.Qt.UserRole)); self.pet.load_outfit()

    def remove(self):
        o=self.selected_outfit()
        if not o: return
        if o['id']=='rose':
            QtWidgets.QMessageBox.information(self,'保留参考形象','第一套是内置形象，需要保留。'); return
        self.store.s['outfits'].remove(o)
        self.store.advance(); self.pet.load_outfit(); self.refresh()

    def accept_image(self, pix, default_name):
        if pix.isNull():
            QtWidgets.QMessageBox.warning(self,'图片无法打开','请使用有效的 PNG 或 WebP 图片。'); return
        if not has_transparency(pix):
            QtWidgets.QMessageBox.warning(self,'需要透明背景','这张图片没有透明背景。请先在聊天里生成 Q 版透明图片，再保存为 PNG 后导入。'); return
        dialog = QtWidgets.QDialog(self); dialog.setWindowTitle('新套装预览'); dialog.setStyleSheet(STYLE)
        box = QtWidgets.QVBoxLayout(dialog); preview = QtWidgets.QLabel()
        preview.setAlignment(QtCore.Qt.AlignCenter)
        preview.setPixmap(pix.scaled(330,360,QtCore.Qt.KeepAspectRatio,QtCore.Qt.SmoothTransformation)); box.addWidget(preview)
        name = QtWidgets.QLineEdit(default_name); box.addWidget(name)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Save).setText('加入衣柜')
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText('暂不保存')
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); box.addWidget(buttons)
        if dialog.exec_()==QtWidgets.QDialog.Accepted:
            self.store.add(pix, name.text().strip() or '新套装'); self.pet.load_outfit(); self.refresh()

    def import_image(self):
        file,_ = QtWidgets.QFileDialog.getOpenFileName(self,'导入透明桌宠外观','','图片 (*.png *.webp)')
        if file: self.accept_image(QtGui.QPixmap(file), Path(file).stem)

    def closeEvent(self, event):
        # Retain the wardrobe so it can be reopened.
        event.ignore(); self.hide()

class Pet(QtWidgets.QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store; self.wardrobe = None; self.drag = None; self.dragged = False
        self.jumping=False; self.frame_key=None; self.phase = 0.; self.jump_start = 0.; self.pix = QtGui.QPixmap()
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.Tool)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setToolTip('拖动暖暖 · 滚轮缩放 · 双击衣柜 · 拖入 Q 版透明图片加入衣柜')
        self.load_outfit()
        screen = QtWidgets.QApplication.primaryScreen().availableGeometry()
        pos = store.s.get('position', [screen.right()-self.width()-35, screen.bottom()-self.height()-25])
        self.move(*pos); self.clamp()
        self.timer = QtCore.QTimer(self); self.timer.timeout.connect(self.animate); self.timer.setTimerType(QtCore.Qt.PreciseTimer); self.last_frame=time.monotonic()
        self.tray = QtWidgets.QSystemTrayIcon(QtGui.QIcon(str(ASSETS/'rose.png')),self)
        self.tray.setToolTip('暖暖桌宠 · 右键打开衣柜')
        self.tray_menu = self.menu()
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(lambda reason:self.open_wardrobe() if reason==QtWidgets.QSystemTrayIcon.DoubleClick else None)
        self.tray.show()
        self.companion=Companion(self)
        self.panel=None

    def load_outfit(self):
        self.pix = QtGui.QPixmap(self.store.current()['file']); self.resize_pet()

    def resize_pet(self):
        h = self.store.s['size']; w = round(h*self.pix.width()/max(1,self.pix.height()))
        self.resize(w+40,h+60); self.update()
        if hasattr(self,'companion'): self.sync_timer()

    def sync_timer(self):
        c=self.companion
        active=self.isVisible() and not c.quiet and (self.store.s['motion'] or
            time.monotonic()-self.jump_start<.55 or self.jumping or
            (self.store.s['movement']=='散步' and (c.target is not None or time.monotonic()>=c.next_move)))
        if active and not self.timer.isActive():
            self.last_frame=time.monotonic()
            self.timer.start(33)
        elif not active: self.timer.stop()

    def showEvent(self,event):
        super().showEvent(event)
        if hasattr(self,'companion'): self.sync_timer()

    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)

    def moveEvent(self,event):
        super().moveEvent(event)
        if hasattr(self,'companion'):
            for widget in (self.companion.bubble,self.companion.countdown):
                if widget.isVisible(): widget.place()

    def set_size(self, size):
        self.store.s['size'] = max(MIN_PET_SIZE,min(MAX_PET_SIZE,size))
        self.resize_pet(); self.clamp(); self.store.save()
        if self.wardrobe:
            with QtCore.QSignalBlocker(self.wardrobe.size): self.wardrobe.size.setValue(self.store.s['size'])

    def wheelEvent(self,event):
        delta=event.angleDelta().y()
        if delta:
            self.set_size(self.store.s['size']+(PET_SIZE_STEP if delta>0 else -PET_SIZE_STEP))
            event.accept()

    def mouseDoubleClickEvent(self,event):
        if event.button()==QtCore.Qt.LeftButton:
            self.drag=None
            self.open_wardrobe()

    def clamp(self):
        screens = QtWidgets.QApplication.screens()
        g = next((s.availableGeometry() for s in screens if s.availableGeometry().intersects(self.frameGeometry())),screens[0].availableGeometry())
        self.move(max(g.left(),min(self.x(),g.right()-self.width()+1)),max(g.top(),min(self.y(),g.bottom()-self.height()+1)))

    def animate(self):
        self.companion.animate()
        now=time.monotonic()
        jumping=now-self.jump_start<.55
        if self.isVisible() and not self.companion.quiet and (self.store.s['motion'] or jumping or self.jumping):
            self.phase += min(.1,now-self.last_frame)
            self.update()
        self.last_frame=now
        self.jumping=jumping
        self.sync_timer()

    def paintEvent(self,event):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        quiet=hasattr(self,'companion') and self.companion.quiet
        motion = self.store.s['motion'] and not quiet; t = time.monotonic()-self.jump_start
        jump = math.sin(t/.55*math.pi)*22 if 0<t<.55 and not quiet else 0
        p.translate(self.width()/2,self.height()/2-jump)
        if motion: p.rotate(math.sin(self.phase*1.6)*1.3)
        h = self.store.s['size']; w = h*self.pix.width()/max(1,self.pix.height())
        key=(self.pix.cacheKey(),h,self.devicePixelRatioF())
        if self.frame_key!=key:
            self.frame_key=key
            self.frame=self.pix.scaledToHeight(min(self.pix.height(),round(h*key[2]*2)),QtCore.Qt.SmoothTransformation)
        p.drawPixmap(QtCore.QRectF(-w/2,-h/2,w,h),self.frame,QtCore.QRectF(self.frame.rect()))

    def mousePressEvent(self,event):
        if event.button()==QtCore.Qt.LeftButton:
            self.drag = event.globalPos()-self.pos(); self.press_pos = event.globalPos(); self.dragged = False

    def mouseMoveEvent(self,event):
        if self.drag is not None:
            if (event.globalPos()-self.press_pos).manhattanLength()>4 and not self.dragged:
                self.dragged=True
            self.move(event.globalPos()-self.drag)

    def mouseReleaseEvent(self,event):
        if event.button()==QtCore.Qt.LeftButton and self.drag is not None:
            self.jump_start=time.monotonic(); self.sync_timer()
            if not self.dragged:
                self.companion.interact(event.pos().y()<self.height()*.43)
            self.drag=None; self.clamp(); self.store.s['position']=[self.x(),self.y()]; self.store.save(); self.update()
            self.companion.reset_anchor()

    def contextMenuEvent(self,event):
        menu=self.menu(); menu.exec_(event.globalPos()); menu.deleteLater()

    def image_from_drop(self, mime):
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    file=Path(url.toLocalFile())
                    if file.is_file() and file.suffix.lower() in {'.png','.jpg','.jpeg','.webp'}:
                        return str(file)
        return None

    def dragEnterEvent(self,event):
        if self.image_from_drop(event.mimeData()): event.acceptProposedAction()

    def dropEvent(self,event):
        source=self.image_from_drop(event.mimeData())
        if not source: return
        event.acceptProposedAction()
        QtCore.QTimer.singleShot(0,lambda:self.add_outfit(source))

    def add_outfit(self, source=None):
        self.open_wardrobe()
        if source:
            self.wardrobe.accept_image(QtGui.QPixmap(source),Path(source).stem)
        else:
            self.wardrobe.import_image()

    def startup_key(self):
        import winreg
        return winreg.OpenKey(winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\CurrentVersion\Run', 0, winreg.KEY_READ | winreg.KEY_SET_VALUE)

    def startup_enabled(self, key):
        import winreg
        try:
            command, kind = winreg.QueryValueEx(key, 'NikkiPet')
        except FileNotFoundError:
            return False
        if kind != winreg.REG_SZ or command != '"'+sys.executable+'"':
            raise ValueError('已有其他同名启动项，未覆盖。')
        return True

    def startup_action(self, menu):
        import winreg
        action = menu.addAction('开机自启动')
        action.setCheckable(True)
        def refresh():
            try:
                with self.startup_key() as key:
                    action.setChecked(self.startup_enabled(key))
                action.setEnabled(True)
            except (OSError, ValueError):
                action.setEnabled(False)
        def toggle(enabled):
            try:
                with self.startup_key() as key:
                    current = self.startup_enabled(key)
                    if enabled and not current:
                        winreg.SetValueEx(key, 'NikkiPet', 0, winreg.REG_SZ, '"'+sys.executable+'"')
                    elif current and not enabled:
                        winreg.DeleteValue(key, 'NikkiPet')
            except (OSError, ValueError) as exc:
                QtWidgets.QMessageBox.warning(self,'开机自启动',str(exc))
            refresh()
        action.triggered.connect(toggle)
        menu.aboutToShow.connect(refresh)
        refresh()


    def menu(self):
        menu=QtWidgets.QMenu(self); menu.setStyleSheet(STYLE)
        menu.addAction('打开衣柜',self.open_wardrobe); menu.addAction('随机换一套',self.random_outfit)
        menu.addAction('添加新套装…',lambda:self.add_outfit())
        menu.addAction('放大一点',lambda:self.set_size(self.store.s['size']+PET_SIZE_STEP))
        menu.addAction('缩小一点',lambda:self.set_size(self.store.s['size']-PET_SIZE_STEP))
        menu.addAction('跳一下',lambda:setattr(self,'jump_start',time.monotonic()))
        menu.addAction('陪伴设置 / 提醒 / 专注',self.open_panel)
        menu.addAction('摸摸头',lambda:self.companion.interact(True))
        if sys.platform=='win32' and getattr(sys,'frozen',False): self.startup_action(menu)
        quiet=menu.addAction('勿扰模式'); quiet.setCheckable(True); quiet.setChecked(self.store.s['quiet']); quiet.toggled.connect(lambda checked:self.companion.set_option('quiet',checked))
        roam=menu.addAction('桌面散步'); roam.setCheckable(True); roam.setChecked(self.store.s['movement']=='散步'); roam.toggled.connect(lambda checked:self.companion.set_option('movement','散步' if checked else '固定'))
        menu.addAction('隐藏 / 显示暖暖',lambda:self.companion.toggle_hidden())
        menu.addSeparator(); menu.addAction('退出桌宠',self.quit)
        return menu

    def open_panel(self,focus=False):
        if self.panel is None: self.panel=CompanionPanel(self,STYLE)
        if focus: self.panel.tabs.setCurrentWidget(self.panel.focus_page)
        self.panel.update_status()
        self.panel.showNormal(); self.panel.raise_(); self.panel.activateWindow()

    def open_wardrobe(self):
        if self.wardrobe is None: self.wardrobe=Wardrobe(self)
        self.wardrobe.setWindowState(self.wardrobe.windowState() & ~QtCore.Qt.WindowMinimized)
        self.wardrobe.showNormal()
        screen = (QtWidgets.QApplication.screenAt(self.frameGeometry().center())
                  or QtWidgets.QApplication.primaryScreen()).availableGeometry()
        self.wardrobe.move(screen.center()-self.wardrobe.rect().center())
        self.wardrobe.raise_(); self.wardrobe.activateWindow()
        # Explicitly reveal our window even when a launcher used SW_HIDE.
        if sys.platform=='win32':
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(int(self.wardrobe.winId())),9)
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(int(self.wardrobe.winId())))

    def random_outfit(self):
        ids=[o['id'] for o in self.store.s['outfits'] if o['id']!=self.store.s['selected']]
        if not ids:
            self.open_wardrobe(); QtWidgets.QMessageBox.information(self.wardrobe,'再添一套吧','目前只有一套衣服。生成或导入第二套后，就能轮换啦。'); return
        self.store.randomize(); self.load_outfit()
        if self.wardrobe: self.wardrobe.refresh()

    def new_day(self):
        if self.store.advance():
            self.load_outfit()
            if self.wardrobe: self.wardrobe.refresh()

    def quit(self):
        self.store.save(); QtWidgets.QApplication.quit()

def main():
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling)
    app=QtWidgets.QApplication(sys.argv); app.setQuitOnLastWindowClosed(False)
    app.setFont(QtGui.QFont('Microsoft YaHei UI',10))
    # Single instance without changing files or registry outside this folder.
    from PyQt5.QtNetwork import QLocalServer, QLocalSocket
    name='NikkiPet-'+hashlib.sha256(str(ROOT).encode()).hexdigest()[:20]
    socket=QLocalSocket(); socket.connectToServer(name)
    if socket.waitForConnected(300): return
    server=QLocalServer(); QLocalServer.removeServer(name); server.listen(name)
    try:
        pet=Pet(Store(resume="--resume" in sys.argv)); pet.show()
        if sys.platform=='win32':
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(int(pet.winId())),5)
        def activate():
            connection=server.nextPendingConnection()
            if connection: connection.disconnectFromServer()
            if pet.store.s['startup_random']:
                pet.store.randomize(); pet.load_outfit()
                if pet.wardrobe: pet.wardrobe.refresh()
            pet.show(); pet.open_wardrobe()
        server.newConnection.connect(activate)
        if '--wardrobe' in sys.argv: pet.open_wardrobe()
        if '--preview-dir' in sys.argv:
            folder = Path(sys.argv[sys.argv.index('--preview-dir')+1])
            folder.mkdir(parents=True,exist_ok=True)
            pet.open_wardrobe()
            def snapshot():
                pet.wardrobe.grab().save(str(folder/'wardrobe.png'))
                pet.grab().save(str(folder/'pet.png'))
                app.quit()
            QtCore.QTimer.singleShot(1000,snapshot)
        sys.exit(app.exec_())
    except Exception as e:
        QtWidgets.QMessageBox.critical(None,'暖暖启动失败',str(e))

if __name__=='__main__': main()
