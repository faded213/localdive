import ctypes as c, ctypes.wintypes as wt, time, os, re
import pywintypes
import win32api as api, win32gui as gui, win32process as proc
from PIL import ImageGrab, ImageChops, ImageStat
from engine import POSITION
u=c.windll.user32
def foreground(): return gui.GetForegroundWindow()
def own(h):
    try:return bool(h and proc.GetWindowThreadProcessId(h)[1]==os.getpid())
    except Exception:return False
class Reobserve(Exception): pass
class ManualInput(Exception): pass

# Only fixed Windows API identifiers and numeric error codes are safe to surface.
# The OS error message can contain window titles, file paths or other private data.
WIN_APIS=frozenset(('GetWindowText','GetClassName','IsWindow','IsWindowVisible','IsIconic',
                    'GetWindowThreadProcessId','GetForegroundWindow','WindowFromPoint','GetAncestor',
                    'GetCursorPos','SetCursorPos','GetSystemMetrics','GetAsyncKeyState','SendInput',
                    'GetLastInputInfo','SetForegroundWindow'))
STALE_TARGET_APIS=frozenset(('GetWindowText','GetClassName','IsWindow','IsWindowVisible',
                             'IsIconic','GetWindowThreadProcessId','WindowFromPoint','GetAncestor'))
class WinActionError(RuntimeError):
    def __init__(self,err,phase,attempted):
        self.api=err.funcname if err.funcname in WIN_APIS else '未知 Windows API'
        self.code=err.winerror if type(err.winerror) is int and 0<=err.winerror<=0xffffffff else None
        self.phase=phase
        self.attempted=attempted
        self.retryable=(attempted is False and self.code in (6,1400) and self.api in STALE_TARGET_APIS)
        super().__init__(f'{self.api} / Win32 {self.code if self.code is not None else "未知"} / {phase}')

class DispatchTrace:
    def __init__(self):
        self.phase='检查键鼠状态'
        self.attempted=False
    def send(self,events):
        # Set the flag BEFORE sending; even a failing SendInput can have partial effects.
        self.attempted=True
        send(events)
def held():
    # Only a yes/no check during handover. No key contents are stored.
    return any(api.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,5,6,16,17,18,91,92))
def input_busy():
    # While yielding, also account for held arrows, space, and text keys
    # between their first press and Windows' key-repeat delay.
    return held() or any(api.GetAsyncKeyState(k)&0x8000
                         for k in range(8,223) if k not in (20,144,145))
def bounds():
    return tuple(api.GetSystemMetrics(i) for i in (76,77,78,79))
def point(d):
    left,top,w,h=bounds()
    x,y=pixel(d,w,h)
    return left+x,top+y
def keyboard_window(h):
    return bool(h and gui.IsWindow(h) and not own(h) and gui.IsWindowVisible(h)
                and not gui.IsIconic(h) and gui.GetClassName(h) not in
                ('Progman','WorkerW','Shell_TrayWnd','Shell_SecondaryTrayWnd'))
def restore(h):
    if keyboard_window(h) and own(foreground()):
        try: gui.SetForegroundWindow(h)
        except Exception: pass
def protect(hwnd):
    return u.SetWindowDisplayAffinity(int(hwnd),0x11)
def snap():
    image=ImageGrab.grab(all_screens=True).convert('RGB')
    image.thumbnail((1920,1200) if api.GetSystemMetrics(80)>1 else (1344,896))
    return image
def pixel(d,w,h):
    return round(d['x']*(w-1)/1000),round(d['y']*(h-1)/1000)
def similar(old,new,d):
    if old.size!=new.size:return False
    diff=ImageChops.difference(old,new)
    if d['action'] in POSITION:
        x,y=pixel(d,*old.size)
        if max(ImageStat.Stat(diff.crop((x-26,y-18,x+26,y+18))).mean)>15:return False
    return max(ImageStat.Stat(diff).mean)<13

class Keyboard(c.Structure):
    _fields_=[('vk',wt.WORD),('scan',wt.WORD),('flags',wt.DWORD),('time',wt.DWORD),('extra',c.c_size_t)]
class Mouse(c.Structure):
    _fields_=[('dx',wt.LONG),('dy',wt.LONG),('data',wt.DWORD),('flags',wt.DWORD),('time',wt.DWORD),('extra',c.c_size_t)]
class Data(c.Union):
    _fields_=[('ki',Keyboard),('mi',Mouse)]
class Input(c.Structure):
    _fields_=[('kind',wt.DWORD),('data',Data)]
def send(events):
    seq=(Input*len(events))(*events)
    if u.SendInput(len(seq),seq,c.sizeof(Input))!=len(seq):raise RuntimeError("Windows 拒绝输入，请手动操作")
def key(vk,up=0,scan=0):
    flags=(4 if scan else 1 if vk in (37,38,39,40) else 0)|up
    return Input(1,Data(ki=Keyboard(vk,scan,flags,0,0)))
def text_events(ch):
    codes=ch.encode('utf-16-le')
    return [key(0,f,int.from_bytes(codes[i:i+2],'little')) for i in range(0,len(codes),2) for f in (0,2)]
def keys(s):
    codes={'enter':13,'tab':9,'esc':27,'left':37,'up':38,'right':39,'down':40,'backspace':8}
    v=[17,ord(s[-1].upper())] if s.startswith('ctrl+') else [codes[s]]
    return [key(k) for k in v]+[key(k,2) for k in reversed(v)]
def button(flags,data=0):return Input(0,Data(mi=Mouse(0,0,data,flags,0,0)))
def free_input():
    if held():raise ManualInput()
def guard(hwnd):
    if not hwnd or not gui.IsWindow(hwnd) or own(hwnd):raise Reobserve('目标已离开原位置')
    if re.search(r'PowerShell|命令提示符|Windows Terminal|cmd\.exe|注册表编辑器|管理员:|密码管理|Windows 安全|(?:^|\b)Basalt(?:\s|$)|模型服务控制台|llama-server',gui.GetWindowText(hwnd),re.I) or gui.GetClassName(hwnd) in ('ConsoleWindowClass','CASCADIA_HOSTING_WINDOW_CLASS'):
        raise RuntimeError("终端或安全窗口，请手动接管")
def check_target(hwnd):
    if not keyboard_window(hwnd) or foreground()!=hwnd:raise Reobserve('当前没有可靠的键盘焦点，请先点击需要输入的控件或切换应用')
    guard(hwnd)
    free_input()
def pointer_target(pt):
    window=gui.WindowFromPoint(pt)
    if not window:raise Reobserve('坐标处没有可用窗口')
    target=u.GetAncestor(window,2) or window
    guard(target)
    return target
def perform(d,hwnd,commit):
    trace=DispatchTrace()
    try:return _perform(d,hwnd,commit,trace)
    except pywintypes.error as e:raise WinActionError(e,trace.phase,trace.attempted) from None

def _perform(d,hwnd,commit,trace):
    a,t=d['action'],d['text']
    free_input()
    if a=='key':
        trace.phase='检查键盘焦点'
        check_target(hwnd)
        trace.phase='派发按键'
        return commit(lambda:trace.send(keys(t)))
    if a=='type':
        for i,ch in enumerate(t):
            try:
                trace.phase='检查文字输入焦点'
                check_target(hwnd)
                trace.phase='派发文字'
                if not commit(lambda:trace.send(text_events(ch))):return False
            except (ManualInput,Reobserve):
                if i:raise RuntimeError('文字已部分输入，请核对后继续')
                raise
            time.sleep(.006)
        return True
    if a not in ('click','double','right_click','scroll'):raise ValueError('未知动作')
    trace.phase='定位鼠标目标'
    pt=point(d)
    target=pointer_target(pt)
    trace.phase='读取鼠标位置'
    origin=api.GetCursorPos()
    for frac in (.22,.57,.85,1):
        near=tuple(round(a+(b-a)*frac) for a,b in zip(origin,pt))
        trace.phase='移动光标'
        if not commit(lambda:api.SetCursorPos(near)):return False
        if frac<1:time.sleep(.012)
    time.sleep(.035)
    for i in range(2 if a=='double' else 1):
        try:
            trace.phase='复核鼠标目标'
            if api.GetCursorPos()!=pt:raise ManualInput()
            if pointer_target(pt)!=target:raise Reobserve('鼠标下的窗口已变化')
            free_input()
            events=([button(2048,360 if t=='up' else -360)] if a=='scroll' else
                    [button(8),button(16)] if a=='right_click' else [button(2),button(4)])
            trace.phase='派发'+{'click':'单击','double':'双击','right_click':'右键','scroll':'滚动'}[a]
            if not commit(lambda:trace.send(events)):return False
        except (ManualInput,Reobserve):
            if i:raise RuntimeError('第一次点击后目标不再可靠，已停止双击')
            raise
        if a=='double': time.sleep(.055)
    return True
