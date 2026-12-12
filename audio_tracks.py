import numpy as np
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QColor,QPainter,QImage
from PySide6.QtWidgets import QWidget,QMenu,QPushButton
from diagnostics import BANDS

class Plot(QWidget):
 def __init__(self,w,controls):
  super().__init__()
  self.w=w
  self.setMinimumHeight(190)
  self.setToolTip('Колесо — масштаб • Shift / Ctrl + щелчок — начало / конец участка')
  menu=QMenu(self)
  b=QPushButton('Дорожки ▾');controls.addWidget(b);b.setMenu(menu)
  self.layers={}
  for key,title in [('wave','Волна'),('spectrum','Спектр'),('rms','RMS'),('bass','Бас'),('percussion','Ударные'),('harmony','Гармония'),('brightness','Яркость'),('regions','Структура ≈')]+[(i,f'{lo}–{hi} Гц') for i,(lo,hi) in enumerate(zip(BANDS,BANDS[1:]))]:
   action=menu.addAction(title);action.setCheckable(True);action.setChecked(key!='rms' and isinstance(key,str));action.toggled.connect(self.update)
   self.layers[key]=action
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
  self.update()
 def fraction(self,e):return max(0,min(1,(e.position().x()-113)/max(1,self.width()-125)))
 def paintEvent(self,e):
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
  height=(self.height()-y-6)/(len(visible)+int('spectrum' in visible))
  for k in visible:
   h=height*(2 if k=='spectrum' else 1);p.setPen(QColor('#b9c9d6'));p.drawText(7,int(y+h/2+4),self.layers[k].text())
   p.fillRect(QRectF(113,y,width,h-2),QColor('#192531'))
   if k=='spectrum':
    p.drawImage(QRectF(113,y,width,h-2),self.image,QRectF(w.offset/duration*self.image.width(),0,w.span/duration*self.image.width(),self.image.height()))
   elif k=='regions':
    if self.activity is not None:
     idx=np.clip((np.linspace(w.offset,w.offset+w.span,width)*len(self.activity)/duration).astype(int),0,len(self.activity)-1)
     for col,v in enumerate(self.activity[idx]):
      p.setPen(QColor(27,int(50+65*v),int(69+55*v)))
      p.drawLine(113+col,int(y),113+col,int(y+h-3))
    events=[r for r in m.get('regions',[]) if r[1]>w.offset and r[0]<w.offset+w.span]
    if not events:
     label='Нет событий в этом масштабе' if m.get('regions') else 'Бас и ударные · светлее = активнее · явных ям не найдено'
     if 'regions' not in m:label='Старое исследование · нажмите «Пересчитать ритм и структуру»'
     p.setPen(QColor('#ffffff'));p.drawText(120,int(y+h/2+4),label)
    p.setPen(QColor('#ffffff'))
    for start,end,kind in events:
     left=max(113,x(start));right=min(113+width,x(end))
     if left>=right:continue
     p.fillRect(QRectF(left,y,right-left,h-2),QColor({'Яма':'#365886','Рост':'#84613e','Возврат':'#27766c'}[kind]))
     if right-left>60:p.drawText(left+3,int(y+h/2+4),kind)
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
  left=max(113,x(w.begin.value()));right=min(113+width,x(w.end.value()))
  if right>left:p.fillRect(left,22,right-left,self.height()-22,QColor(100,185,235,32))
  for mark in m['markers']:
   xx=x(mark['time'])
   if 113<=xx<=113+width:p.setPen(QColor('#ff9f70'));p.drawLine(xx,21,xx,self.height());p.drawText(xx+3,36,mark['text'][:25])
  xx=x(w.player.position()/1000)
  if 113<=xx<=113+width:p.setPen(QColor('white'));p.drawLine(xx,20,xx,self.height())
 def mousePressEvent(self,e):
  w=self.w
  if not w.meta or e.position().x()<113:return
  t=w.offset+self.fraction(e)*w.span
  if e.modifiers()&Qt.KeyboardModifier.ShiftModifier:w.begin.setValue(t)
  elif e.modifiers()&Qt.KeyboardModifier.ControlModifier:w.end.setValue(t)
  else:w.player.setPosition(round(t*1000))
 def wheelEvent(self,e):
  w=self.w
  if not w.meta:return
  ratio=self.fraction(e);anchor=w.offset+ratio*w.span
  w.span=min(w.meta['duration'],max(.5,w.span*(.8 if e.angleDelta().y()>0 else 1.25)))
  w.offset=max(0,min(w.meta['duration']-w.span,anchor-ratio*w.span));w.sync_scroll();self.update()
