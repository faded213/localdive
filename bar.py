from PySide6.QtWidgets import QApplication,QWidget,QFrame,QLabel,QPushButton,QLineEdit,QVBoxLayout,QHBoxLayout,QTextEdit
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer,QSettings
from PySide6.QtWidgets import QSlider
from pathlib import Path
import re
from PySide6.QtGui import QPainter,QPen,QColor,QRadialGradient,QBrush,QPainterPath
import time,math
STYLE="""
QFrame#shell {background:rgba(255,255,255,216);border:1px solid rgba(132,147,171,100);border-radius:28px;}
QLabel {color:#1b2230;font-size:13px;background:transparent}
QLabel#status{font-weight:600;color:#1c579a;}
QLabel#help{color:#51596b;font-size:11px;}
QLineEdit {padding:0 3px;color:#131720;font-size:15px;border:0;background:transparent;selection-color:white;selection-background-color:#397ce6;placeholder-text-color:#565d6b;}
QTextEdit {background:rgba(255,255,255,170);color:#202530;border-radius:13px;border:1px solid #cbd3e0;padding:8px;font-size:13px;}
QPushButton {background:rgba(84,104,139,28);color:#202637;font-size:12px;padding:0 8px;min-height:28px;border-radius:14px;}
QPushButton:hover{background:#c7daf7}
QPushButton:checked{background:#276eda;color:#ffffff}
QPushButton:disabled{color:#82828a}
QToolTip{background:#f9fbff;color:#222834;border:1px solid #cad4e2;padding:6px;}
QSlider::groove:horizontal{background:#c3ccdb;height:4px;border-radius:2px}
QSlider::sub-page:horizontal{background:#3984ee;border-radius:2px}
QSlider::handle:horizontal{background:#fff;border:2px solid #3984ee;width:12px;margin:-6px 0;border-radius:8px}
"""
class Icon(QPushButton):
    def __init__(self,kind,desc,fn):
        super().__init__()
        self.kind=kind
        self.setFixedSize(36,36)
        self.setAccessibleName(desc)
        self.setToolTip(desc)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.clicked.connect(lambda checked=False:fn())
        self.live=False
        self.level=0.
    def paintEvent(self,e):
        p=QPainter(self)
        p.scale(self.width()/36,self.height()/36)
        p.setRenderHint(QPainter.Antialiasing)
        k=self.kind
        p.setPen(Qt.NoPen)
        if self.underMouse() or k in ('send','stop') or self.isChecked():
            p.setBrush(QColor('#1574ee' if k=='send' else '#ffe1df' if k=='stop' else '#d0e7ff' if self.isChecked() else '#dbe4ee'))
            p.drawEllipse(QRectF(2,2,32,32))
        pen=QPen(QColor('#ffffff' if k=='send' else '#1463c9' if self.isChecked() else '#182032'),1.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)
        p.setPen(pen);p.setBrush(Qt.NoBrush)
        if k=='mic':
            p.drawRoundedRect(QRectF(15,8,6,13),3,3)
            p.drawArc(QRectF(11,10,14,14),180*16,180*16)
            p.drawLine(18,24,18,28)
            if not self.isChecked():
                p.setPen(QPen(QColor('#fafafa'),4));p.drawLine(9,9,27,27)
                p.setPen(pen);p.drawLine(9,9,27,27)
        if k=='stop':
            p.setBrush(QColor('#de3733'));p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(12,12,12,12),3,3)
        if k=='send':
            p.drawLine(18,26,18,10);p.drawLine(11,17,18,10);p.drawLine(25,17,18,10)
        if k=='pause':
            p.setPen(QPen(QColor('#222832'),3,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(15,12,15,24);p.drawLine(21,12,21,24)
        if k=='resume':
            path=QPainterPath();path.moveTo(13,10);path.lineTo(25,18);path.lineTo(13,26);path.closeSubpath()
            p.fillPath(path,QColor('#222832'))
        if k=='more':
            p.setPen(QPen(QColor('#222832'),3,Qt.SolidLine,Qt.RoundCap))
            for x in (11,18,25):p.drawPoint(x,18)
        if k=='wave':
            t=time.monotonic()*3.7 if self.live else 0
            gain=min(1,self.level*12) if self.live else 0
            g=QRadialGradient(QPointF(15+4*math.sin(t),12+3*math.cos(t)),22)
            for r,col in [(0,'#e5fbff'),(.43,'#9dd9ff'),(.69,'#6eafff'),(.87,'#4571eb'),(1,'#b6b7ff')]:
                g.setColorAt(r,QColor(col))
            path=QPainterPath()
            for i in range(121):
                a=i*math.pi/60
                radius=13.3+gain*1.4+(1+gain)*math.sin(a*7+t)+.8*math.cos(a*3-t*1.2)
                (path.lineTo if i else path.moveTo)(18+radius*math.cos(a),18+radius*math.sin(a))
            p.fillPath(path,QBrush(g))
        p.end()
def button(t,fn):
    b=QPushButton(t);b.setCursor(Qt.PointingHandCursor);b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(lambda checked=False:fn())
    return b

def build_bar(w):
    w.setFixedWidth(418)
    outer=QVBoxLayout(w);outer.setContentsMargins(0,0,0,0)
    back=QFrame();back.setObjectName('shell')
    outer.addWidget(back)
    body=QVBoxLayout(back);body.setContentsMargins(10,9,10,9);body.setSpacing(4)
    head=QHBoxLayout();head.setSpacing(3);body.addLayout(head)
    w.details=QWidget()
    def expand():
        w.details.setVisible(w.details.isHidden())
        w.more.setChecked(not w.details.isHidden())
        body.invalidate()
        w.layout().invalidate()
        w.adjustSize()
        QTimer.singleShot(0,w.adjustSize)
        a=w.screen().availableGeometry()
        if w.y()+w.height()>a.bottom():w.move(w.x(),a.bottom()-w.height()-10)
    w.meter=Icon('wave','LocalDive  ·  详情',expand)
    head.addWidget(w.meter)
    w.edit=QLineEdit()
    w.edit.setMaxLength(1500)
    w.edit.setFixedHeight(36)
    w.edit.setPlaceholderText('告诉我想做什么…')
    w.edit.returnPressed.connect(w.submit)
    w.edit.textEdited.connect(w.editing)
    head.addWidget(w.edit,1)
    w.listen=Icon('mic','Ctrl + Shift + 空格  ·  麦克风',w.toggle_mic)
    w.listen.setCheckable(True)
    head.addWidget(w.listen)
    w.pauseBtn=Icon('pause','暂停',lambda:w.pause('手动暂停'))
    w.next=Icon('resume','继续任务',w.resume)
    w.next.setEnabled(False)
    w.sendBtn=Icon('send','发送',w.submit)
    for b in (w.next,w.pauseBtn,w.sendBtn):b.hide();head.addWidget(b)
    w.stopBtn=Icon('stop','结束会话  ·  双击 Esc',w.stop)
    head.addWidget(w.stopBtn)
    w.more=Icon('more','更多选项',expand)
    head.addWidget(w.more)
    body.addWidget(w.details)
    v=QVBoxLayout(w.details);v.setContentsMargins(9,4,9,6);v.setSpacing(9)
    title=QHBoxLayout();v.addLayout(title)
    w.status=QLabel('待命');w.status.setObjectName('status');w.status.setWordWrap(True)
    title.addWidget(w.status,1)
    w.server=button('检查模型',w.connect_model)
    title.addWidget(w.server)
    w.info=QLabel('随时插话，或直接输入新要求。')
    w.info.setWordWrap(True);w.info.setTextFormat(Qt.PlainText);w.info.setMaximumHeight(80)
    w.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
    v.addWidget(w.info)
    size_row=QHBoxLayout();size_row.setSpacing(7);v.addLayout(size_row)
    size_row.addWidget(QLabel('悬浮窗大小'))
    w.zoom=QSlider(Qt.Horizontal)
    w.zoom.setAccessibleName('悬浮窗大小')
    w.zoom.setRange(15,32)
    w.zoom.setPageStep(2)
    w.zoom.setFocusPolicy(Qt.NoFocus)
    w.zoom.setCursor(Qt.PointingHandCursor)
    size_row.addWidget(w.zoom,1)
    w.percent=QLabel('100%')
    size_row.addWidget(w.percent)
    size_row.addWidget(button('还原',lambda:w.zoom.setValue(20)))
    mode_row=QHBoxLayout();v.addLayout(mode_row)
    mode_row.addWidget(QLabel('手动操作时'))
    mode_row.addStretch()
    w.shared_btn=button('人机共享',lambda:select_mode(True))
    w.exclusive_btn=button('独占模式',lambda:select_mode(False))
    for b in (w.shared_btn,w.exclusive_btn):
        b.setCheckable(True)
        mode_row.addWidget(b)
    w.shared_btn.setToolTip('手动操作时优先让行，空闲后根据最新画面自动继续')
    w.exclusive_btn.setToolTip('手动操作时暂停，等你说继续或点击继续')
    time_row=QHBoxLayout();v.addLayout(time_row)
    time_row.addWidget(QLabel('自动恢复延迟'))
    w.delay=QSlider(Qt.Horizontal)
    w.delay.setRange(2,30)
    w.delay.setPageStep(2)
    w.delay.setFocusPolicy(Qt.NoFocus)
    w.delay.setAccessibleName('自动恢复延迟，单位为十分之一秒')
    w.delay.setCursor(Qt.PointingHandCursor)
    time_row.addWidget(w.delay,1)
    w.delay_label=QLabel()
    time_row.addWidget(w.delay_label)
    w.delay_reset=button('还原',lambda:w.delay.setValue(6))
    time_row.addWidget(w.delay_reset)
    w.log=QTextEdit();w.log.setReadOnly(True);w.log.setFixedHeight(145);w.log.hide()
    v.addWidget(w.log)
    r=QHBoxLayout();r.setSpacing(5);v.addLayout(r)
    w.voice=button('朗读',w.speak)
    for b in [w.voice,button('记录',w.toggle_log),button('清屏',lambda:w.instruct('清除字幕')),button('新任务',w.reset),button('最小化',w.showMinimized),button('退出',w.close)]:r.addWidget(b)
    help=QLabel('Ctrl + Shift + 空格  麦克风      双击 Esc  停止')
    help.setObjectName('help');v.addWidget(help)
    w.details.hide()
    w.config=QSettings(str(Path(__file__).with_name('interface.ini')),QSettings.IniFormat)
    def select_mode(shared,save=True):
        w.shared=shared
        w.shared_btn.setChecked(shared)
        w.exclusive_btn.setChecked(not shared)
        for field in (w.delay,w.delay_reset,w.delay_label):field.setEnabled(shared)
        if save:
            w.config.setValue('control/mode','shared' if shared else 'exclusive')
            w.config.sync()
            if not shared and w.handoff is not None:w.pause('独占模式 · 已暂停')
    def set_delay(value,save=True):
        w.delay_ms=value*100
        w.delay_label.setText(f'{value/10:.1f} 秒')
        if save:
            w.config.setValue('control/delay_ms',w.delay_ms)
            w.config.sync()
    try:delay=round(int(w.config.value('control/delay_ms',600))/100)
    except (ValueError,TypeError):delay=6
    w.delay.setValue(max(2,min(30,delay)))
    set_delay(w.delay.value(),False)
    w.delay.valueChanged.connect(set_delay)
    select_mode(w.config.value('control/mode','shared')!='exclusive',False)
    try:value=int(w.config.value('display/percent',100))//5
    except (ValueError,TypeError):value=20
    w.zoom.setValue(max(15,min(32,value)))
    def apply_zoom(save=True):
        percent=w.zoom.value()*5
        k=percent/100
        def px(n):return max(1,round(n*k))
        center=w.frameGeometry().center().x()
        y=w.y()
        w.setFixedWidth(px(418))
        w.setStyleSheet(re.sub(r'(-?\d+)px',lambda m:str(round(int(m[1])*k))+'px',STYLE))
        for icon in w.findChildren(Icon):icon.setFixedSize(px(36),px(36))
        w.edit.setFixedHeight(px(36))
        w.info.setMaximumHeight(px(80))
        w.log.setFixedHeight(px(145))
        w.percent.setFixedWidth(px(39))
        w.percent.setText(f'{percent}%')
        w.zoom.setFixedHeight(px(24))
        w.delay.setFixedHeight(px(24))
        w.delay_label.setFixedWidth(px(45))
        mode_row.setSpacing(px(6));time_row.setSpacing(px(7))
        body.setContentsMargins(px(10),px(9),px(10),px(9));body.setSpacing(px(4))
        v.setContentsMargins(px(9),px(4),px(9),px(6));v.setSpacing(px(9))
        head.setSpacing(px(3));r.setSpacing(px(5));size_row.setSpacing(px(7))
        for layout in (head,v,body,outer):layout.invalidate()
        w._lastbar=None
        def place():
            w.adjustSize()
            a=w.screen().availableGeometry()
            w.move(max(a.left(),min(a.right()-w.width()+1,center-w.width()//2)),
                   max(a.top(),min(a.bottom()-w.height()+1,y)))
        if save:
            w.config.setValue('display/percent',percent)
            w.config.sync()
            place()
            QTimer.singleShot(0,place)
        else:w.adjustSize()
    def zoom_changed(value):
        w.percent.setText(f'{value*5}%')
        if not w.zoom.isSliderDown():apply_zoom()
    w.zoom.valueChanged.connect(zoom_changed)
    w.zoom.sliderReleased.connect(apply_zoom)
    apply_zoom(False)
    w._lastbar=None
    area=QApplication.primaryScreen().availableGeometry()
    w.move(area.center().x()-w.width()//2,area.top()+14)
def refresh_bar(w):
    typing=bool(w.edit.text().strip())
    status=w.status.text()
    if w.mic or w.active:w.meter.update()
    val=(typing,w.active,status,w.note,w.next.isEnabled(),bool(w.mic),w.server.text())
    if val==w._lastbar:return
    w._lastbar=val
    w.sendBtn.setVisible(typing)
    w.pauseBtn.setVisible(not typing and w.active)
    w.next.setVisible(not typing and not w.active and w.next.isEnabled())
    w.meter.live=bool(w.active or w.mic_ready)
    w.meter.update()
    hint='告诉我想做什么…'
    if w.active and ' · 重试 ' in status:hint=status
    elif w.handoff is not None:hint='返回游戏窗口后自动继续' if w.handoff['away'] else ('正在重新观察…' if w.handoff['planning'] else f'你在操作 · 空闲 {w.delay_ms/1000:.1f} 秒后继续')
    elif w.active:hint=w.note if status.startswith('执行中') else status
    elif status.startswith('正在听'):hint=w.note if w.note.startswith('听写中') else '正在听…'
    elif '暂停' in status or status.startswith(('检测','正在加载','语音已','Esc','已达','手动','连续重复')):hint=status
    elif w.server.text()=='检查模型':hint='展开详情，检查模型连接'
    elif w.mic:hint='正在监听，直接说话…'
    elif status=='屏幕文字':hint='告诉我怎么调整这段字…'
    w.edit.setPlaceholderText(w.edit.fontMetrics().elidedText(hint,Qt.ElideRight,max(120,w.edit.width()-14)))
    w.edit.setToolTip((status+'\n'+w.note)[:450])
