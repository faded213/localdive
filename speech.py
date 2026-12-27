import threading, time, queue, re, os
from pathlib import Path
import numpy as np
ROOT=Path(os.environ.get('LOCALDIVE_SPEECH_DIR', str(Path(__file__).resolve().parent/'models'))).expanduser()

def recognizer():
    import sherpa_onnx as so
    candidates=sorted(ROOT.glob('model*.onnx'))
    if len(candidates)!=1 or not (ROOT/'tokens.txt').is_file():
        raise RuntimeError('请准备一份 SenseVoice ONNX 模型及 tokens.txt（见 README）')
    return so.OfflineRecognizer.from_sense_voice(model=str(candidates[0]),
        tokens=str(ROOT/'tokens.txt'),num_threads=3,use_itn=True,language='auto',provider='cpu')
def decode(rec,x):
    s=rec.create_stream()
    s.accept_waveform(16000,x)
    rec.decode_stream(s)
    return re.sub(r'<\|.*?\|>','',s.result.text).strip()

def detector():
    import sherpa_onnx as so
    cfg=so.VadModelConfig()
    v=cfg.silero_vad
    if not (ROOT/'silero.onnx').is_file():raise RuntimeError('请准备 silero.onnx（见 README）')
    v.model=str(ROOT/'silero.onnx')
    v.threshold=.5
    v.min_speech_duration=.096
    v.min_silence_duration=.48
    v.max_speech_duration=25
    cfg.sample_rate=16000
    return so.VoiceActivityDetector(cfg,buffer_size_in_seconds=40)

class Mic:
    def __init__(self,begin,emit):
        self.begin=begin
        self.emit=emit
        self.stop=threading.Event()
        self.audio=queue.Queue(60)
        self.jobs=queue.Queue()
        self.guard_until=0.0
        self.noise=.001
        self.last_burst=-1.0
    def early_audio(self,block):
        # A rising edge can precede Silero by several frames. Hold events only
        # during that short ambiguity, without cancelling on clicks or fans.
        rms=float(np.sqrt(np.mean(block*block)))
        now=time.monotonic()
        if rms>max(.006,3*self.noise) and now-self.last_burst>.45:
            self.guard_until=now+.20
            self.last_burst=now
        self.noise=.96*self.noise+.04*min(.06,rms)
    def run(self):
        try:
            import sounddevice as sd
            rec=recognizer()
            vad=detector()
            threading.Thread(target=self.transcribe,args=(rec,),daemon=True).start()
            def push(x,n,t,status):
                if self.stop.is_set(): raise sd.CallbackStop
                if status.input_overflow or self.audio.full():
                    self.stop.set()
                    self.emit('fault','音频中断，请重新开启麦克风')
                    raise sd.CallbackAbort
                self.early_audio(x[:,0])
                self.audio.put_nowait(x[:,0].copy())
            device=sd.query_devices(kind='input')
            with sd.InputStream(channels=1,dtype='float32',samplerate=16000,blocksize=512,
                                latency='low',callback=push) as stream:
                reported=False
                opened=time.monotonic()
                ticket=None
                frames=0
                while not self.stop.is_set():
                    try: x=self.audio.get(timeout=.4)
                    except queue.Empty:
                        if not stream.active or (not reported and time.monotonic()-opened>4): raise RuntimeError('未收到麦克风数据')
                        continue
                    if not reported:
                        reported=True
                        self.emit('ready',device['name'])
                    self.emit('level',float(np.sqrt(np.mean(x*x))))
                    vad.accept_waveform(x)
                    if ticket is None and (vad.is_speech_detected() or not vad.empty()):
                        ticket=self.begin()
                        frames=0
                    if ticket is not None:
                        frames+=1
                        if frames%25==0 and vad.empty() and self.jobs.empty():
                            part=np.array(vad.current_segment.samples,dtype=np.float32)
                            if len(part)>5000:self.jobs.put((ticket,part,False))
                    while not vad.empty():
                        self.jobs.put((ticket,np.array(vad.front.samples,dtype=np.float32),True))
                        vad.pop()
                        ticket=None
        except Exception as e:
            self.emit('fault','麦克风不可用（'+type(e).__name__+'）；请检查设备、依赖及语音模型目录')
        finally:
            self.jobs.put(None)
    def transcribe(self,rec):
        while not self.stop.is_set():
            job=self.jobs.get()
            if job is None: return
            ticket,x,final=job
            try: self.emit('words' if final else 'partial',(ticket,decode(rec,x)))
            except Exception as e:
                self.emit('fault','识别失败（'+type(e).__name__+'）')
                return
