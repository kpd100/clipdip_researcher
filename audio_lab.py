import sys,os,time,json,traceback
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt,QThread,Signal,QUrl,QRectF
from PySide6.QtGui import QPainter,QColor,QImage,QAction,QKeySequence
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QFileDialog,QProgressBar,QPlainTextEdit,QSplitter,QComboBox,QSlider,QMenu,QCheckBox,QToolButton,QStyle,QMessageBox
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
import audio_research as research
HOME=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'ClipDipAudioLab';HOME.mkdir(parents=True,exist_ok=True)
class Task(QThread):
 progress=Signal(int,str);done=Signal(object);error=Signal(str)
 def __init__(self,fn):super().__init__();self.fn=fn
 def run(self):
  try:self.done.emit(self.fn(self.progress.emit))
  except Exception:self.error.emit(traceback.format_exc())
from audio_tracks import Plot
from PySide6.QtCore import QProcess,QTimer
from PySide6.QtMultimedia import QAudioSink,QAudioFormat
import imageio_ffmpeg

RATE=48000

def soften_edges(raw):
 # Keep the exact frame count and both channels. Round both ends to zero.
 samples=np.frombuffer(raw,dtype='<i2').reshape(-1,2).copy()
 if len(samples)<8:raise ValueError('Выберите более длинный участок')
 n=min(round(.005*RATE),len(samples)//4)
 ramp=(.5-.5*np.cos(np.linspace(0,np.pi,n)))[:,None]
 samples[:n]=np.rint(samples[:n]*ramp)
 samples[-n:]=np.rint(samples[-n:]*ramp[::-1])
 return samples.tobytes()

class LoopOutput:
 def __init__(self,w):
  self.w=w;self.sink=None;self.job=None;self.data=b''
  self.timer=QTimer(w);self.timer.setInterval(10);self.timer.timeout.connect(self.feed)
  self.restart=QTimer(w);self.restart.setSingleShot(True);self.restart.timeout.connect(w.play_selection)
 def active(self):
  return self.sink is not None or self.job is not None or self.restart.isActive()
 def stop(self):
  self.timer.stop();self.restart.stop()
  if self.job is not None:
   job,self.job=self.job,None
   job.kill();job.deleteLater()
  if self.sink is not None:
   self.sink.reset();self.sink.deleteLater();self.sink=None
  self.data=b''
  self.w.play_icon(QMediaPlayer.PlaybackState.PausedState)
 def start(self,start):
  self.stop()
  w=self.w;w.player.pause();w.selection_playing=False
  self.start_ms=round(w.lo*1000);self.offset=max(0,round((start-w.lo)*RATE))
  self.ms=round(start*1000)
  job=QProcess(w);self.job=job
  job.finished.connect(lambda code,status:self.ready(job,code))
  job.errorOccurred.connect(lambda err:self.failed(job,job.errorString()))
  job.start(imageio_ffmpeg.get_ffmpeg_exe(),['-nostdin','-v','error','-ss',str(w.lo),'-i',w.path,'-t',str(w.hi-w.lo),'-vn','-ar',str(RATE),'-ac','2','-f','s16le','pipe:1'])
  w.play_icon(QMediaPlayer.PlaybackState.PlayingState)
 def failed(self,job,error):
  if job is not self.job:return
  self.stop();self.w.loop.setChecked(False);self.w.note(error);self.w.status.setText('Не удалось воспроизвести цикл. Подробности в журнале.')
 def ready(self,job,code):
  if job is not self.job:return
  if code:return self.failed(job,bytes(job.readAllStandardError()).decode(errors='replace'))
  try:
   self.data=soften_edges(bytes(job.readAllStandardOutput()))
   fmt=QAudioFormat();fmt.setSampleRate(RATE);fmt.setChannelCount(2);fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
   self.sink=QAudioSink(fmt,self.w);self.sink.setBufferSize(RATE*4//8)
   self.out=self.sink.start()
   if self.out is None:raise RuntimeError('Аудиовыход недоступен')
   self.cursor=self.offset*4%len(self.data)
   self.feed();self.timer.start()
  except Exception as exc:return self.failed(job,str(exc))
  self.job=None;job.deleteLater()
 def feed(self):
  free=self.sink.bytesFree()//4*4
  if free:
   data=self.data;end=self.cursor+free
   buf=data[self.cursor:end]
   if end>len(data):
    extra=end-len(data);buf+=data*(extra//len(data))+data[:extra%len(data)]
   written=self.out.write(buf)
   if written<0:
    self.stop();self.w.status.setText('Ошибка аудиовыхода');return
   self.cursor=(self.cursor+written)%len(data)
  frame=(self.offset+self.sink.processedUSecs()*RATE//1000000)%(len(self.data)//4)
  self.ms=self.start_ms+round(1000*frame/RATE)
  if not self.timer.isActive() or time.monotonic()-self.last_draw>=.03:
   self.last_draw=time.monotonic();self.w.position(self.ms)

class Window(QMainWindow):
 def __init__(self):
  super().__init__();self.meta=None;self.arrays={};self.path=None;self.filename=None;self.dirty=False;self.task=None;self.offset=0;self.span=10
  self.setWindowTitle('ClipDip Audio Lab 0.2.1');self.resize(1250,830)
  root=QWidget();self.setCentralWidget(root);layout=QVBoxLayout(root);top=QHBoxLayout();layout.addLayout(top)
  self.actions=[]
  file=QPushButton('☰  Файл')
  menu=QMenu(file);file.setMenu(menu);top.addWidget(file)
  for title,key,fn in [('Добавить трек…','Ctrl+T',self.open_audio),('Открыть исследование…','Ctrl+O',self.open_study),('Сохранить','Ctrl+S',self.save),('Сохранить как…','Ctrl+Shift+S',lambda:self.save(True))]:
   action=menu.addAction(title);action.setShortcut(key);action.triggered.connect(fn);self.addAction(action);self.actions.append(action)
  self.status=QLabel('Файл → Добавить трек');top.addWidget(self.status,1)
  self.status.setMinimumWidth(80);self.status.setSizePolicy(self.status.sizePolicy().Policy.Ignored,self.status.sizePolicy().Policy.Preferred)
  settings=QPushButton('Настройки')
  panel=QMenu(settings);settings.setMenu(panel);top.addWidget(settings)
  panel.addSection('Модель ритма')
  self.options=[]
  self.model=QComboBox(self);self.model.hide()
  for i,name in enumerate(['Быстро · small0','Полная · final0','Сравнить обе модели']):
   self.model.addItem(name)
   opt=panel.addAction(name);opt.setCheckable(True);opt.setChecked(i==0)
   opt.triggered.connect(lambda checked=False,i=i:self.select_model(i))
   self.options.append(opt)
  panel.addSeparator()
  self.deep=panel.addAction('All-In-One · подробные секции (CPU)')
  self.deep.setCheckable(True)
  self.deep.toggled.connect(lambda on:self.status.setText('All-In-One '+('включён' if on else 'выключен')+' · '+('нажмите «Пересчитать»' if self.meta else 'добавьте трек')))
  self.actions.append(settings)
  self.recalc=QPushButton('Пересчитать')
  top.addWidget(self.recalc);self.actions.append(self.recalc);self.recalc.setEnabled(False)
  self.recalc.clicked.connect(self.recompute)
  self.progress=QProgressBar();self.progress.setTextVisible(False);self.progress.setFixedHeight(3);layout.addWidget(self.progress)
  controls=QHBoxLayout();layout.addLayout(controls)
  self.player=QMediaPlayer(self);self.sound=QAudioOutput(self);self.player.setAudioOutput(self.sound)
  self.play_button=QToolButton();self.play_button.setFixedSize(32,28);controls.addWidget(self.play_button)
  self.play_button.setToolTip('Воспроизведение / пауза · Пробел')
  self.play_button.setShortcut('Space');self.play_button.clicked.connect(self.play)
  self.player.playbackStateChanged.connect(self.play_icon);self.play_icon(self.player.playbackState())
  self.time=QLabel('0:00.00');self.time.setMinimumWidth(72);controls.addWidget(self.time)
  self.loop=QCheckBox('Повтор');controls.addWidget(self.loop)
  self.listen=QPushButton('Слушать участок');self.listen.clicked.connect(self.play_selection);controls.addWidget(self.listen)
  self.range_label=QLabel();controls.addWidget(self.range_label)
  self.clear_range=QToolButton();self.clear_range.setText('×');self.clear_range.setToolTip('Снять выделение');controls.addWidget(self.clear_range)
  self.clear_range.clicked.connect(lambda:self.set_range(0,0))
  self.selection_playing=False
  controls.addStretch()
  self.beats=QCheckBox('Удары и первые доли');self.beats.setChecked(True)
  self.plot=Plot(self,controls)
  self.lo=self.hi=0
  self.cycle=LoopOutput(self);self.loop.toggled.connect(self.toggle_loop)
  self.set_range(0,0)
  b=QPushButton('Весь трек');b.clicked.connect(self.fit);controls.addWidget(b)
  split=QSplitter(Qt.Orientation.Vertical);layout.addWidget(split,1);split.setChildrenCollapsible(False);self.split=split
  upper=QWidget();ul=QVBoxLayout(upper);ul.setContentsMargins(0,0,0,0);split.addWidget(upper)
  from review import Review
  self.review=Review(self);self.review.hide();self.preview_end=None
  row=QHBoxLayout();row.addWidget(self.plot,1);row.addWidget(self.review);ul.addLayout(row,1)
  self.events_button=QPushButton('События');self.events_button.setCheckable(True);self.events_button.toggled.connect(self.review.setVisible)
  controls.addWidget(self.events_button)
  self.scroll=QSlider(Qt.Orientation.Horizontal);ul.addWidget(self.scroll);self.scroll.setRange(0,10000);self.scroll.valueChanged.connect(self.scroll_to)
  self.summary=QLabel('Выделите участок мышью на любой дорожке');self.summary.setWordWrap(True);ul.addWidget(self.summary)
  self.journal=QPlainTextEdit();self.journal.setReadOnly(True);self.journal.setMinimumHeight(32)
  logpanel=QWidget();loglayout=QVBoxLayout(logpanel);loglayout.setContentsMargins(0,0,0,0)
  loglayout.addWidget(QLabel('ЖУРНАЛ   ↕   Потяни границу сверху для изменения высоты'));loglayout.addWidget(self.journal)
  split.addWidget(logpanel);split.setSizes([615,115])
  self.player.errorOccurred.connect(lambda *a:self.note(self.player.errorString()))
  self.beats.toggled.connect(self.plot.update);self.player.positionChanged.connect(self.position);self.player.errorOccurred.connect(lambda *a:self.status.setText(self.player.errorString()))
  self.setStyleSheet('QWidget{background:#1b232d;color:#e3edf6;font-family:Segoe UI;font-size:12px} QPushButton,QComboBox,QDoubleSpinBox{padding:5px;background:#2c3948;border:1px solid #45566b;border-radius:4px} QPlainTextEdit,QListWidget{background:#121a23;border:1px solid #344556} QProgressBar{max-height:12px} QProgressBar::chunk{background:#51bcac} QSplitter::handle{background:#496173;height:6px} QMenu{padding:5px;border:1px solid #46566b} QMenu::item{padding:7px 28px} QMenu::item:selected,QPushButton:hover,QToolButton:hover{background:#27514f} QToolButton{background:#334254;color:#70e1d0;font-weight:bold;border-radius:4px;padding:4px} QPushButton:disabled{color:#8691a0} QCheckBox{spacing:6px}')
 def confirm(self):
  if not self.dirty:return True
  c=QMessageBox.question(self,'Исследование','Сохранить изменения?',QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
  return self.save() if c==QMessageBox.StandardButton.Save else c==QMessageBox.StandardButton.Discard
 def run(self,fn,done):
  for b in self.actions:b.setEnabled(False)
  self.progress.setRange(0,100);self.progress.setValue(0);self.task=Task(fn);self.task.progress.connect(self.report);self.task.done.connect(done);self.task.error.connect(self.failed);self.task.finished.connect(self.idle);self.task.start()
 def idle(self):
  for b in self.actions:b.setEnabled(True)
  self.recalc.setEnabled(self.meta is not None)
 def select_model(self,index):
  self.model.setCurrentIndex(index)
  for i,opt in enumerate(self.options):opt.setChecked(i==index)
  self.pending()
 def pending(self):
  if self.meta:self.status.setText('Выбрано «'+self.model.currentText()+'». Нажмите «Пересчитать». На экране пока прежний результат.')
  else:self.status.setText('Выбрано «'+self.model.currentText()+'». Добавьте трек.')
 def recompute(self):
  if not self.meta:return
  deep=self.deep.isChecked()
  model=['small0','final0','both'][self.model.currentIndex()]
  self.note('Повторный анализ · '+model)
  self.status.setText('Пересчёт…')
  def completed(result):
   m,a=result
   for key in ['markers','loop','audio_name']:m[key]=self.meta[key]
   old=self.meta
   m['manual']=old.get('manual',[])
   for index,change in old.get('reviews',{}).items():
    original=old['events'][int(index)]
    if original in m['events']:m['reviews'][str(m['events'].index(original))]=change
    else:
     saved={**original,**change}
     saved['source']='Архив · '+original['source']
     m['manual'].append(saved)
   self.meta,self.arrays=m,a
   self.dirty=True;self.beats.setChecked(True);self.plot.layers['regions'].setChecked(True)
   self.show_results()
  self.run(lambda notify:research.analyze(self.path,notify,model,self.arrays,deep),completed)
 def note(self,text):self.journal.appendPlainText(time.strftime('%H:%M:%S')+'  '+text)
 def report(self,n,text):self.progress.setValue(n);self.status.setText(text);self.journal.appendPlainText(time.strftime('%H:%M:%S')+' '+text)
 def failed(self,text):self.journal.appendPlainText(text);self.status.setText('Ошибка обработки — см. журнал');QMessageBox.warning(self,'Ошибка',text[-1200:])
 def open_audio(self):
  if not self.confirm():return
  path,_=QFileDialog.getOpenFileName(self,'Аудиотрек','','Аудио (*.mp3 *.wav *.flac *.m4a *.ogg);;Все файлы (*)')
  if not path:return
  self.cycle.stop();self.player.stop();self.journal.clear()
  def completed(result):self.path=path;self.filename=None;self.meta,self.arrays=result;self.present();self.dirty=True
  deep=self.deep.isChecked()
  model=['small0','final0','both'][self.model.currentIndex()]
  self.note(f'Файл {path} · {Path(path).stat().st_size/1048576:.2f} МБ · {model}')
  self.run(lambda notify:research.analyze(path,notify,model,deep=deep),completed)
 def present(self):
  self.selection_playing=False;self.loop.setChecked(False)
  self.lo=self.hi=0
  self.player.setSource(QUrl.fromLocalFile(self.path))
  self.set_range(*self.meta['loop'],save=False);self.fit()
  self.show_results()
 def show_results(self):
  m=self.meta
  self.model.blockSignals(True)
  self.model.setCurrentIndex(2 if len(m.get('runs',[]))==2 else int('final0' in m['engine']))
  self.model.blockSignals(False)
  for i,opt in enumerate(self.options):opt.setChecked(i==self.model.currentIndex())
  self.preview_end=None
  self.deep.blockSignals(True);self.deep.setChecked(m.get('deep',False));self.deep.blockSignals(False)
  self.review.refresh()
  if 'events' not in m:self.note('Версия 0.1 · для полной разметки нажмите «Пересчитать»')
  self.events_button.setChecked(bool(m.get('events') or m.get('manual')))
  self.plot.rebuild()
  self.summary.setText(self.meta['audio_name']+'  ·  '+'   |   '.join('%s   %s BPM   ·   %d ударов / %d первых долей'%(r['engine'],round(r['bpm'],2) if r['bpm'] else '—',len(r['beats']),len(r['downbeats'])) for r in self.meta.get('runs',[self.meta])))
  self.note(self.summary.text())
  self.note('Длина %.2f с · %d Гц · %d полос · %d маркеров'%(self.meta['duration'],self.meta['sample_rate'],len(self.arrays['bands']),len(self.meta['markers'])))
  info='Событий структуры · '+str(len(m['regions'])) if m.get('regions') else ('Ямы и возвраты не найдены' if 'regions' in m else 'Для структуры нажмите «Пересчитать»')
  if m.get('deep'):info+=' · All-In-One: '+str(sum(e['source']=='All-In-One' for e in m.get('events',[])))
  self.note(info)
  self.status.setText('Готово · '+info+(' · Ошибка модели, см. журнал' if m.get('warnings') else ''));self.journal.appendPlainText(json.dumps({k:self.meta[k] for k in ['engine','versions','analysis_seconds','warnings']},ensure_ascii=False,indent=2))
 def open_study(self):
  if not self.confirm():return
  path,_=QFileDialog.getOpenFileName(self,'Исследование','','Audio Lab (*.audiolab)')
  if not path:return
  def completed(result):self.path,self.meta,self.arrays=result;self.filename=path;self.present();self.dirty=False;self.progress.setValue(100)
  self.cycle.stop();self.player.stop();self.journal.clear();self.note("Открываю без пересчёта "+path)
  self.run(lambda notify:research.load(path,HOME),completed)
 def save(self,as_new=False):
  if not self.meta:return False
  path=self.filename
  if not path or as_new:path,_=QFileDialog.getSaveFileName(self,'Сохранить исследование',str(Path.home()/'Documents'/(Path(self.meta['audio_name']).stem+'.audiolab')),'Audio Lab (*.audiolab)')
  if not path:return False
  try:self.note("Сохраняю "+path);research.save(path,self.path,self.meta,self.arrays);self.filename=path;self.dirty=False;self.status.setText('Сохранено: '+path);return True
  except Exception as e:QMessageBox.warning(self,'Сохранение',str(e));return False
 def play_icon(self,state):
  playing=state==QMediaPlayer.PlaybackState.PlayingState
  self.play_button.setText('Ⅱ' if playing else '▶')
 def playhead(self):
  return self.cycle.ms if self.cycle.active() else self.player.position()
 def seek(self,ms):
  self.preview_end=None
  if self.cycle.active():
   return self.cycle.start(ms/1000 if self.lo<=ms/1000<self.hi else self.lo)
  self.player.setPosition(ms)
 def toggle_loop(self,enabled):
  self.listen.setText('↻ Зациклить' if enabled else 'Слушать один раз')
  self.selection_playing=False
  if enabled and self.player.isPlaying():
   t=self.player.position()/1000
   self.cycle.start(t if self.lo<=t<self.hi else self.lo)
  elif not enabled and self.cycle.active():
   ms=self.cycle.ms;self.cycle.stop();self.player.setPosition(ms);self.player.play()
 def play(self):
  self.preview_end=None
  if self.cycle.active():
   ms=self.cycle.ms;self.cycle.stop();self.player.setPosition(ms);return
  if self.loop.isChecked():
   t=self.player.position()/1000
   self.cycle.start(t if self.lo<=t<self.hi else self.lo);return
  if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.player.pause()
  else:self.player.play()
 def play_selection(self):
  self.preview_end=None
  if self.hi<=self.lo:return
  if self.loop.isChecked():return self.cycle.start(self.lo)
  self.selection_playing=True
  self.player.setPosition(round(self.lo*1000));self.player.play()
 def position(self,ms):
  self.time.setText('%d:%05.2f'%(ms//60000,ms/1000%60));self.plot.update()
  if self.preview_end is not None and ms>=self.preview_end*1000 and self.player.isPlaying():
   self.preview_end=None;self.player.pause();return
  if not self.cycle.active() and self.hi>self.lo and ms>=round(self.hi*1000) and self.player.isPlaying():
   if self.selection_playing:self.selection_playing=False;self.player.pause()
 def set_range(self,lo,hi,save=True):
  self.preview_end=None
  fresh=self.hi<=self.lo
  restart=self.cycle.active()
  if restart:self.cycle.stop()
  self.lo,self.hi=sorted((lo,hi))
  active=self.hi>self.lo
  self.selection_playing=False
  if not active:self.loop.setChecked(False)
  elif restart:self.cycle.restart.start(160)
  elif fresh:self.loop.setChecked(True)
  self.listen.setText('↻ Зациклить' if self.loop.isChecked() else 'Слушать один раз')
  self.loop.setEnabled(active);self.listen.setEnabled(active);self.clear_range.setVisible(active)
  def stamp(t):return '%d:%05.2f'%(t//60,t%60)
  self.range_label.setText(f'{stamp(self.lo)} – {stamp(self.hi)}   ·   {self.hi-self.lo:.2f} с' if active else 'Выделите участок мышью')
  if save and self.meta:self.meta['loop']=[self.lo,self.hi];self.dirty=True
  self.plot.update()
 def fit(self):
  if self.meta:self.offset=0;self.span=self.meta['duration'];self.sync_scroll();self.plot.update()
 def sync_scroll(self):
  self.scroll.blockSignals(True);self.scroll.setValue(int(10000*self.offset/max(.001,self.meta['duration']-self.span)));self.scroll.blockSignals(False)
 def scroll_to(self,value):
  if self.meta:self.offset=value/10000*max(0,self.meta['duration']-self.span);self.plot.update()
 def closeEvent(self,e):
  if self.task and self.task.isRunning():QMessageBox.information(self,'Анализ','Дождитесь завершения анализа.');e.ignore();return
  if self.confirm():self.cycle.stop();e.accept()
  else:e.ignore()
if __name__=='__main__':
 import multiprocessing
 multiprocessing.freeze_support()
 if getattr(sys,'frozen',False):
  sys.stdout=sys.stdout or open(os.devnull,'w');sys.stderr=sys.stderr or sys.stdout
 app=QApplication(sys.argv);w=Window()
 if len(sys.argv)==4 and sys.argv[1]=='--check-loop':
  try:
   w.path=sys.argv[2];w.player.setSource(QUrl.fromLocalFile(w.path))
   def process(seconds):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
     app.processEvents();time.sleep(.005)
   process(.35)
   results=[]
   for mode in ('button','during'):
    w.set_range(0,0);w.set_range(.10,.35)
    if mode=='button':w.listen.click()
    else:
     w.loop.setChecked(False);w.player.setPosition(0);w.player.play();process(.1);w.loop.setChecked(True)
    process(1.7)
    assert w.cycle.sink is not None,w.status.text()
    frames=len(w.cycle.data)//4
    played=w.cycle.sink.processedUSecs()*RATE/1e6
    assert frames==12000 and played>frames*3 and w.cycle.timer.isActive()
    results.append([mode,played/frames])
    w.play();process(.1)
   Path(sys.argv[3]).write_text(json.dumps(results))
  except Exception:Path(sys.argv[3]).write_text(traceback.format_exc(),encoding='utf8');sys.exit(1)
 elif len(sys.argv)==4 and sys.argv[1]=='--check':
  try:
   w.path=sys.argv[2];w.meta,w.arrays=research.analyze(w.path,model='both',deep=True);w.present();w.grab()
   Path(sys.argv[3]).write_text(json.dumps(w.meta,ensure_ascii=False),encoding='utf8')
  except Exception:Path(sys.argv[3]).write_text(traceback.format_exc(),encoding='utf8');sys.exit(1)
 else:w.show();sys.exit(app.exec())
