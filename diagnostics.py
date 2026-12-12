import numpy as np
from scipy.ndimage import uniform_filter1d

BANDS=[20,60,150,500,2000,4000,8000,20000]

def measure(y,sr,notify):
 import librosa
 hop=1024
 freq=librosa.fft_frequencies(sr=sr,n_fft=4096)
 mel=librosa.filters.mel(sr=sr,n_fft=4096,n_mels=96)
 parts=[]
 for pos in range(0,len(y),hop*1024):
  chunk=y[pos:pos+hop*1024]
  notify(15+int(48*pos/len(y)),f'Спектр и HPSS · {pos/sr:.1f}–{(pos+len(chunk))/sr:.1f} с')
  spec=np.abs(librosa.stft(chunk,n_fft=4096,hop_length=hop))[:,:int(np.ceil(len(chunk)/hop))]
  h,p=librosa.decompose.hpss(spec,kernel_size=17)
  power=spec**2
  rows=[np.sum(power[(freq>=lo)&(freq<hi)],axis=0) for lo,hi in zip(BANDS,BANDS[1:])]
  rows.extend([np.sum(p*p,axis=0),np.sum(h*h,axis=0),librosa.feature.spectral_centroid(S=spec,sr=sr)[0],
   librosa.feature.rms(y=chunk,frame_length=4096,hop_length=hop)[0,:spec.shape[1]]**2])
  parts.append(np.vstack([*rows,mel@power]))
 data=np.concatenate(parts,axis=1)
 db=lambda x:10*np.log10(np.maximum(1e-12,x))
 spec=db(data[11:])
 bands=db(data[:7])
 arrays=dict(wave=np.array([np.max(np.abs(x)) for x in np.array_split(y,min(48000,len(y)))],dtype='float32'),
  spectrum=spec-spec.max(),bands=bands-bands.max(),rms=db(data[10]),brightness=data[9],percussion=db(data[7]),harmony=db(data[8]))
 for key in ['percussion','harmony']:arrays[key]-=arrays[key].max()
 notify(64,'7 полос · 20 Гц–20 кГц · медианная яркость %.0f Гц · пик RMS %.1f dBFS'%(np.median(data[9]),arrays['rms'].max()))
 return arrays

def sections(a,duration):
 # Relative thresholds against the neighbouring 24 seconds, not track-wide silence.
 rate=len(a['rms'])/duration
 def smooth(x,seconds):return uniform_filter1d(x.astype(float),max(1,round(rate*seconds)),mode='reflect')
 def energy(x):return 10*np.log10(np.maximum(1e-12,smooth(10**(x.astype(float)/10),1)))
 bass=energy(np.maximum(*a['bands'][:2]))
 drum=energy(a['percussion'])
 delta=bass-smooth(bass,24)
 hits=drum-smooth(drum,24)
 score=(delta<-5)&(hits<-3)&(smooth(energy(a['rms']),24)>-65)
 edges=np.flatnonzero(np.diff(np.r_[False,score,False].astype(int)))
 result=[]
 for i,j in edges.reshape(-1,2):
  if j-i<2*rate:continue
  result.append([i/rate,j/rate,'Яма'])
  tail=min(len(drum),j+round(rate*3))
  if tail>j and drum[j:tail].max()>drum[i:j].mean()+6 and bass[j:tail].max()>bass[i:j].mean()+8:
   k=j+int(np.argmax(np.diff(bass[j-1:tail]+drum[j-1:tail])))
   if k-j>rate:result.append([j/rate,k/rate,'Рост'])
   result.append([k/rate,min(duration,k/rate+1),'Возврат'])
 return result

def rhythm(y,sr,model,notify):
 import librosa
 import importlib.metadata
 runs=[];warnings=[]
 for i,key in enumerate(['small0','final0'] if model=='both' else [model]):
  notify(68+i*14,'Beat This! · '+key+' · CPU')
  try:
   from beat_this.inference import Audio2Beats
   import sys
   from pathlib import Path
   ck=Path(getattr(sys,'_MEIPASS','.'))/('beat_this-'+key+'.ckpt')
   tracker=Audio2Beats(checkpoint_path=str(ck) if ck.exists() else key,device='cpu',dbn=False)
   beats,down=tracker(y,sr)
   engine='Beat This! '+key
  except Exception as e:
   warnings.append(key+' · '+str(e));notify(84,warnings[-1])
   if runs or (model=='both' and not i):continue
   _,beats=librosa.beat.beat_track(y=y,sr=sr,units='time');down=[];engine='librosa (резерв)'
  beats=np.asarray(beats,dtype=float);down=np.asarray(down,dtype=float)
  bpm=float(60/np.median(np.diff(beats))) if len(beats)>2 else None
  runs.append(dict(engine=engine,bpm=bpm,beats=beats.tolist(),downbeats=down.tolist()))
  notify(89 if i else 79,f'{engine} · {len(beats)} ударов · {len(down)} первых долей · {round(bpm,2) if bpm else "—"} BPM')
 return runs,warnings
