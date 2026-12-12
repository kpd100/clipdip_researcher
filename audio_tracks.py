import numpy as np
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QColor,QPainter,QImage
from PySide6.QtWidgets import QWidget,QMenu,QPushButton,QWidgetAction,QCheckBox,QGridLayout,QLabel
from diagnostics import BANDS
from structure import COLORS,reviewed

LANE_NAMES={'Audio Lab':'Динамика','All-In-One':'Секции','librosa':'Повторы','Вручную':'Мои области'}

class Plot(QWidget):
 def __init__(self,w,controls):
  super().__init__()
  self.w=w
  self.setMinimumHeight(190)
  self.setToolTip('Щелчок — перемотка • Протянуть мышью — выделить • Колесо — масштаб')
  self.setMouseTracking(True);self.anchor=None
  menu=QMenu(self)
  self.button=QPushButton('Дорожки');controls.addWidget(self.button);self.button.setMenu(menu)
  panel=QWidget();panel.setMinimumWidth(310);grid=QGridLayout(panel);grid.setHorizontalSpacing(28);grid.setVerticalSpacing(12)
  grid.addWidget(QLabel('ОСНОВНЫЕ'),0,0);grid.addWidget(QLabel('ЧАСТОТЫ'),0,1)
  grid.addWidget(w.beats,9,0,1,2)
  holder=QWidgetAction(menu);holder.setDefaultWidget(panel);menu.addAction(holder)
  self.layers={}
  for key,title in [('wave','Волна'),('spectrum','Спектр'),('rms','RMS'),('bass','Бас'),('percussion','Ударные'),('harmony','Гармония'),('brightness','Яркость'),('regions','Структура ≈')]+[(i,f'{lo}–{hi} Гц') for i,(lo,hi) in enumerate(zip(BANDS,BANDS[1:]))]:
   action=QCheckBox(title)
   grid.addWidget(action,key+1 if isinstance(key,int) else len(self.layers)+1,int(isinstance(key,int)))
   action.setChecked(key!='rms' and isinstance(key,str));action.toggled.connect(self.refresh)
   self.layers[key]=action
  self.refresh()
 def refresh(self):
  self.button.setText('Дорожки · %d'%sum(a.isChecked() and a.isEnabled() for a in self.layers.values()))
  self.update()
 def rebuild(self):
  a=self.w.arrays
  db=a['spectrum'];v=np.clip((db+80)/80,0,1)
  rgb=np.stack([255*np.clip(v*2-.5,0,1),220*v**2,180*np.sin(v*np.pi/2)],axis=-1).astype('uint8')[::-1].copy()
  h,width,_=rgb.shape
  self.activity=None
  if 'percussion' in a:
   energy=.5*a['percussion']+.5*np.maximum(*a['bands'][:2])
   base=np.percentile(energy,90)
   self.activity=np.clip((energy-base+32)/32,0,1) if base>-75 else np.zeros_like(energy)
  self.image=QImage(rgb.data,width,h,width*3,QImage.Format.Format_RGB888).copy()
  for k,act in self.layers.items():
   if isinstance(k,int):
    old=len(a['bands'])==3
    act.setEnabled(k<len(a['bands']))
    if act.isEnabled():act.setText(['20–250 Гц','250–2000 Гц','2–11 кГц'][k] if old else f'{BANDS[k]}–{BANDS[k+1]} Гц')
   else:act.setEnabled(k in a or k=='bass' or k=='regions')
  self.refresh()
 def fraction(self,e):return max(0,min(1,(e.position().x()-113)/max(1,self.width()-125)))
 def paintEvent(self,e):
  self.boxes=[]
  p=QPainter(self);w=self.w;p.fillRect(self.rect(),QColor('#101820'));p.setPen(QColor('#b2c4d2'))
  if not w.meta:
   p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'Откройте трек или сохранённое исследование');return
  a=w.arrays;m=w.meta;duration=m['duration'];width=max(1,self.width()-125);x=lambda t:int(113+(t-w.offset)*width/w.span)
  for t in np.linspace(w.offset,w.offset+w.span,8):
   p.drawText(x(t)-29,16,'%d:%05.2f'%(t//60,t%60))
  y=22
  if w.beats.isChecked():
   for run in m.get('runs',[m]):
    p.setPen(QColor('#b9c9d6'));p.drawText(8,y+13,run['engine'].split()[-1])
    for key,c,h in [('beats','#647c92',6),('downbeats','#ffd180',14)]:
     p.setPen(QColor(c))
     for t in run[key]:
      if w.offset<=t<=w.offset+w.span:p.drawLine(x(t),y+15-h,x(t),y+15)
    y+=18
  visible=[k for k,v in self.layers.items() if v.isEnabled() and v.isChecked()]
  if not visible:p.drawText(120,y+30,'Выберите графики в меню «Дорожки»');return
  rows=m.get('events',[]) if w.review.original.isChecked() else reviewed(m)
  lanes=list(dict.fromkeys(r['source'] for r in rows if r.get('status')!='Отклонено'))
  lanes.sort(key=lambda name:list(LANE_NAMES).index(name) if name in LANE_NAMES else len(LANE_NAMES))
  multi=max(1,len(lanes)) if 'regions' in visible else 1
  height=(self.height()-y-6)/(len(visible)+int('spectrum' in visible)+multi-1)
  for k in visible:
   h=height*(2 if k=='spectrum' else multi if k=='regions' else 1);p.setPen(QColor('#b9c9d6'))
   if k!='regions' or not lanes:p.drawText(7,int(y+h/2+4),self.layers[k].text())
   p.fillRect(QRectF(113,y,width,h-2),QColor('#192531'))
   if k=='spectrum':
    p.drawImage(QRectF(113,y,width,h-2),self.image,QRectF(w.offset/duration*self.image.width(),0,w.span/duration*self.image.width(),self.image.height()))
   elif k=='regions':
    if self.activity is not None:
     idx=np.clip((np.linspace(w.offset,w.offset+w.span,width)*len(self.activity)/duration).astype(int),0,len(self.activity)-1)
     for col,v in enumerate(self.activity[idx]):
      p.setPen(QColor(27,int(50+65*v),int(69+55*v)))
      p.drawLine(113+col,int(y),113+col,int(y+h-3))
    for index,source in enumerate(lanes):
     top=y+index*height
     title=LANE_NAMES.get(source,source)
     if source.startswith('Архив · '):title='Архив · '+LANE_NAMES.get(source[8:],source[8:])
     p.setPen(QColor('#101820'));p.drawLine(0,int(top),self.width(),int(top))
     p.setPen(QColor('#e3edf6'))
     title=p.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,102)
     p.drawText(7,int(top+height/2+(0 if height>=34 else 4)),title)
     if height>=34 and source in ('Audio Lab','All-In-One','librosa'):
      p.setPen(QColor('#90aabd'));p.drawText(7,int(top+height/2+14),source)
    p.setPen(QColor('#e3edf6'))
    if 'events' not in m:
     p.drawText(120,int(y+h/2),'Для разметки 0.2 нажмите «Пересчитать»')
    elif not lanes:p.drawText(120,int(y+h/2),'Нет активных событий')
    for idx,r in enumerate(rows):
     if r.get('status')=='Отклонено':continue
     left=max(113,x(r['start']));right=min(113+width,x(r['end']))
     if left>=right:continue
     top=y+height*lanes.index(r['source'])
     rect=QRectF(left,top,right-left,max(1,height-2))
     self.boxes.append((rect,idx))
     p.fillRect(rect,QColor(COLORS.get(r['kind'],'#32546a')))
     p.setPen(QColor('#ffffff'))
     if w.review.list.currentRow()==idx:p.drawRect(rect)
     if right-left>32:p.drawText(rect.adjusted(3,0,0,0),Qt.AlignmentFlag.AlignVCenter,r['kind'])
   else:
    curve=a['bands'][k] if isinstance(k,int) else a['bands'][1 if len(a['bands'])==7 else 0] if k=='bass' else a[k]
    idx=np.clip((np.linspace(w.offset,w.offset+w.span,width+1)*len(curve)/duration).astype(int),0,len(curve)-1)
    values=curve[idx[:-1]]
    if k=='wave':
     values=np.maximum.reduceat(curve,idx[:-1]) if idx[-1]==len(curve)-1 else np.maximum.reduceat(curve,idx)[:-1]
    elif k=='brightness':values=values/6000
    else:values=(values+80)/80
    p.setPen(QColor({'percussion':'#ffb872','harmony':'#ad9bf7','brightness':'#ede18d','bass':'#6aaaf1'}.get(k,'#4fcbb9')))
    prev=None
    for i,v in enumerate(np.clip(values,0,1)):
     xx=113+i;yy=int(y+(h-3)*(1-v))
     if k=='wave':
      mid=y+h/2;p.drawLine(xx,int(mid-v*h*.47),xx,int(mid+v*h*.47))
     elif prev is not None:p.drawLine(xx-1,prev,xx,yy)
     prev=yy
   y+=h
  left=max(113,x(w.lo));right=min(113+width,x(w.hi))
  if right>left:p.fillRect(left,22,right-left,self.height()-22,QColor(100,185,235,54))
  if w.hi>w.lo:
   for bound in [x(w.lo),x(w.hi)]:
    if 113<=bound<=113+width:
     p.fillRect(bound-1,21,2,self.height()-21,QColor('#63dcca'))
     p.fillRect(bound-4,20,8,11,QColor('#63dcca'))
  for mark in m['markers']:
   xx=x(mark['time'])
   if 113<=xx<=113+width:p.setPen(QColor('#ff9f70'));p.drawLine(xx,21,xx,self.height());p.drawText(xx+3,36,mark['text'][:25])
  xx=x(w.playhead()/1000)
  if 113<=xx<=113+width:p.setPen(QColor('white'));p.drawLine(xx,20,xx,self.height())
 def hit(self,e):
  w=self.w
  if w.hi<=w.lo:return None
  t=w.offset+self.fraction(e)*w.span
  if min(abs(t-w.lo),abs(t-w.hi))*(self.width()-125)/w.span>5:return None
  return w.hi if abs(t-w.lo)<abs(t-w.hi) else w.lo
 def mousePressEvent(self,e):
  w=self.w
  if not w.meta or e.position().x()<113 or e.button()!=Qt.MouseButton.LeftButton:return
  if self.hit(e) is None:
   for rect,index in reversed(self.boxes):
    if rect.contains(e.position()):
     w.events_button.setChecked(True);w.review.list.setCurrentRow(index);return
  self.press=e.position().x();self.dragging=False
  self.anchor=self.hit(e)
  if self.anchor is None:self.anchor=w.offset+self.fraction(e)*w.span
 def mouseMoveEvent(self,e):
  w=self.w
  if self.anchor is None:
   self.setCursor(Qt.CursorShape.SizeHorCursor if self.hit(e)!=None else Qt.CursorShape.CrossCursor)
   return
  if abs(e.position().x()-self.press)>=3:self.dragging=True
  if self.dragging:w.set_range(self.anchor,w.offset+self.fraction(e)*w.span)
 def mouseReleaseEvent(self,e):
  if self.anchor is None:return
  w=self.w
  self.mouseMoveEvent(e)
  if not self.dragging:
   w.selection_playing=False
   w.seek(round((w.offset+self.fraction(e)*w.span)*1000))
  self.anchor=None
 def wheelEvent(self,e):
  w=self.w
  if not w.meta:return
  ratio=self.fraction(e);anchor=w.offset+ratio*w.span
  w.span=min(w.meta['duration'],max(.5,w.span*(.8 if e.angleDelta().y()>0 else 1.25)))
  w.offset=max(0,min(w.meta['duration']-w.span,anchor-ratio*w.span));w.sync_scroll();self.update()
