"""Click-through screen text. Never generates keyboard events."""
import re,time,math
from PySide6.QtCore import Qt,QTimer,QRectF,QPointF
from PySide6.QtGui import QColor,QFont,QFontMetricsF,QPainter,QPainterPath,QPen,QLinearGradient,QBrush
from PySide6.QtWidgets import QApplication,QWidget
import desktop as D

COLORS={'彩虹':'rainbow','渐变':'rainbow','极光':'rainbow','天蓝':'#088adf','青色':'#008e9b','金色':'#bc7900','紫色':'#8640ec','蓝色':'#196FED','红色':'#e92d45','黄色':'#ffc400','橙色':'#ec6500','粉色':'#ed4e99','绿色':'#14844d','白色':'#FFFFFF','黑色':'#101016'}
NAMES={'red':'红色','green':'绿色','blue':'蓝色','white':'白色','yellow':'黄色','black':'黑色','pink':'粉色','gold':'金色','orange':'橙色','purple':'紫色','cyan':'青色','gradient':'彩虹'}
def tone(value,default):
    t=str(value).strip().lower()
    if t in ('rainbow','transparent') or re.fullmatch('#[a-f0-9]{6}',t):return t
    return COLORS.get(NAMES.get(t,t),default)
def number(s):
    if s.isdigit():return int(s)
    nums='零一二三四五六七八九'
    if '百' in s:
        a,b=s.split('百',1)
        return max(1,nums.find(a))*100+number(b.lstrip('零'))
    if '十' in s:
        a,b=s.split('十',1)
        return max(1,nums.find(a))*10+max(0,nums.find(b))
    return max(0,nums.find(s))
def style(s,base):
    d=dict(base)
    s=s.replace('半透明白色背景','白色背景').replace('透明白色背景','白色背景').replace('半透明白色','白底').replace('透明白色','白底')
    bg=re.search(r'(?:背景(?:色)?|底色)(?:改为|调成|设为|换成|改成|用|是|为)?(透明|黑色?|白色?|蓝色?|红色?|紫色?|#[a-fA-F0-9]{6})|(黑|白|红|蓝|紫)底',s)
    if bg:
        c=bg.group(1) or bg.group(2)
        d['bg']='transparent' if c=='透明' else tone(c+'色' if len(c)==1 else c,'#101016')
        s=s[:bg.start()]+s[bg.end():]
    if '透明背景' in s or '不要背景' in s or '去掉背景' in s:d['bg']='transparent'
    if '黑色背景' in s:s=s.replace('黑色背景','');d['bg']='#101016'
    if '白色背景' in s:s=s.replace('白色背景','');d['bg']='#ffffff'
    if d['bg']!=base['bg'] and d['bg']!='transparent':
        d['color']='#171b25' if QColor(d['bg']).lightness()>165 else '#ffffff'
    s=re.sub('([红蓝青紫绿金黄白黑粉橙])字',r'\1色字',s)
    for k in COLORS:
        if k in s:d['color']=COLORS[k];break
    hexcode=re.search('#[a-fA-F0-9]{6}',s)
    if hexcode:d['color']=hexcode.group()
    sz=re.search(r'([0-9零一二三四五六七八九十百]{1,4})\s*(?:号|像素|px|磅)',s,re.I) or re.search(r'(?:字号|大小)(?:设为|改成|调到|改为|为)?\s*(\d{1,3})',s)
    if sz:d['size']=number(sz.group(1))
    elif '放大一倍' in s:d['size']*=2
    elif re.search('再大|大点|大一|放大|调大|大些',s):d['size']=round(d['size']*1.35)
    elif re.search('再小|小点|小一|缩小|调小|小些',s):d['size']=round(d['size']*.75)
    elif re.search('大字|大号|超大',s):d['size']=72
    d['size']=max(14,min(160,d['size']))
    for word,x,y in [('左上',200,180),('右上',800,180),('左下',200,820),('右下',800,820),('上方',500,190),('顶部',500,160),('下方',500,810),('底部',500,840),('中间',500,500),('中央',500,500),('正中',500,500),('居中',500,500)]:
        if word in s:d.update(x=x,y=y);break
    for word,f in [('宋体','SimSun'),('黑体','SimHei'),('楷体','KaiTi'),('微软雅黑','Microsoft YaHei UI'),('等宽','Consolas')]:
        if word in s:d['font']=f
    return d

class Ink(QWidget):
    def __init__(self):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.prefs=dict(size=42,color='#171b25',bg='#ffffff',font='Microsoft YaHei UI',x=500,y=500)
        self.last=''
        self.frames=QTimer(self)
        self.frames.timeout.connect(self.advance)
        self.life=QTimer(self)
        self.life.setSingleShot(True)
        self.life.timeout.connect(self.clear)
    def clear(self):
        self.frames.stop()
        self.life.stop()
        self.hide()
    def shortcut(self,raw):
        s=raw.strip().strip('。')
        if re.fullmatch(r'(?:请|帮我)?(?:清除|清空|关掉|去掉|隐藏|移除)(?:屏幕上?的?)?(?:字幕|屏幕文字|浮字|标注|叠字|这行字|这段字)',s):
            self.clear();self.last=''
            return '已清除屏幕文字'
        # Only handle unambiguous display requests here. Leave app edits to the selected model.
        quoted=re.search(r'[“「『"‘](.+?)[”」』"’]',s,re.S)
        head=s[:quoted.start()]+s[quoted.end():] if quoted else s
        if re.search('文档|记事本|输入框|表格|编辑器|浏览器|搜索|发送|网页|演示文稿|幻灯片|PPT|Word',head,re.I):return
        display=re.search(r'屏幕|桌面上|字幕|浮字|悬浮|叠字|打在|投影',head)
        verb=re.search(r'写上|写下|显示|打出|打上|写出|展示|写|打字|打印|输入',head)
        if display and verb:
            if quoted:txt=quoted.group(1)
            else:
                txt=s[verb.end():].strip(' ，,:：')
                if '：' in txt:txt=txt.split('：',1)[1]
                if not txt or re.search('颜色|[红蓝绿黄粉金青白黑紫]色|字号|号字|背景|什么|总结|翻译|回答|当前|一首|一句|一段',txt):return
                head=s[:verb.end()]
            self.put(txt,style(head,self.prefs))
            return txt
        if self.last and not quoted and len(s)<=55 and re.search(r'字体|这行字|这段字|字号|字幕|放大|缩小|大一点|小一点|改成|换成|调成|改为|背景|底色|移到|居中',s):
            new=style(s,self.prefs)
            if new!=self.prefs:
                self.put(self.last,new);return self.last
    def put(self,txt,opts):
        self.last=txt[:480]
        self.prefs=dict(opts)
        self.display(self.last,opts,0)
    def from_model(self,d):
        opts=dict(self.prefs)
        for k in ('x','y','size','color','bg','font'):
            if k in d:opts[k]=d[k]
        self.put(d['text'] or self.last,opts)
    def answer(self,s):
        self.display(s[:320]+('…' if len(s)>320 else ''),dict(self.prefs,size=23,x=500,y=740),max(5400,min(26000,len(s)*195)))
    def display(self,s,opts,duration):
        self.clear()
        if not s:return
        self.opts=opts
        pt=D.point(opts)
        screen=QApplication.primaryScreen()
        for sc in QApplication.screens():
            g=sc.geometry();ratio=sc.devicePixelRatio()
            if 0<=pt[0]-g.x()<g.width()*ratio and 0<=pt[1]-g.y()<g.height()*ratio:
                screen=sc;break
        g=screen.geometry();area=screen.availableGeometry()
        cx=g.x()+round((pt[0]-g.x())/screen.devicePixelRatio())
        cy=g.y()+round((pt[1]-g.y())/screen.devicePixelRatio())
        px=opts['size']
        while True:
            font=QFont(opts['font'])
            font.setPixelSize(px)
            font.setWeight(QFont.DemiBold)
            m=QFontMetricsF(font)
            self.lineh=math.ceil(m.height()*1.1)
            lines=[]
            limit=min(area.width()-86,max(610,area.width()*(.80 if not duration else .49)))
            for line in s.splitlines()[:26]:
                acc=''
                for ch in line:
                    if acc and m.horizontalAdvance(acc+ch)>limit:
                        lines.append(acc);acc=''
                    acc+=ch
                lines.append(acc or ' ')
            if len(lines)*self.lineh<area.height()-120 or px<=15:break
            px=max(14,round(px*.82))
        self.f=font
        self.lines=lines or [' ']
        self.n=sum(map(len,self.lines))
        self.pad=round(min(40,px*.35+12))
        w=math.ceil(max(m.horizontalAdvance(line) for line in self.lines))+2*self.pad+10
        h=len(self.lines)*self.lineh+self.pad+12
        self.setGeometry(max(area.left()+8,min(area.right()-w-8,cx-w//2)),max(area.top()+8,min(area.bottom()-h-8,cy-h//2)),w,h)
        self.born=time.monotonic()
        self.speed=min(55,1850/max(1,self.n))
        self.show()
        D.protect(self.winId())
        self.frames.start(24)
        if duration:self.life.start(int(duration+self.speed*self.n))
        self.advance()
    def advance(self):
        self.elapsed=1000*(time.monotonic()-self.born)
        self.count=min(self.n,int(self.elapsed/self.speed)+1)
        if self.elapsed>self.n*self.speed+620:self.frames.stop()
        self.update()
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.TextAntialiasing)
        o=self.opts
        p.setOpacity(min(1,.26+self.elapsed/125))
        if o['bg']!='transparent':
            bg=QColor(o['bg']);bg.setAlpha(204)
            p.setPen(QPen(QColor(137,150,173,110),1))
            p.setBrush(bg)
            rad=min(26,self.height()*.29)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),rad,rad)
        p.setFont(self.f)
        fm=QFontMetricsF(self.f)
        n=self.count
        color=QColor(o['color'])
        if o['color']=='rainbow':
            gradient=QLinearGradient(10,0,self.width()-10,self.height())
            palette=('#008c9d','#2069ff','#8444ed','#e22e89','#ec7100') if QColor(o['bg']).lightness()>160 else ('#77FFF1','#66B7FF','#BE91FF','#FF8EB9','#FFDF83')
            for i,c in enumerate(palette):gradient.setColorAt(i/4,QColor(c))
            brush=QBrush(gradient)
        else:brush=QBrush(color)
        path=QPainterPath()
        for i,line in enumerate(self.lines):
            x=(self.width()-fm.horizontalAdvance(line))/2
            y=(self.height()-len(self.lines)*self.lineh)/2+(i+.5)*self.lineh+(fm.ascent()-fm.descent())/2
            seg=line[:n]
            path.addText(QPointF(x,y),self.f,seg)
            n-=len(seg)
            if not n:break
        if o['bg']=='transparent' or (o['color']!='rainbow' and abs(color.lightness()-QColor(o['bg']).lightness())<40):
            p.setPen(QPen(QColor(0,0,0,128) if color.lightness()>80 or o['color']=='rainbow' else QColor(255,255,255,160),max(2,self.f.pixelSize()*.08),Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.fillPath(path,brush)
        if self.elapsed<self.speed*self.n+500:
            p.setPen(Qt.NoPen)
            p.setBrush(brush)
            p.drawRoundedRect(QRectF(x+fm.horizontalAdvance(seg)+4,y-fm.ascent()*.82,max(2,self.f.pixelSize()*.058),self.f.pixelSize()*.94),2,2)
        p.end()
