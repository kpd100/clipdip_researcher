import sys,os,time,json,traceback
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt,QThread,Signal,QUrl,QRectF
from PySide6.QtGui import QPainter,QColor,QImage,QAction,QKeySequence
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QFileDialog,QProgressBar,QPlainTextEdit,QSplitter,QComboBox,QSlider,QDoubleSpinBox,QCheckBox,QListWidget,QInputDialog,QMessageBox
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
class Window(QMainWindow):
 def __init__(self):
  super().__init__();self.meta=None;self.arrays={};self.path=None;self.filename=None;self.dirty=False;self.task=None;self.offset=0;self.span=10
  self.setWindowTitle('ClipDip Audio Lab 0.1.6');self.resize(1250,830)
  root=QWidget();self.setCentralWidget(root);layout=QVBoxLayout(root);top=QHBoxLayout();layout.addLayout(top)
  self.actions=[]
  for text,fn in [('+ Трек',self.open_audio),('Открыть исследование',self.open_study),('Сохранить',self.save),('Сохранить как',lambda:self.save(True))]:
   b=QPushButton(text);b.clicked.connect(fn);top.addWidget(b);self.actions.append(b)
  top.addStretch()
  self.model=QComboBox();self.model.addItems(['Быстро · small0','Полная · final0','Сравнить обе модели']);top.addWidget(self.model);self.actions.append(self.model)
  self.recalc=QPushButton('Пересчитать ритм и структуру')
  top.addWidget(self.recalc);self.actions.append(self.recalc);self.recalc.setEnabled(False)
  self.recalc.clicked.connect(self.recompute);self.model.currentIndexChanged.connect(self.pending)
  self.status=QLabel('Откройте композицию');layout.addWidget(self.status);self.progress=QProgressBar();layout.addWidget(self.progress)
  controls=QHBoxLayout();layout.addLayout(controls)
  self.player=QMediaPlayer(self);self.sound=QAudioOutput(self);self.player.setAudioOutput(self.sound)
  b=QPushButton('▶ / Пауза');b.clicked.connect(self.play);controls.addWidget(b)
  self.time=QLabel('0:00');controls.addWidget(self.time)
  self.plot=Plot(self,controls)
  self.beats=QCheckBox('Удары и первые доли');self.beats.setChecked(True);controls.addWidget(self.beats)
  b=QPushButton('Весь трек');b.clicked.connect(self.fit);controls.addWidget(b)
  split=QSplitter(Qt.Orientation.Vertical);layout.addWidget(split,1);split.setChildrenCollapsible(False);self.split=split;split.addWidget(self.plot)
  lower=QWidget();ll=QVBoxLayout(lower);split.addWidget(lower);split.setSizes([460,220])
  self.scroll=QSlider(Qt.Orientation.Horizontal);ll.addWidget(self.scroll);self.scroll.setRange(0,10000);self.scroll.valueChanged.connect(self.scroll_to)
  row=QHBoxLayout();ll.addLayout(row);self.begin=QDoubleSpinBox();self.end=QDoubleSpinBox()
  for label,widget in [('От',self.begin),('До',self.end)]:row.addWidget(QLabel(label));widget.setDecimals(2);widget.setSuffix(' с');row.addWidget(widget);widget.valueChanged.connect(self.change_loop)
  self.loop=QCheckBox('Повтор участка');row.addWidget(self.loop);b=QPushButton('Слушать участок');b.clicked.connect(self.play_selection);row.addWidget(b)
  b=QPushButton('+ Маркер');b.clicked.connect(self.marker);row.addWidget(b);b=QPushButton('Удалить маркер');b.clicked.connect(self.remove_marker);row.addWidget(b)
  self.markers=QListWidget();self.markers.itemDoubleClicked.connect(lambda item:self.player.setPosition(int(item.data(Qt.ItemDataRole.UserRole)*1000)));ll.addWidget(self.markers)
  self.summary=QLabel('Измерения и музыкальный ритм. Настроение и структура появятся в следующих версиях.');self.summary.setWordWrap(True);ll.addWidget(self.summary);self.markers.setMinimumHeight(34)
  self.journal=QPlainTextEdit();self.journal.setReadOnly(True);self.journal.setMinimumHeight(32)
  logpanel=QWidget();loglayout=QVBoxLayout(logpanel);loglayout.setContentsMargins(0,0,0,0)
  loglayout.addWidget(QLabel('ЖУРНАЛ   ↕   Потяни границу сверху для изменения высоты'));loglayout.addWidget(self.journal)
  split.addWidget(logpanel);split.setSizes([480,155,100])
  self.player.errorOccurred.connect(lambda *a:self.note(self.player.errorString()))
  self.beats.toggled.connect(self.plot.update);self.player.positionChanged.connect(self.position);self.player.errorOccurred.connect(lambda *a:self.status.setText(self.player.errorString()))
  self.setStyleSheet('QWidget{background:#1b232d;color:#e3edf6;font-family:Segoe UI;font-size:12px} QPushButton,QComboBox,QDoubleSpinBox{padding:5px;background:#2c3948;border:1px solid #45566b;border-radius:4px} QPlainTextEdit,QListWidget{background:#121a23;border:1px solid #344556} QProgressBar{max-height:12px} QProgressBar::chunk{background:#51bcac} QSplitter::handle{background:#496173;height:7px}')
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
 def pending(self):
  if self.meta:self.status.setText('Выбрано «'+self.model.currentText()+'». Нажмите «Пересчитать ритм и структуру». На экране пока прежний результат.')
  else:self.status.setText('Выбрано «'+self.model.currentText()+'». Добавьте трек.')
 def recompute(self):
  if not self.meta:return
  model=['small0','final0','both'][self.model.currentIndex()]
  self.note('Повторный анализ · '+model)
  self.status.setText('Пересчёт…')
  def completed(result):
   m,a=result
   for key in ['markers','loop','audio_name']:m[key]=self.meta[key]
   self.meta,self.arrays=m,a
   self.dirty=True;self.beats.setChecked(True);self.plot.layers['regions'].setChecked(True)
   self.show_results()
  self.run(lambda notify:research.analyze(self.path,notify,model,self.arrays),completed)
 def note(self,text):self.journal.appendPlainText(time.strftime('%H:%M:%S')+'  '+text)
 def report(self,n,text):self.progress.setValue(n);self.status.setText(text);self.journal.appendPlainText(time.strftime('%H:%M:%S')+' '+text)
 def failed(self,text):self.journal.appendPlainText(text);self.status.setText('Ошибка обработки — см. журнал');QMessageBox.warning(self,'Ошибка',text[-1200:])
 def open_audio(self):
  if not self.confirm():return
  path,_=QFileDialog.getOpenFileName(self,'Аудиотрек','','Аудио (*.mp3 *.wav *.flac *.m4a *.ogg);;Все файлы (*)')
  if not path:return
  self.player.stop();self.journal.clear()
  def completed(result):self.path=path;self.filename=None;self.meta,self.arrays=result;self.present();self.dirty=True
  model=['small0','final0','both'][self.model.currentIndex()]
  self.note(f'Файл {path} · {Path(path).stat().st_size/1048576:.2f} МБ · {model}')
  self.run(lambda notify:research.analyze(path,notify,model),completed)
 def present(self):
  self.player.setSource(QUrl.fromLocalFile(self.path));self.begin.blockSignals(True);self.end.blockSignals(True);self.begin.setRange(0,self.meta['duration']);self.end.setRange(0,self.meta['duration']);self.begin.setValue(self.meta['loop'][0]);self.end.setValue(self.meta['loop'][1]);self.begin.blockSignals(False);self.end.blockSignals(False);self.fit();self.refresh_markers()
  self.show_results()
 def show_results(self):
  m=self.meta
  self.model.blockSignals(True)
  self.model.setCurrentIndex(2 if len(m.get('runs',[]))==2 else int('final0' in m['engine']))
  self.model.blockSignals(False)
  self.plot.rebuild()
  self.summary.setText(self.meta['audio_name']+'  ·  '+'   |   '.join('%s   %s BPM   ·   %d ударов / %d первых долей'%(r['engine'],round(r['bpm'],2) if r['bpm'] else '—',len(r['beats']),len(r['downbeats'])) for r in self.meta.get('runs',[self.meta])))
  self.note(self.summary.text())
  self.note('Длина %.2f с · %d Гц · %d полос · %d маркеров'%(self.meta['duration'],self.meta['sample_rate'],len(self.arrays['bands']),len(self.meta['markers'])))
  info='Событий структуры · '+str(len(m['regions'])) if m.get('regions') else ('Ямы и возвраты не найдены' if 'regions' in m else 'Для структуры нажмите «Пересчитать ритм и структуру»')
  self.note(info)
  self.status.setText('Готово · '+info+(' · Ошибка модели, см. журнал' if m.get('warnings') else ''));self.journal.appendPlainText(json.dumps({k:self.meta[k] for k in ['engine','versions','analysis_seconds','warnings']},ensure_ascii=False,indent=2))
 def open_study(self):
  if not self.confirm():return
  path,_=QFileDialog.getOpenFileName(self,'Исследование','','Audio Lab (*.audiolab)')
  if not path:return
  def completed(result):self.path,self.meta,self.arrays=result;self.filename=path;self.present();self.dirty=False;self.progress.setValue(100)
  self.player.stop();self.journal.clear();self.note("Открываю без пересчёта "+path)
  self.run(lambda notify:research.load(path,HOME),completed)
 def save(self,as_new=False):
  if not self.meta:return False
  path=self.filename
  if not path or as_new:path,_=QFileDialog.getSaveFileName(self,'Сохранить исследование',str(Path.home()/'Documents'/(Path(self.meta['audio_name']).stem+'.audiolab')),'Audio Lab (*.audiolab)')
  if not path:return False
  try:self.note("Сохраняю "+path);research.save(path,self.path,self.meta,self.arrays);self.filename=path;self.dirty=False;self.status.setText('Сохранено: '+path);return True
  except Exception as e:QMessageBox.warning(self,'Сохранение',str(e));return False
 def play(self):
  if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.player.pause()
  else:self.player.play()
 def play_selection(self):
  if self.end.value()<=self.begin.value():self.status.setText('Конец участка должен быть позже начала');return
  self.player.setPosition(int(self.begin.value()*1000));self.player.play()
 def position(self,ms):
  self.time.setText('%d:%05.2f'%(ms//60000,ms/1000%60));self.plot.update()
  if self.loop.isChecked() and self.end.value()>self.begin.value() and ms>=self.end.value()*1000:self.player.setPosition(int(self.begin.value()*1000));self.player.play()
 def change_loop(self):
  if self.meta:self.meta['loop']=[self.begin.value(),self.end.value()];self.dirty=True
  self.plot.update()
 def fit(self):
  if self.meta:self.offset=0;self.span=self.meta['duration'];self.sync_scroll();self.plot.update()
 def sync_scroll(self):
  self.scroll.blockSignals(True);self.scroll.setValue(int(10000*self.offset/max(.001,self.meta['duration']-self.span)));self.scroll.blockSignals(False)
 def scroll_to(self,value):
  if self.meta:self.offset=value/10000*max(0,self.meta['duration']-self.span);self.plot.update()
 def marker(self):
  if not self.meta:return
  stamp=self.player.position()/1000
  text,ok=QInputDialog.getText(self,'Маркер','Комментарий к текущему моменту:')
  if ok:self.note(f"Маркер {stamp:.2f} с · {text}");self.meta['markers'].append(dict(time=stamp,text=text or 'Маркер'));self.meta['markers'].sort(key=lambda m:m['time']);self.dirty=True;self.refresh_markers()
 def refresh_markers(self):
  self.markers.clear()
  for m in self.meta['markers']:
   self.markers.addItem('%.2f с · %s'%(m['time'],m['text']));self.markers.item(self.markers.count()-1).setData(Qt.ItemDataRole.UserRole,m['time'])
  self.plot.update()
 def remove_marker(self):
  index=self.markers.currentRow()
  if self.meta and index>=0:self.meta['markers'].pop(index);self.dirty=True;self.refresh_markers()
 def closeEvent(self,e):
  if self.task and self.task.isRunning():QMessageBox.information(self,'Анализ','Дождитесь завершения анализа.');e.ignore();return
  if self.confirm():e.accept()
  else:e.ignore()
if __name__=='__main__':
 import multiprocessing
 multiprocessing.freeze_support()
 if getattr(sys,'frozen',False):
  sys.stdout=sys.stdout or open(os.devnull,'w');sys.stderr=sys.stderr or sys.stdout
 app=QApplication(sys.argv);w=Window()
 if len(sys.argv)==4 and sys.argv[1]=='--check':
  try:
   w.path=sys.argv[2];w.meta,w.arrays=research.analyze(w.path,model='both');w.present();w.grab()
   Path(sys.argv[3]).write_text(json.dumps(w.meta,ensure_ascii=False),encoding='utf8')
  except Exception:Path(sys.argv[3]).write_text(traceback.format_exc(),encoding='utf8');sys.exit(1)
 else:w.show();sys.exit(app.exec())
