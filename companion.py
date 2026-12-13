import ctypes
from ctypes import wintypes
import datetime as dt
import math
import os
import random
import sys
import time
import uuid
from PyQt5 import QtCore, QtGui, QtWidgets

DEFAULTS = dict(interactions=True, dialogue=True, dialogue_minutes=15,
                quiet=False, fullscreen_quiet=True, movement='散步', roam_radius=100,
                favorites_only=False, reminders=[], pending_notices=[], focus=None, focus_snooze=None, focus_minutes=25,
                head_replies=['嘿嘿，被你摸摸头就开心啦。','谢谢你，我也喜欢陪着你。','今天也给你一颗小爱心。'],last_head_reply='')


def foreground_fullscreen():
    """Compare the foreground window with its monitor; ignore desktop and our dialogs."""
    if sys.platform != 'win32': return False
    user=ctypes.windll.user32
    user.GetForegroundWindow.restype=wintypes.HWND
    user.IsIconic.argtypes=[wintypes.HWND]
    user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user.GetClassNameW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    user.MonitorFromWindow.argtypes=[wintypes.HWND,wintypes.DWORD]
    user.MonitorFromWindow.restype=wintypes.HANDLE
    hwnd=user.GetForegroundWindow()
    if not hwnd or user.IsIconic(hwnd): return False
    pid=wintypes.DWORD(); user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
    if pid.value==os.getpid(): return False
    name=ctypes.create_unicode_buffer(256); user.GetClassNameW(hwnd,name,256)
    if name.value in ('Progman','WorkerW','Shell_TrayWnd','Shell_SecondaryTrayWnd'): return False
    class MonitorInfo(ctypes.Structure):
        _fields_=[('cbSize',wintypes.DWORD),('rcMonitor',wintypes.RECT),('rcWork',wintypes.RECT),('dwFlags',wintypes.DWORD)]
    info=MonitorInfo(); info.cbSize=ctypes.sizeof(info)
    user.GetMonitorInfoW.argtypes=[wintypes.HANDLE,ctypes.POINTER(MonitorInfo)]
    rect=wintypes.RECT()
    if not user.GetWindowRect(hwnd,ctypes.byref(rect)): return False
    monitor=user.MonitorFromWindow(hwnd,2)
    if not user.GetMonitorInfoW(monitor,ctypes.byref(info)): return False
    full=info.rcMonitor
    return rect.left<=full.left+2 and rect.top<=full.top+2 and rect.right>=full.right-2 and rect.bottom>=full.bottom-2


class Bubble(QtWidgets.QWidget):
    def __init__(self, controller):
        super().__init__(None,QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.WindowDoesNotAcceptFocus)
        self.controller=controller
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setStyleSheet('QWidget {background:transparent; color:#674758; font-family:"Microsoft YaHei UI"; font-size:13px;} QPushButton {background:#f7dbe7; border:0; border-radius:5px; padding:5px;}')
        self.layout=QtWidgets.QVBoxLayout(self); self.layout.setContentsMargins(12,10,12,10)
        self.layout.setSizeConstraint(QtWidgets.QLayout.SetFixedSize)
        self.label=QtWidgets.QLabel(); self.label.setWordWrap(True); self.label.setTextFormat(QtCore.Qt.PlainText); self.label.setAlignment(QtCore.Qt.AlignCenter); self.layout.addWidget(self.label)
        self.buttons=QtWidgets.QWidget(); row=QtWidgets.QHBoxLayout(self.buttons); row.setContentsMargins(0,0,0,0)
        snooze=QtWidgets.QPushButton('5分钟后'); dismiss=QtWidgets.QPushButton('知道啦')
        row.addWidget(snooze); row.addWidget(dismiss); self.layout.addWidget(self.buttons)
        snooze.clicked.connect(lambda:controller.finish_notice(True)); dismiss.clicked.connect(lambda:controller.finish_notice(False))
        self.expiry=QtCore.QTimer(self); self.expiry.setSingleShot(True); self.expiry.timeout.connect(self.hide)

    def present(self,text,notice=False):
        screen=(QtWidgets.QApplication.screenAt(self.controller.pet.frameGeometry().center()) or QtWidgets.QApplication.primaryScreen()).availableGeometry()
        maximum=max(1,min(320,screen.width()-24))
        metrics=self.label.fontMetrics()
        width=min(maximum,max(1,max((metrics.horizontalAdvance(line) for line in text.splitlines()),default=0)+2))
        if notice: width=min(maximum,max(width,self.buttons.sizeHint().width()))
        self.label.setFixedWidth(width)
        self.label.setText(text); self.buttons.setVisible(notice)
        self.layout.invalidate(); self.layout.activate(); self.adjustSize()
        self.expiry.stop()
        if not notice: self.expiry.start(6500)
        self.place(); self.show()

    def place(self):
        pet=self.controller.pet
        screen=(QtWidgets.QApplication.screenAt(pet.frameGeometry().center()) or QtWidgets.QApplication.primaryScreen()).availableGeometry()
        x=max(screen.left(),min(pet.x()+pet.width()//2-self.width()//2,screen.right()-self.width()+1))
        y=pet.y()+(pet.height()-pet.store.s['size'])//2-self.height()-6
        self.move(x,max(screen.top(),min(y,screen.bottom()-self.height()+1)))

    def paintEvent(self,event):
        painter=QtGui.QPainter(self); painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setBrush(QtGui.QColor(255,248,251,245))
        painter.setPen(QtGui.QPen(QtGui.QColor(220,185,201,110),1))
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),12,12)


class CountdownBadge(QtWidgets.QLabel):
    def __init__(self,controller):
        super().__init__(None,QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.WindowDoesNotAcceptFocus | QtCore.Qt.WindowTransparentForInput)
        self.controller=controller
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setWindowOpacity(.88)
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.setStyleSheet('QLabel {background:transparent; color:#61404f; border:0; padding:3px 10px; font-family:"Microsoft YaHei UI"; font-size:16px; font-weight:600;}')

    def paintEvent(self,event):
        painter=QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setBrush(QtGui.QColor(255,248,251,235))
        painter.setPen(QtGui.QPen(QtGui.QColor(179,145,160,85),1))
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),10,10)
        painter.end()
        super().paintEvent(event)

    def place(self):
        pet=self.controller.pet
        screen=(QtWidgets.QApplication.screenAt(pet.frameGeometry().center()) or QtWidgets.QApplication.primaryScreen()).availableGeometry()
        x=pet.x()+(pet.width()-self.width())//2
        y=pet.y()+(pet.height()+pet.store.s['size'])//2+4
        self.move(max(screen.left(),min(x,screen.right()-self.width()+1)),max(screen.top(),min(y,screen.bottom()-self.height()+1)))

    def refresh(self):
        c=self.controller; f=c.store.s['focus']; snooze=c.store.s['focus_snooze']
        if c.hidden or c.fullscreen or not c.pet.isVisible() or not (f or snooze): self.hide(); return
        if f:
            seconds=math.ceil(max(0,f['remaining'] if f['paused'] else f['end']-time.time()))
        else:
            seconds=math.ceil(max(0,snooze['end']-time.time()))
        text=f'{seconds//60:02d}:{seconds%60:02d}'
        if text!=self.text():
            self.setText(text)
            self.adjustSize()
        self.place()
        if not self.isVisible(): self.show()


def is_focus_notice(notice):
    return bool(notice and (notice.get('kind')=='focus' or notice.get('text')=='专注完成啦！辛苦了，起来放松一下吧。'))


class Companion(QtCore.QObject):
    def __init__(self,pet):
        super().__init__(pet); self.pet=pet; self.store=pet.store
        self.fullscreen=False; self.hidden=False; self.active_notice=None
        self.last_interaction=0.; self.last_move=time.monotonic(); self.target=None
        self.reply_bag=[]
        self.reset_anchor(); self.bubble=Bubble(self); self.countdown=CountdownBadge(self)
        self.next_move=time.monotonic()+15; self.next_speech=time.time()+self.interval()
        self.timer=QtCore.QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(1000)
        QtCore.QTimer.singleShot(1800,self.greet)

    @property
    def quiet(self): return self.store.s['quiet'] or self.fullscreen

    def interval(self): return max(1,self.store.s['dialogue_minutes'])*60*random.uniform(.85,1.15)

    def greet(self):
        hour=dt.datetime.now().hour
        self.say('早上好呀，今天也一起慢慢来。' if 5<=hour<12 else '晚上好，要记得给自己留一点休息时间。' if hour>=18 else '我来陪你啦，今天想穿哪一套？',daily=True)

    def set_option(self,key,value):
        self.store.s[key]=value; self.store.save(); self.target=None
        self.float_pos=None
        self.last_move=time.monotonic(); self.next_speech=time.time()+self.interval()
        if self.quiet: self.bubble.hide(); self.pet.update()
        self.pet.sync_timer()
        if self.pet.panel: self.pet.panel.sync()
        old_menu=self.pet.tray.contextMenu()
        self.pet.tray_menu=self.pet.menu(); self.pet.tray.setContextMenu(self.pet.tray_menu)
        if old_menu: old_menu.deleteLater()

    def toggle_hidden(self):
        self.hidden=not self.hidden
        self.pet.setVisible(not self.hidden and not self.fullscreen)
        if self.hidden: self.bubble.hide()
        self.countdown.refresh()

    def say(self,text,daily=False):
        if self.quiet or self.hidden or not self.pet.isVisible() or self.active_notice: return
        if daily and not self.store.s['dialogue']: return
        if not daily and not self.store.s['interactions']: return
        self.bubble.present(text)

    def interact(self,head):
        if not head or not self.store.s['interactions'] or self.quiet: return
        now=time.monotonic()
        if now-self.last_interaction<.7: return
        self.last_interaction=now
        self.say(self.next_head_reply())
        self.pet.update()

    def next_head_reply(self):
        if not self.reply_bag:
            self.reply_bag=list(self.store.s['head_replies']); random.shuffle(self.reply_bag)
            if len(self.reply_bag)>1 and self.reply_bag[-1]==self.store.s['last_head_reply']:
                self.reply_bag[0],self.reply_bag[-1]=self.reply_bag[-1],self.reply_bag[0]
        reply=self.reply_bag.pop(); self.store.s['last_head_reply']=reply; self.store.save()
        return reply

    def save_head_replies(self,text):
        replies=list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))
        if not replies: return False
        self.store.s['head_replies']=replies; self.reply_bag=[]; self.store.save()
        return True

    def reset_anchor(self):
        self.anchor=QtCore.QPoint(self.pet.pos()); self.target=None; self.float_pos=None

    def animate(self):
        now=time.monotonic(); elapsed=min(.1,max(0,now-self.last_move)); self.last_move=now
        app=QtWidgets.QApplication

        if self.quiet or self.hidden or not self.pet.isVisible() or self.pet.drag is not None or self.active_notice: return
        if app.activeModalWidget() or any(w.isVisible() for w in (self.pet.wardrobe,self.pet.panel) if w): return
        mode=self.store.s['movement']
        if mode!='散步': return
        screen=(app.screenAt(self.anchor+self.pet.rect().center()) or app.primaryScreen()).availableGeometry()
        radius=self.store.s['roam_radius']
        if self.target is None:
            if now<self.next_move: return
            self.target=self.anchor+QtCore.QPoint(random.randint(-radius,radius),random.randint(-radius//2,radius//2))
        self.target.setX(max(screen.left(),min(self.target.x(),screen.right()-self.pet.width()+1)))
        self.target.setY(max(screen.top(),min(self.target.y(),screen.bottom()-self.pet.height()+1)))
        dx=self.target.x()-self.pet.x(); dy=self.target.y()-self.pet.y(); length=math.hypot(dx,dy)
        if length<2:
            self.target=None; self.next_move=now+random.uniform(15,35); self.float_pos=None; return
        if getattr(self,'float_pos',None) is None: self.float_pos=[float(self.pet.x()),float(self.pet.y())]
        step=min(length,18*elapsed)
        self.float_pos[0]+=dx/length*step; self.float_pos[1]+=dy/length*step
        self.pet.move(round(self.float_pos[0]),round(self.float_pos[1]))

    def add_reminder(self,text,minutes,repeat=False):
        item=dict(id=uuid.uuid4().hex,text=text.strip() or '休息一下吧',due=time.time()+minutes*60,interval=minutes*60 if repeat else 0)
        self.store.s['reminders'].append(item); self.store.save(); return item

    def queue_notice(self,text):
        self.store.s['pending_notices'].append(dict(id=uuid.uuid4().hex,text=text)); self.store.save()

    def finish_notice(self,snooze=False):
        if not self.active_notice: return
        focus_notice=is_focus_notice(self.active_notice)
        if snooze:
            if focus_notice: self.store.s['focus_snooze']=dict(end=time.time()+300)
            else: self.add_reminder(self.active_notice['text'],5)
        oid=self.active_notice['id']
        self.store.s['pending_notices']=[n for n in self.store.s['pending_notices'] if n['id']!=oid]
        self.active_notice=None; self.bubble.hide(); self.store.save()
        self.countdown.refresh()
        if focus_notice and not snooze: self.pet.open_panel(focus=True)

    def clear_focus_notices(self):
        self.store.s['focus_snooze']=None
        self.store.s['reminders']=[r for r in self.store.s['reminders'] if not is_focus_notice(r)]
        self.store.s['pending_notices']=[n for n in self.store.s['pending_notices'] if not is_focus_notice(n)]
        if is_focus_notice(self.active_notice): self.active_notice=None; self.bubble.hide()

    def start_focus(self,minutes):
        self.clear_focus_notices(); self.store.s['focus_minutes']=minutes
        self.store.s['focus']=dict(end=time.time()+minutes*60,remaining=minutes*60,paused=False,minutes=minutes)
        self.store.save(); self.countdown.refresh()

    def pause_focus(self):
        f=self.store.s['focus']
        if not f: return
        if f['paused']: f['end']=time.time()+f['remaining']; f['paused']=False
        else: f['remaining']=max(0,f['end']-time.time()); f['paused']=True
        self.store.save(); self.countdown.refresh()

    def stop_focus(self):
        self.store.s['focus']=None; self.clear_focus_notices(); self.store.save(); self.countdown.refresh()

    def tick(self):
        self.pet.sync_timer()
        previous=self.fullscreen
        self.fullscreen=bool(self.store.s['fullscreen_quiet'] and foreground_fullscreen())
        if self.fullscreen!=previous:
            self.pet.setVisible(not self.hidden and not self.fullscreen)
            self.pet.update()
        if self.quiet or self.hidden: self.bubble.hide()
        now=time.time(); changed=False
        for item in list(self.store.s['reminders']):
            if now>=item['due']:
                self.store.s['pending_notices'].append(dict(id=uuid.uuid4().hex,text=item['text'],kind='focus' if is_focus_notice(item) else 'reminder'))
                if item['interval']: item['due']=now+item['interval']
                else: self.store.s['reminders'].remove(item)
                changed=True
        f=self.store.s['focus']
        if f and not f['paused'] and now>=f['end']:
            self.store.s['pending_notices'].append(dict(id=uuid.uuid4().hex,kind='focus',text='专注完成啦！辛苦了，起来放松一下吧。'))
            self.store.s['focus']=None; changed=True
        snooze=self.store.s['focus_snooze']
        if snooze and now>=snooze['end']:
            self.store.s['pending_notices'].append(dict(id=uuid.uuid4().hex,kind='focus',text='五分钟到啦！准备继续专注了吗？'))
            self.store.s['focus_snooze']=None; changed=True
        if changed: self.store.save()
        self.countdown.refresh()
        if not self.quiet and not self.hidden and self.pet.isVisible() and not QtWidgets.QApplication.activeModalWidget():
            if not self.active_notice and self.store.s['pending_notices']:
                self.active_notice=self.store.s['pending_notices'][0]
                self.bubble.present(self.active_notice['text'],True)
                self.pet.tray.showMessage('暖暖提醒',self.active_notice['text'],QtWidgets.QSystemTrayIcon.Information,6000)
            elif self.active_notice and not self.bubble.isVisible(): self.bubble.present(self.active_notice['text'],True)
            elif not self.active_notice and now>=self.next_speech:
                hour=dt.datetime.now().hour
                lines=['今天这套衣服，你觉得怎么样？','慢慢来，我会一直在旁边陪你。','忙完这一小段，也给自己一个小奖励吧。']
                if hour>=22: lines.append('夜深啦，别忘了早点休息。')
                self.say(random.choice(lines),daily=True); self.next_speech=now+self.interval()
        if self.pet.panel and self.pet.panel.isVisible(): self.pet.panel.update_status()


class CompanionPanel(QtWidgets.QDialog):
    def __init__(self,pet,style):
        super().__init__(); self.pet=pet; self.controller=pet.companion; self.store=pet.store
        self.setWindowTitle('暖暖的陪伴设置'); self.setStyleSheet(style); self.resize(550,560)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        outer=QtWidgets.QVBoxLayout(self); tabs=QtWidgets.QTabWidget(); self.tabs=tabs; outer.addWidget(tabs)
        settings=QtWidgets.QWidget(); form=QtWidgets.QFormLayout(settings); tabs.addTab(settings,'陪伴与勿扰')
        self.controls={}
        for key,label in [('interactions','摸头回应'),('dialogue','日常对白'),('quiet','勿扰：暂停对白与移动'),('fullscreen_quiet','全屏时自动隐藏并勿扰')]:
            box=QtWidgets.QCheckBox(label); self.controls[key]=box; form.addRow(box)
            box.toggled.connect(lambda value,k=key:self.controller.set_option(k,value))
        self.frequency=QtWidgets.QSpinBox(); self.frequency.setRange(1,120); self.frequency.setSuffix(' 分钟左右'); form.addRow('对白间隔',self.frequency)
        self.frequency.valueChanged.connect(lambda v:self.controller.set_option('dialogue_minutes',v))
        self.movement=QtWidgets.QComboBox(); self.movement.addItems(['固定','散步']); form.addRow('移动方式',self.movement)
        self.movement.currentTextChanged.connect(lambda v:self.controller.set_option('movement',v))
        self.radius=QtWidgets.QSpinBox(); self.radius.setRange(30,400); self.radius.setSuffix(' 像素'); form.addRow('附近活动范围',self.radius)
        self.radius.valueChanged.connect(lambda v:self.controller.set_option('roam_radius',v))
        tip=QtWidgets.QLabel('拖动暖暖后，活动范围会以新位置为中心。\n打开衣柜或设置时，她会停下来等你。\n全屏结束后自动回来；手动隐藏后不会自行出现。'); tip.setWordWrap(True); form.addRow(tip)
        replies=QtWidgets.QWidget(); reply_layout=QtWidgets.QVBoxLayout(replies); tabs.addTab(replies,'摸头回应')
        hint=QtWidgets.QLabel('每行写一句。保存后，摸头时会随机轮换，\n每轮用完所有句子再重新打乱，多句时不会连续重复。'); hint.setWordWrap(True); reply_layout.addWidget(hint)
        self.reply_editor=QtWidgets.QPlainTextEdit(); self.reply_editor.setPlainText('\n'.join(self.store.s['head_replies'])); reply_layout.addWidget(self.reply_editor)
        self.reply_editor.textChanged.connect(lambda:self.reply_status.setText('有修改尚未保存'))
        save_replies=QtWidgets.QPushButton('保存摸头回应'); save_replies.clicked.connect(self.save_replies); reply_layout.addWidget(save_replies)
        self.reply_status=QtWidgets.QLabel('已保存 '+str(len(self.store.s['head_replies']))+' 句'); reply_layout.addWidget(self.reply_status)
        reminders=QtWidgets.QWidget(); layout=QtWidgets.QVBoxLayout(reminders); tabs.addTab(reminders,'提醒')
        self.text=QtWidgets.QLineEdit(); self.text.setPlaceholderText('例如：喝水啦 / 起来活动 / 记得取快递'); layout.addWidget(self.text)
        row=QtWidgets.QHBoxLayout(); layout.addLayout(row)
        self.delay=QtWidgets.QSpinBox(); self.delay.setRange(1,10080); self.delay.setValue(60); self.delay.setSuffix(' 分钟后'); row.addWidget(self.delay)
        self.repeat=QtWidgets.QCheckBox('按此间隔重复'); row.addWidget(self.repeat)
        add=QtWidgets.QPushButton('添加提醒'); add.clicked.connect(self.add_reminder); row.addWidget(add)
        self.reminder_list=QtWidgets.QListWidget(); layout.addWidget(self.reminder_list)
        remove=QtWidgets.QPushButton('删除选中的提醒'); remove.clicked.connect(self.remove_reminder); layout.addWidget(remove)
        layout.addWidget(QtWidgets.QLabel('提醒可以点“知道啦”或“5分钟后”。\n勿扰时暂存，退出勿扰后再提醒；程序需保持运行。'))
        focus=QtWidgets.QWidget(); self.focus_page=focus; form=QtWidgets.QFormLayout(focus); tabs.addTab(focus,'专注计时')
        self.focus_minutes=QtWidgets.QSpinBox(); self.focus_minutes.setRange(1,240); self.focus_minutes.setValue(self.store.s['focus_minutes']); self.focus_minutes.setSuffix(' 分钟'); form.addRow('本次专注',self.focus_minutes)
        self.focus_status=QtWidgets.QLabel(); self.focus_status.setStyleSheet('font-size:24px; color:#a34b71;'); form.addRow(self.focus_status)
        for text,fn in [('开始专注',self.start_focus),('暂停 / 继续',self.pause_focus),('结束本次',self.stop_focus)]:
            button=QtWidgets.QPushButton(text); button.clicked.connect(fn); form.addRow(button)
        form.addRow(QtWidgets.QLabel('人物旁边会显示倒计时。时间到可再等五分钟，\n或点“知道啦”返回这里，选择下一轮时间。\n可以手动暂停；勿扰不会暂停计时。'))
        self.sync(); self.update_status()

    def sync(self):
        for key,box in self.controls.items():
            box.blockSignals(True); box.setChecked(self.store.s[key]); box.blockSignals(False)
        for control,key,method in [(self.frequency,'dialogue_minutes','setValue'),(self.movement,'movement','setCurrentText'),(self.radius,'roam_radius','setValue')]:
            control.blockSignals(True); getattr(control,method)(self.store.s[key]); control.blockSignals(False)

    def save_replies(self):
        if not self.controller.save_head_replies(self.reply_editor.toPlainText()):
            QtWidgets.QMessageBox.information(self,'需要一句回应','请至少写一句摸头回应，再保存。'); return
        self.reply_editor.blockSignals(True); self.reply_editor.setPlainText('\n'.join(self.store.s['head_replies'])); self.reply_editor.blockSignals(False)
        self.reply_status.setText('已保存 '+str(len(self.store.s['head_replies']))+' 句，下次摸头生效')

    def add_reminder(self):
        if not self.text.text().strip():
            QtWidgets.QMessageBox.information(self,'写一句提醒','先输入要提醒你的事情。'); return
        self.controller.add_reminder(self.text.text(),self.delay.value(),self.repeat.isChecked()); self.text.clear(); self.update_status()

    def remove_reminder(self):
        item=self.reminder_list.currentItem()
        if item:
            oid=item.data(QtCore.Qt.UserRole); self.store.s['reminders']=[r for r in self.store.s['reminders'] if r['id']!=oid]; self.store.save(); self.update_status()

    def start_focus(self):
        if self.store.s['focus'] and QtWidgets.QMessageBox.question(self,'重新开始？','已有专注计时，是否重新开始？')!=QtWidgets.QMessageBox.Yes: return
        self.controller.start_focus(self.focus_minutes.value()); self.update_status()

    def pause_focus(self): self.controller.pause_focus(); self.update_status()

    def stop_focus(self): self.controller.stop_focus(); self.update_status()

    def update_status(self):
        selected=self.reminder_list.currentItem(); oid=selected.data(QtCore.Qt.UserRole) if selected else None
        self.reminder_list.clear()
        for r in self.store.s['reminders']:
            when=dt.datetime.fromtimestamp(r['due']).strftime('%m/%d %H:%M')
            item=QtWidgets.QListWidgetItem(r['text']+' · '+when+(' · 重复' if r['interval'] else ''))
            item.setData(QtCore.Qt.UserRole,r['id']); self.reminder_list.addItem(item)
            if r['id']==oid: self.reminder_list.setCurrentItem(item)
        f=self.store.s['focus']
        seconds=math.ceil(max(0,f['remaining'] if f['paused'] else f['end']-time.time())) if f else 0
        snooze=self.store.s['focus_snooze']
        if f: text=('已暂停 ' if f['paused'] else '剩余 ') + f'{seconds//60:02d}:{seconds%60:02d}'
        elif snooze:
            seconds=math.ceil(max(0,snooze['end']-time.time())); text=f'稍后提醒 {seconds//60:02d}:{seconds%60:02d}'
        else: text='准备好就开始吧'
        self.focus_status.setText(text)

    def closeEvent(self,event): event.ignore(); self.hide()
