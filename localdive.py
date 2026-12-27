import sys, time, threading, math, asyncio, re, ctypes, json

# Offline entry-point check: validates settings without importing GUI/Windows APIs.
if __name__=='__main__' and sys.argv[1:]==['--check']:
    from config import ConfigError,load_settings
    try:
        settings=load_settings()
        print('配置有效；模式：'+('远程 HTTPS（已显式启用）' if settings.remote else '本机')+
              '；模型：'+('已指定' if settings.model else '自动选择唯一模型'))
    except ConfigError as exc:
        print(str(exc),file=sys.stderr);sys.exit(2)
    sys.exit()

from PySide6.QtWidgets import (QApplication,QWidget,QFrame,QLabel,QPushButton,QLineEdit,
    QVBoxLayout,QHBoxLayout,QTextEdit,QSizePolicy)
from PySide6.QtCore import Qt,QTimer,Signal,QPoint,QRectF,QSize
from PySide6.QtGui import QPainter,QPen,QColor,QFont,QTextCursor
import engine as E, desktop as D
from PIL import ImageChops,Image
from ink import Ink
from bar import build_bar,refresh_bar

ARROWS={'left','right','up','down'}
ACTION_DESC={'key':'按键','type':'输入','click':'单击','double':'双击','right_click':'右键','scroll':'滚动','wait':'等待'}
def action_signature(d):
    a=d['action']
    # Ignore irrelevant fields so a model cannot disguise the same input with different descriptions.
    if a in ('click','double','right_click'):return a,'',d['x'],d['y']
    if a=='scroll':return a,d['text'],d['x'],d['y']
    return a,d['text'] if a in ('key','type') else '',0,0
def frame_sample(img):
    return img.convert('RGB').resize((320,192),Image.Resampling.BOX)
def frame_changed(before,after):
    diff=ImageChops.difference(before,after)
    r,g,b=diff.split()
    hist=ImageChops.lighter(r,ImageChops.lighter(g,b)).histogram()
    return sum(hist[24:])>=36

def game_request(s):
    return bool(re.search(r'玩|游戏|通关|合成方块|2048|贪吃蛇|俄罗斯方块|\bplay\b|\bgame\b',s,re.I))

def thread(fn): threading.Thread(target=fn,daemon=True).start()
def later(ms,fn): QTimer.singleShot(ms,fn)
def last_input():
    data=(ctypes.c_uint32*2)(8,0)
    D.u.GetLastInputInfo(ctypes.byref(data))
    return data[1]
def button(title,fn,kind=''):
    b=QPushButton(title)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda checked=False:fn())
    b.setFocusPolicy(Qt.NoFocus)
    return b
def row(parent):
    h=QHBoxLayout()
    h.setSpacing(7)
    parent.addLayout(h)
    return h
class Meter(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(58,26)
        self.level=0.
        self.live=False
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#61e7cb' if self.live else '#586476'),2.8,Qt.SolidLine,Qt.RoundCap))
        for i in range(11):
            y=1+min(10,self.level*145*(.62+.38*math.sin(i*4.13+time.monotonic()*17)))
            p.drawLine(QPoint(i*5+3,13-int(y)),QPoint(i*5+3,13+int(y)))

class Ring(QWidget):
    def __init__(self):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(106,106)
    def point(self,d):
        x,y=logical(d)
        self.move(x-53,y-53)
        self.show()
        D.protect(self.winId())
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for color,w in [('#12364b',6),('#4df5d5',3)]:
            p.setPen(QPen(QColor(color),w,Qt.SolidLine,Qt.RoundCap))
            p.drawEllipse(QRectF(31,31,44,44))
            p.drawLine(71,35,96,10)
            p.drawLine(71,35,82,34)
            p.drawLine(71,35,72,24)

def logical(d):
    x,y=D.point(d)
    for screen in QApplication.screens():
        rect=screen.geometry()
        ratio=screen.devicePixelRatio()
        dx,dy=x-rect.x(),y-rect.y()
        if 0<=dx<rect.width()*ratio and 0<=dy<rect.height()*ratio:
            return rect.x()+round(dx/ratio),rect.y()+round(dy/ratio)
    return x,y

class Panel(QWidget):
    eventBus=Signal(object)
    def __init__(self):
        super().__init__(None,Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.setWindowTitle('LocalDive')
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.gate=E.Gate()
        self.ring=Ring()
        self.eventBus.connect(self.receive,Qt.QueuedConnection)
        self.mic=None
        self.mic_ready=False
        self.history=[]
        self.steps=[]
        self.game=False
        self.reset_moves()
        self.monitor=False
        self.handoff=None
        self.saved=0
        self.active=False
        self.esc=False
        self.esc_at=0.
        self.voice_floor=0
        self.busy=False
        self.note=''
        self.last_check=time.monotonic()
        self.count=0
        self.retries=0
        self.plan_failures=0
        self.hot=False
        self.ink=Ink()
        build_bar(self)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)
        self.probe()
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:self.windowHandle().startSystemMove()
    def nativeEvent(self,kind,msg):
        # Keep the current application active when using voice and transport controls.
        if hasattr(self,'edit'):
            event=ctypes.wintypes.MSG.from_address(int(msg))
            if event.message==0x21:
                from PySide6.QtGui import QCursor
                if not self.edit.rect().contains(self.edit.mapFromGlobal(QCursor.pos())):
                    return True,3
        return super().nativeEvent(kind,msg)
    def make_room(self,d):
        x,y=logical(d)
        if self.frameGeometry().adjusted(-42,-42,42,42).contains(x,y):
            area=self.screen().availableGeometry()
            left=area.left()+12 if x>area.center().x() else area.right()-self.width()-12
            top=area.top()+16 if y>area.center().y() else area.bottom()-self.height()-16
            self.move(left,top)
    def showEvent(self,e):
        super().showEvent(e)
        D.protect(self.winId())
    def toggle_log(self):
        self.log.setVisible(not self.log.isVisible())
        later(1,self.adjustSize)
    def record(self,s):
        self.history.append(s)
        self.log.moveCursor(QTextCursor.End)
        self.log.insertPlainText(s+'\n')
        self.log.ensureCursorVisible()
    def show_info(self,s):
        self.note=s
        self.info.setText(s if len(s)<106 else s[:99]+'…（见记录）')
        self.info.setToolTip(s)
        later(0,self.adjustSize)
    def send(self,*data):self.eventBus.emit(data)
    def probe(self):
        async def query():
            async with E.new_client() as c:return await E.discover(c)
        def work():
            try:self.send('model',(True,asyncio.run(query())))
            except Exception as e:self.send('model',(False,E.problem(e)[1]))
        thread(work)
    def connect_model(self):
        self.server.setText('检查模型')
        self.server.setToolTip('检查接口和模型配置中…')
        self.probe()
    def tick(self):
        refresh_bar(self)
        h=D.foreground()
        try:
            if D.keyboard_window(h):self.saved=h
        except Exception:pass
        down=bool(D.api.GetAsyncKeyState(27)&0x8000)
        hot=all(D.api.GetAsyncKeyState(k)&0x8000 for k in (17,16,32))
        if hot and not self.hot:self.listen.click()
        self.hot=hot
        now=time.monotonic()
        if down and not self.esc:
            if now-self.esc_at<.65:self.stop()
            elif self.active:self.pause('Esc 暂停')
            else:self.ink.clear();self.ring.hide()
            self.esc_at=now
        self.esc=down
        if self.handoff is not None:
            self.poll_handoff(now,h)
        elif self.monitor and last_input()!=self.baseline:
            self.manual_input()
        if now-self.last_check>8:
            self.last_check=now
            if not self.active:self.probe()
    def invalidate(self):
        r=self.gate.interrupt()
        self.last_frame=None
        self.voice_floor=r
        self.clear_pending()
        return r
    def clear_pending(self):
        self.handoff=None
        self.monitor=False
        self.active=False
        self.ring.hide()
        self.next.setEnabled(bool(self.history))
    def pause(self,s):
        self.invalidate()
        self.status.setText(s)
    def manual_input(self,partial=False):
        if not self.active:return
        # A speech onset may already have invalidated the task on the audio thread.
        with self.gate.lock:
            if not self.gate.valid(self.voice_floor):return
            r=self.invalidate()
        if partial:
            self.record('系统：用户在执行中接管，上一步可能只完成一部分，请先核对画面，避免重复。')
        if not self.shared:
            self.status.setText('手动接管 · 已暂停')
            return
        self.active=True
        self.next.setEnabled(False)
        self.steps.clear()
        self.blocked.clear()
        self.unchanged=0
        self.retries=0
        self.repeat_replans=0
        self.plan_failures=0
        self.handoff=dict(rev=r,stamp=last_input(),since=time.monotonic(),planning=False,
                          result=None,window=D.foreground(),away=False)
        self.status.setText('你在操作 · 松手后自动继续')
    def poll_handoff(self,now,h):
        state=self.handoff
        if not state or not self.gate.valid(state['rev']):return
        if not self.shared:
            self.pause('独占模式 · 已暂停');return
        stamp=last_input()
        # Never send gameplay inputs to a different application.
        away=bool(self.game_window and h!=self.game_window)
        if state['stamp']!=stamp or state['window']!=h or away or D.input_busy():
            if state['planning']:
                with self.gate.lock:
                    if not self.gate.valid(state['rev']):return
                    state['rev']=self.gate.interrupt()
                    self.voice_floor=state['rev']
            state.update(stamp=stamp,since=now,planning=False,result=None,window=h,away=away)
            self.monitor=False
            self.status.setText('返回游戏窗口后自动继续' if away else '你在操作 · 松手后自动继续')
            return
        idle=now-state['since']
        if not state['planning'] and idle>=min(.14,self.delay_ms/2000):
            state['planning']=True
            self.capture(state['rev'])
        if self.handoff is not state:return
        if idle<self.delay_ms/1000 or state['result'] is None:return
        result=state['result']
        self.handoff=None
        self.proposal(state['rev'],result)
    def stop(self):
        self.pause('已结束  ·  麦克风已关闭')
        self.close_mic()
        self.ink.clear()
        self.ink.last=""
        self.history.clear()
        self.steps.clear()
        self.game=False
        self.reset_moves()
        self.next.setEnabled(False)
        self.show_info('旧计划已失效。已完成的操作不会撤销。')
    def reset(self):
        self.stop()
        self.log.clear()
        self.edit.clear()
        self.status.setText('新任务')
        self.show_info('说出任务或直接打字，无需预选窗口。')
    def editing(self,s):
        if self.active or self.status.text().startswith('正在听'):
            self.pause('已暂停  ·  等待新指令')
    def submit(self):
        s=self.edit.text().strip()
        if s:
            self.edit.clear()
            self.instruct(s)
    def instruct(self,s):
        cmd=re.sub(r'[\s，。,.！!？?]+','',s)
        if cmd in ('停止','停','停下','停止执行','结束','取消','取消任务','不要了','算了','别动了','终止','stop'):
            self.stop();return
        if cmd in ('等一下','等等','等会','稍等','先停一下','暂停','暂停一下','先别动','停一下','别动','等一等','先暂停','先等等','等下','先停下'):
            self.pause('已暂停，等待新指令');return
        if not cmd:
            self.pause('没有听清，已暂停');return
        self.invalidate()
        if cmd in ('继续','继续执行','接着做') and self.history:
            self.resume();return
        msg=self.ink.shortcut(s)
        if msg:
            self.status.setText('屏幕文字')
            self.show_info(msg)
            self.next.setEnabled(False)
            self.log.append('屏幕文字 · '+msg.replace('<','＜'))
            return
        self.ink.clear()
        self.game=game_request(s) or (self.game and bool(re.search('继续|换个方向|换个策略|往[上下左右]|接着',s)))
        self.record('用户：'+s)
        self.steps.clear()
        self.begin()
    def resume(self):
        if self.edit.text().strip():self.submit();return
        if self.history:
            self.steps.clear()
            self.begin(resuming=True)
    def begin(self,resuming=False):
        r=self.invalidate()
        game_window=self.game_window if resuming and self.game else 0
        self.reset_moves()
        self.game_window=game_window
        self.count=0
        self.retries=0
        self.plan_failures=0
        self.active=True
        self.next.setEnabled(False)
        self.status.setText('正在重新观察桌面' if len(self.history)>1 else '正在观察桌面')
        self.show_info(next((s for s in reversed(self.history) if s.startswith('用户：')),'重新观察桌面'))
        D.restore(self.saved)
        self.edit.clearFocus()
        self.baseline=last_input()
        self.monitor=True
        later(85,lambda:self.capture(r))

    def reset_moves(self):
        self.repeat_replans=0
        self.moves=0
        self.unchanged=0
        self.game_window=0
        self.last_frame=None
        self.blocked=set()

    def capture(self,r,repair=False):
        if not self.gate.valid(r):return
        if self.monitor and self.baseline!=last_input():
            self.manual_input()
            return
        if self.count-self.moves>=16:self.pause('已达 16 步，请确认后继续');return
        if self.moves>=512:self.pause('已达 512 次移动，已暂停');return
        h=D.foreground()
        if not D.keyboard_window(h):h=0
        if self.game_window and h!=self.game_window:
            self.pause('游戏窗口已变化，已暂停')
            self.show_info('请返回原游戏窗口，再点 ▶ 重新观察。');return
        self.baseline=last_input()
        self.monitor=True
        self.active=True
        self.next.setEnabled(False)
        self.status.setText('模型正在决策  ·  第 %d 步'%(self.count+1))
        history=self.history.copy()
        if repair:history.append('系统：'+E.REPAIR_HINT)
        if self.handoff is not None:
            history.append('系统：用户刚手动操作过。按最新截图判断用户已完成哪些步骤，保留原任务；不要重放旧动作，不要向无关窗口输入。若当前窗口不属于此任务，先找回目标应用。')
        previous=self.last_frame
        avoid=set(self.blocked)
        if previous is not None:avoid.add(self.steps[-1][1])
        if self.game:
            history.append('当前为游戏任务。用 key 和 up/down/left/right，一次按一个方向。每步先看最新棋盘再决策。局面推进时允许重复按键；没变化就尝试别的方向。游戏结束请 done，不自动重开。')
        async def think():
            state='暂无键盘焦点，先点击需要操作的位置。' if not h else '按最新画面决定下一步。'
            try:img=await asyncio.to_thread(D.snap)
            except OSError as e:raise E.CaptureFailure() from e
            if previous is not None:
                sample=frame_sample(img)
                if frame_changed(previous,sample):
                    history.append('反馈：画面已变化，请根据新局面继续。')
                else:
                    history.append('反馈：上一方向没有改变画面。请改用其他有效方向，避开 '+','.join(sorted(avoid))+'，检查是否已结束或失焦。')
            elif avoid:
                history.append('反馈：已试过的无效方向为 '+','.join(sorted(avoid))+'。其余可选方向为 '+','.join(sorted(ARROWS-avoid))+'。')
            cmd=await asyncio.wait_for(E.plan(img,history+['桌面状态：'+state]),timeout=90)
            return cmd,h,img
        self.gate.request(r,think,lambda result:self.send('plan',r,result),lambda e:self.send('plan_error',r,(e,h)))
    def diagnostic(self,s):
        # UI-only: do not feed error text or service payloads to the model.
        self.log.moveCursor(QTextCursor.End)
        self.log.insertPlainText('诊断：'+s+'\n')
        self.log.ensureCursorVisible()
    def plan_failed(self,r,err,window):
        if not self.gate.valid(r):return
        code,label=E.problem(err)
        detail=(label+'。' if code=='format' else '')+E.PLAN_HINTS[code]
        repair=isinstance(err,E.InvalidReply) and err.reason in E.REPAIRABLE
        schedule=(200,) if repair else E.PLAN_BACKOFF_MS
        if (repair or code in E.TRANSIENT_PLAN) and self.plan_failures<len(schedule):
            i=self.plan_failures
            self.plan_failures+=1
            status=f'{label} · 重试 {i+1}/{len(schedule)}'
            self.status.setText(status)
            self.show_info('本次未执行任何动作。稍后重新读屏；按暂停或 Esc 可取消。')
            self.diagnostic(status)
            def retry():
                if not self.gate.valid(r) or not self.active:return
                h=D.foreground()
                if (h if D.keyboard_window(h) else 0)!=window:
                    self.pause('目标窗口已切换，已暂停')
                    self.show_info('请返回原窗口，再点 ▶ 重新观察。')
                    return
                if repair:self.capture(r,repair=True)
                else:self.capture(r)
            later(schedule[i],retry)
            return
        title=label+' · 已暂停'
        self.pause(title)
        self.show_info(detail)
        self.diagnostic(title+'。'+detail)
        if code in ('offline','loading','model'):self.probe()
    def proposal(self,r,result):
        d,h,img=result
        if last_input()!=self.baseline or D.held():self.manual_input();return
        a,t=d['action'],d['text']
        arrow=a=='key' and t in ARROWS
        if a in ('type','key') and (not h or D.foreground()!=h):
            self.reobserve(r,'尚无键盘焦点，请先点击目标控件或切换应用，不能直接按键或输入。')
            return
        if a in ('overlay','clear'):
            self.clear_pending()
            self.next.setEnabled(False)
            if a=='clear':
                self.ink.clear();self.ink.last=''
                self.show_info('已清除屏幕文字')
            else:
                self.ink.from_model(d)
                self.show_info(self.ink.last)
            self.status.setText('屏幕文字')
            self.record('助手：'+self.note)
            return
        if a in ('done','ask','mark'):
            self.clear_pending()
            if a=='mark':
                self.make_room(d)
                self.ring.point(d)
                later(6000,self.ring.hide)
            self.status.setText({'done':'本轮完成','ask':'需要你接手','mark':'已标出位置'}[a])
            self.record('助手：'+(t or d['why']))
            self.show_info(t or d['why'])
            if self.note:self.ink.answer(self.note)
            self.next.setEnabled(False)
            return
        if self.last_frame is not None:
            if frame_changed(self.last_frame,frame_sample(img)):
                self.unchanged=0
                self.blocked.clear()
            else:
                self.blocked.add(self.steps[-1][1])
                self.unchanged+=1
            self.last_frame=None
        if arrow:
            if self.unchanged>=4:
                self.pause('方向键多次无效，已暂停')
                self.show_info('请检查游戏是否结束、棋盘是否有焦点，再继续。')
                return
            if t in self.blocked:
                if self.retries>=3:
                    self.pause('方向键未改变画面，已暂停')
                    self.show_info('模型未找到新走法。请检查游戏是否已结束或失焦。')
                    return
                self.reobserve(r,'该方向没有生效，不要再选 '+','.join(sorted(self.blocked))+'，尝试另一个有效方向。')
                return
        sig=action_signature(d)
        if not arrow and len(self.steps)>=2 and self.steps[-2:]==[sig,sig]:
            self.repeated_action(r,a,h);return
        desc=ACTION_DESC[a]
        preview=desc+' '+t+'   '+d['why']
        self.show_info(preview)
        if a=='wait':
            self.record('已等待加载')
            self.count+=1
            self.steps.append(sig)
            self.repeat_replans=0
            later(400,lambda:self.capture(r))
            return
        if a in E.POSITION:
            self.make_room(d)
            self.ring.point(d)
        self.execute(r,d,h,img)
    def repeated_action(self,r,a,h):
        # Two identical actions already reached the OS. Never allow a third dispatch.
        desc=ACTION_DESC[a]
        detail=f'连续两次相同{desc}已发出，第三次未执行。请检查当前画面和已有结果，不要重复该动作。'
        advice='如果已有输入，先确认是否生效；可改用安全的新方法（如普通搜索框回车），遇敏感提交、发送或不确定的结果必须询问用户。'
        def same_window():
            try:
                now=D.foreground()
                return (now if D.keyboard_window(now) else 0)==h
            except Exception:return False
        if not self.repeat_replans and same_window():
            self.repeat_replans=1
            self.ring.hide()
            self.status.setText('已拦截重复'+desc+' · 重新观察')
            self.show_info(detail)
            self.diagnostic(detail+' 自动重新观察 1/1。')
            self.record('系统：'+detail+advice+' 请根据新截图决定一个不同的安全动作，或 ask/done。')
            def retry():
                if not self.gate.valid(r) or not self.active:return
                if not same_window():
                    self.pause('目标窗口已切换，已暂停')
                    self.show_info('重复动作未发出。请核对当前应用后点 ▶ 重新观察。')
                    return
                self.capture(r)
            later(240,retry)
            return
        title='连续重复操作（'+desc+'）· 已暂停'
        self.pause(title)
        self.show_info(detail+' 模型没有找到可靠的新方法，请补充指令或接手。')
        self.diagnostic(title+'。'+detail)
    def reobserve(self,r,reason):
        if not self.gate.valid(r):return
        self.retries+=1
        self.ring.hide()
        if self.retries>3:
            self.pause('暂时无法定位，请说出应用或控件名称')
            self.show_info(reason)
            return
        self.record('系统：未执行。'+reason)
        self.status.setText('正在重新定位')
        later(240,lambda:self.capture(r))
    def execute(self,r,d,h,img):
        if not self.gate.valid(r):return
        if self.monitor and self.baseline!=last_input():self.manual_input();return
        self.monitor=False
        self.active=True
        self.status.setText('执行中  ·  可以插话')
        initial=self.baseline
        def work():
            nonlocal initial
            phase='执行前复核画面'
            try:
                if not D.similar(img,D.snap(),d):
                    raise D.Reobserve('画面变化，重新观察后决定下一步')
                def inject(fn):
                    nonlocal initial
                    mic=self.mic
                    while mic and time.monotonic()<mic.guard_until:
                        if not self.gate.valid(r):return False
                        time.sleep(.005)
                    def one():
                        nonlocal initial
                        if last_input()!=initial or D.held():raise D.ManualInput()
                        fn()
                        initial=last_input()
                    return self.gate.commit(r,one)
                phase='执行桌面动作'
                if self.gate.valid(r) and D.perform(d,h,inject):
                    self.send('sent',r,(d,initial,h,frame_sample(img) if d['action']=='key' and d['text'] in ARROWS else None))
            except D.ManualInput:self.send('manual',r,None)
            except D.Reobserve as e:
                if last_input()!=initial:self.send('manual',r,None)
                else:self.send('reobserve',r,str(e))
            except D.pywintypes.error as e:
                self.send('action_error',r,(D.WinActionError(e,phase,False if phase=='执行前复核画面' else None),initial,h))
            except Exception as e:self.send('action_error',r,(e,initial,h))
        thread(work)
    def toggle_mic(self):
        if self.mic:
            self.close_mic()
            self.pause('麦克风已关闭')
            return
        self.pause('正在加载离线语音')
        self.listen.setChecked(False)
        try:
            from speech import Mic
        except ImportError:
            self.pause('语音依赖未安装')
            self.show_info('可继续打字。若需要麦克风，请按 README 安装可选语音依赖及模型。')
            return
        def begin():
            with self.gate.lock:
                if self.mic is not m or m.stop.is_set():return None
                r=self.gate.interrupt()
                self.send('audio',m,('onset',r))
                return r
        m=Mic(begin,lambda typ,data:self.send('audio',m,(typ,data)))
        self.mic=m
        thread(m.run)
    def close_mic(self):
        self.mic_ready=False
        with self.gate.lock:
            if self.mic:self.mic.stop.set()
            self.mic=None
        self.listen.setChecked(False)
        self.listen.setChecked(False)
        self.meter.level=0
        self.meter.live=False
        self.meter.update()
    def audio(self,typ,data):
        if typ=='level':
            self.meter.level=data
            self.meter.update()
        elif typ=='ready':
            self.mic_ready=True
            self.meter.live=True
            self.listen.setChecked(True)
            self.listen.setToolTip(data+' · Ctrl + Shift + 空格')
            if not self.active:self.status.setText('可以说话了  ·  仅本地识别')
        elif typ=='onset' and self.gate.valid(data):
            if self.status.text().startswith('执行中'):
                self.record('中途打断，上一操作可能只完成了一部分，请根据画面确认。')
            self.clear_pending()
            self.ink.clear()
            self.next.setEnabled(False)
            self.status.setText('正在听  ·  已暂停旧操作')
            self.show_info('请继续说，停顿后会按新要求重新判断。')
        elif typ=='partial':
            ticket,s=data
            if s and self.gate.valid(ticket):self.show_info('听写中  '+s+'…')
        elif typ=='words':
            ticket,s=data
            if ticket is None or ticket<self.voice_floor:return
            if not self.gate.valid(ticket):
                if s:self.record('用户：'+s)
                return
            self.show_info('听到：'+s)
            self.instruct(s)
        elif typ=='fault':
            self.close_mic()
            self.pause('语音已关闭，仍可打字')
            self.show_info(data)
    def speak(self):
        if not self.note:return
        self.pause('朗读中  ·  麦克风已关闭')
        self.close_mic()
        s=self.note
        r=self.gate.rev
        def read():
            import pythoncom,win32com.client
            pythoncom.CoInitialize()
            try:
                voice=win32com.client.Dispatch('SAPI.SpVoice')
                voice.Speak(s,17)
                while not voice.WaitUntilDone(45):
                    if not self.gate.valid(r):voice.Speak('',3);break
                self.send('read',r,None)
            except Exception as e:self.send('read_error',r,e)
            finally:pythoncom.CoUninitialize()
        thread(read)
    def receive(self,msg):
        kind,r,*args=msg
        if kind=='model':
            ok,message=r
            self.server.setText('● 模型在线' if ok else '检查模型')
            self.server.setToolTip(message)
            return
        if kind=='audio':
            if r is self.mic:self.audio(*args[0])
            return
        if not self.gate.valid(r):return
        data=args[0]
        if kind=='manual':self.manual_input(partial=True)
        if kind=='plan_error':self.plan_failed(r,*data);return
        if kind=='plan':
            self.plan_failures=0
            if self.handoff is not None:self.handoff['result']=data
            else:self.proposal(r,data)
        if kind=='reobserve':self.reobserve(r,data)
        if kind=='sent':
            d,self.baseline,h,self.last_frame=data
            if self.last_frame is not None and self.game:
                self.game_window=h
                self.moves+=1
            if self.last_frame is None and d['action']!='wait':
                self.blocked.clear()
                self.unchanged=0
            self.ring.hide()
            self.retries=0
            self.repeat_replans=0
            self.steps.append(action_signature(d))
            self.record('已发出：'+json.dumps({k:v for k,v in d.items() if not k.startswith('_')},ensure_ascii=False,separators=(',',':')))
            self.monitor=True
            self.count+=1
            self.status.setText('检查执行结果')
            later(320 if d['action'] in ('click','double','right_click','key') else 155,lambda:self.capture(r))
        if kind=='action_error':
            err,stamp,window=data
            self.action_failed(r,err,stamp,window)
        if kind=='read_error':
            self.pause('系统朗读失败 · 已暂停')
            self.show_info('请检查 Windows 语音。朗读失败不会重新执行桌面动作。')
            self.diagnostic('系统朗读失败（'+type(data).__name__+'）')
        if kind=='read':self.status.setText('朗读结束')
    def action_failed(self,r,err,stamp,window):
        if not self.gate.valid(r):return
        # Only invalid target handles BEFORE any input dispatch can be tried again.
        # Re-observe the same app and ask for a new proposal; never replay the failed action.
        win=isinstance(err,D.WinActionError)
        if win and err.retryable and self.retries<2:
            def still_target():
                try:return bool(window and D.foreground()==window and D.keyboard_window(window))
                except Exception:return False
            try:can_retry=still_target() and last_input()==stamp and not D.held()
            except Exception:can_retry=False
            if can_retry:
                self.retries+=1
                self.baseline=stamp
                self.monitor=True
                self.ring.hide()
                reason=f'Windows 目标已失效：{err}；未派发输入，重新观察 {self.retries}/2'
                self.status.setText('目标暂时失效 · 重观测 %d/2'%self.retries)
                self.show_info(reason)
                self.diagnostic(reason)
                def retry_target():
                    if not self.gate.valid(r) or not self.active:return
                    if not still_target():
                        self.pause('目标窗口已切换，已暂停')
                        self.show_info('没有重新派发输入；请返回原窗口后点 ▶ 继续。')
                        return
                    self.capture(r)
                later(240,retry_target)
                return
        known=('Windows 拒绝输入，请手动操作','终端或安全窗口，请手动接管',
               '文字已部分输入，请核对后继续','第一次点击后目标不再可靠，已停止双击')
        label=(f'桌面操作失败（{err.api} / {err.code if err.code is not None else "未知"}）'
               if win else next((v for v in known if isinstance(err,RuntimeError) and str(err)==v),
                                 '桌面操作失败（'+type(err).__name__+'）'))
        self.pause(label if '暂停' in label else label+' · 已暂停')
        if win:
            detail=f'阶段：{err.phase}。'+('尚未派发按键、点击或文字。本步未重试，请检查窗口状态后点 ▶ 继续。'
                            if err.attempted is False else '可能已有部分输入，本步未重试。请先核对画面再点 ▶ 继续。')
        else:detail='本步未重试。请先检查是否已有输入或点击；确认安全后再点 ▶ 重新观察。'
        self.show_info(detail)
        self.diagnostic(label+'。'+detail)
        if self.history and not(win and err.attempted is False):
            self.record('系统：上一步可能部分完成。先核实当前画面；不能确定是否完成时请询问，不要重放。')
    def closeEvent(self,e):
        self.stop()
        self.timer.stop()
        self.ring.close()
        self.ink.close()
        e.accept()

if __name__=='__main__':
    import win32event,winerror
    lock=win32event.CreateMutex(None,False,'Local\\LocalDivePanel1')
    if D.api.GetLastError()==winerror.ERROR_ALREADY_EXISTS:
        h=D.gui.FindWindow(None,'LocalDive')
        if h:
            D.gui.ShowWindow(h,9)
            try:D.gui.SetForegroundWindow(h)
            except Exception:pass
        sys.exit()
    app=QApplication(sys.argv)
    app.setFont(QFont('Microsoft YaHei UI',10))
    panel=Panel()
    panel.show()
    sys.exit(app.exec())
