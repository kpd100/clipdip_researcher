from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QListWidget
from structure import COLORS,reviewed,event

class Review(QWidget):
 def __init__(self,w):
  super().__init__();self.w=w;self.setFixedWidth(285)
  layout=QVBoxLayout(self);layout.setContentsMargins(8,0,0,0)
  self.title=QLabel('Структура');layout.addWidget(self.title)
  self.list=QListWidget();layout.addWidget(self.list,1)
  self.list.currentRowChanged.connect(self.pick)
  self.card=QLabel('Выберите событие');self.card.setWordWrap(True);layout.addWidget(self.card)
  self.original=QPushButton('Показать исходную разметку');self.original.setCheckable(True)
  self.original.toggled.connect(w.plot.update);layout.addWidget(self.original)
  self.kind=QComboBox();self.kind.addItems(COLORS);layout.addWidget(self.kind)
  def buttons(items):
   row=QHBoxLayout();layout.addLayout(row)
   for label,fn in items:
    b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b)
  buttons([('▶ Вход',lambda:self.listen(False)),('▶ Выход',lambda:self.listen(True))])
  buttons([('Принять',lambda:self.edit('Принято')),('Отклонить',lambda:self.edit('Отклонено')),('Сброс',self.reset)])
  buttons([('Изменить по выделению',lambda:self.edit('Исправлено')),('+ Область',self.add)])
 def refresh(self,index=-1):
  m=self.w.meta
  self.rows=reviewed(m)
  self.list.blockSignals(True);self.list.clear()
  for i,r in enumerate(self.rows):
   t=r['start'];status=r.get('status','')
   self.list.addItem(f'{int(t//60):02}:{t%60:04.1f}   {r["kind"]}  ·  {status or r["source"]}')
  self.list.setCurrentRow(index);self.list.blockSignals(False)
  self.title.setText(f'События · {len(self.rows)}   /   проверено {len(m.get("reviews",{}))}')
  self.card.setText('Выберите событие или выделите участок на графике')
  if index>=0:self.describe(index)
  self.w.plot.update()
 def describe(self,i):
  r=self.rows[i];self.kind.setCurrentText(r['kind'])
  base=self.w.meta.get('events',[])
  original=(f"\nИсходно · {base[i]['kind']} {base[i]['start']:.2f}–{base[i]['end']:.2f}" if i<len(base) and r.get('status') else '')
  self.card.setText(f'{r["start"]:.2f} – {r["end"]:.2f} с   ·   {r["source"]}\n{r["reason"]}'+original)
 def pick(self,i):
  if i<0:return
  self.describe(i);r=self.rows[i];w=self.w
  w.set_range(r['start'],r['end'],save=False)
  if r['start']<w.offset or r['end']>w.offset+w.span:
   w.span=min(w.meta['duration'],max(w.span,r['end']-r['start']+4))
   w.offset=max(0,min(w.meta['duration']-w.span,r['start']-2));w.sync_scroll()
 def listen(self,end):
  i=self.list.currentRow()
  if i<0:return
  w=self.w;t=self.rows[i]['end' if end else 'start']
  w.cycle.stop();w.loop.setChecked(False)
  w.preview_end=min(w.meta['duration'],t+2)
  w.selection_playing=False;w.player.setPosition(round(max(0,t-2)*1000));w.player.play()
 def changed(self,index,action):
  w=self.w;w.dirty=True;w.note(action);self.original.setChecked(False);self.refresh(index)
 def add(self):
  w=self.w
  if not w.meta or w.hi<=w.lo:w.status.setText('Сначала выделите участок на графике');return
  w.meta.setdefault('manual',[]).append(event(w.lo,w.hi,self.kind.currentText(),'Ручная разметка','Вручную'))
  self.changed(len(self.rows),'Добавлена область · '+self.kind.currentText())
 def edit(self,status):
  i=self.list.currentRow();w=self.w
  if i<0:return
  m=w.meta;count=len(m.get('events',[]))
  change=dict(status=status)
  if status=='Исправлено':
   if w.hi<=w.lo:return
   change.update(start=w.lo,end=w.hi,kind=self.kind.currentText())
  if i<count:m.setdefault('reviews',{}).setdefault(str(i),{}).update(change)
  else:m['manual'][i-count].update(change)
  self.changed(i,status+' · '+self.rows[i]['kind'])
 def reset(self):
  i=self.list.currentRow()
  if i<0:return
  m=self.w.meta;n=len(m.get('events',[]))
  if i<n:m.setdefault('reviews',{}).pop(str(i),None)
  else:m['manual'].pop(i-n);i=-1
  self.changed(i,'Сброс правки')
