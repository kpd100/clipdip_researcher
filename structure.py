import numpy as np
from scipy.ndimage import uniform_filter1d

COLORS={'Интро':'#336582','Грув':'#256858','Яма':'#344e9b','Рост':'#a35920','Дроп':'#ac3d47','Пик':'#844da0','Аутро':'#505b68','Повтор':'#366b79','Куплет':'#387458','Припев':'#844da0','Бридж':'#885632','Соло':'#785a99','Инструментал':'#356974','Секция':'#495b6e'}

def event(start,end,kind,reason,source='Audio Lab'):
 return dict(start=round(float(start),4),end=round(float(end),4),kind=kind,reason=reason,source=source)

def detect(a,duration,run):
 # Work on energy, then convert back to dB. Use beat-sized context.
 n=len(a['rms']);rate=n/duration
 beat=60/(run.get('bpm') or 120)
 def level(db):
  energy=10**(np.asarray(db,float)/10)
  return 10*np.log10(np.maximum(1e-12,uniform_filter1d(energy,max(1,round(rate*beat*2)))))
 bass=level(np.maximum(*a['bands'][:2]))
 drums=level(a['percussion']);volume=level(a['rms'])
 kick=level(a['bands'][1])
 if np.max(volume)<-65:return []
 events=[]
 def ranges(mask,minimum):
  edges=np.flatnonzero(np.diff(np.r_[False,mask,False].astype(int)))
  for i,j in edges.reshape(-1,2):
   if j-i>=minimum*rate:yield i,j
 def add(i,j,kind,reason):
  if j>i:events.append(event(i/rate,j/rate,kind,reason))
 # Use a moving upper reference to avoid losing the middle of a long breakdown.
 from scipy.ndimage import percentile_filter
 def drop(x):return percentile_filter(x,75,size=min(n,max(3,int(rate*beat*48))),mode='nearest')-x
 b,d,k=map(drop,[bass,drums,kick])
 low=((b>5)&(d>3))|((k>9)&(d>2))|((d>9)&(b>2))
 low=uniform_filter1d(low.astype(float),max(1,int(rate*beat*2)))>.57
 covered=np.zeros(n,bool)
 for i,j in ranges(low,max(1.5,beat*4)):
  covered[i:j]=True
  kind='Интро' if i<rate else 'Аутро' if j>n-rate else 'Яма'
  add(i,j,kind,f'Спад относительно соседних тактов · бас {b[i:j].mean():.1f} дБ, перкуссия {d[i:j].mean():.1f} дБ, 60–150 Гц {k[i:j].mean():.1f} дБ')
  stop=min(n,j+round(rate*beat*4))
  if stop<=j:continue
  rise=bass[j:stop].mean()-bass[i:j].mean()
  attack=drums[j:stop].mean()-drums[i:j].mean()
  if rise>4 and attack>2:
   add(j,stop,'Дроп',f'После спада бас +{rise:.1f} дБ, перкуссия +{attack:.1f} дБ')
   covered[j:stop]=True
 step=max(1,int(rate*beat*2))
 strength=.45*drums+.35*bass+.2*volume
 for i in range(0,n-step*4,step*4):
  levels=[strength[z:z+step].mean() for z in range(i,i+step*4,step)]
  gain=levels[-1]-levels[0]
  if gain>5 and min(np.diff(levels))>-.7 and levels[-1]>-55:
   add(i,i+step*4,'Рост',f'Рост энергии за 8 долей · +{gain:.1f} дБ')
   covered[i:i+step*4]=True
 if np.percentile(strength,95)-np.percentile(strength,30)>3:
  peak=uniform_filter1d(strength,step*2)
  i=int(peak.argmax())
  if not covered[i]:
   lo=max(0,i-step);hi=min(n,i+step)
   add(lo,hi,'Пик','Максимум сглаженной энергии баса, перкуссии и RMS')
   covered[lo:hi]=True
 for i,j in ranges(~covered & (strength>np.percentile(strength,70)-5)&(volume>-55),beat*8):
  add(i,j,'Грув','Устойчивый уровень баса и перкуссии от 8 долей')
 return events

def repeats(a,duration,run):
 import librosa
 # Compare non-overlapping phrases at four time positions per phrase.
 beats=np.asarray(run['beats'])
 if len(beats)<25:return []
 step=max(8,8*int(np.ceil(len(beats)/6400)))
 bounds=beats[::step]
 if len(bounds)<6:return []
 spec=a['spectrum'].astype(float);spec-=spec.mean(axis=1,keepdims=True)
 features=[]
 for left,right in zip(bounds,bounds[1:]):
  idx=np.linspace(left,right,5)*spec.shape[1]/duration
  features.append(np.concatenate([spec[:,int(x):max(int(x)+1,int(y))].mean(axis=1) for x,y in zip(idx,idx[1:])]))
 X=np.nan_to_num(np.array(features).T)
 if np.linalg.norm(X)<1e-5:return []
 links=librosa.segment.recurrence_matrix(X,k=1,width=1,metric='cosine',mode='connectivity')
 result=[]
 for i in range(2,len(features)):
  for j in np.flatnonzero(links[:,i]):
   if j>=i-1:continue
   sim=X[:,i]@X[:,j]/max(1e-9,np.linalg.norm(X[:,i])*np.linalg.norm(X[:,j]))
   if sim>.83:
    result.append(event(bounds[i],bounds[i+1],'Повтор',f'Сходство спектра {sim:.2f} с фразой на {bounds[j]:.2f} с · {step} долей','librosa'))
 return result

def reviewed(meta):
 edits=meta.get('reviews',{})
 return [dict(e,**edits.get(str(i),{})) for i,e in enumerate(meta.get('events',[]))]+meta.get('manual',[])
