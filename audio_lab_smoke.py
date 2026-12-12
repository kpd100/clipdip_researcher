from pathlib import Path
import numpy as np,soundfile as sf
import audio_research as r
from audio_lab import QApplication,Window
folder=Path('.audio-check');folder.mkdir(exist_ok=True)
sr=22050;y=np.zeros(sr*12,dtype='float32')
for t in np.arange(0,12,.5):
 i=int(t*sr);n=min(1500,len(y)-i);y[i:i+n]=np.sin(np.arange(n)*.35)*np.exp(-np.arange(n)/180)
sf.write(folder/'test.wav',y,sr)
meta,arrays=r.analyze(folder/'test.wav',lambda n,s:print(n,s,flush=True),model="both")
meta['markers']=[dict(time=3,text='Контроль')];meta['loop']=[2,5]
r.save(folder/'test.audiolab',folder/'test.wav',meta,arrays)
audio,m,a=r.load(folder/'test.audiolab',folder)
assert m['markers']==meta['markers'] and np.array_equal(a['spectrum'],arrays['spectrum'])
app=QApplication([]);w=Window();w.path=audio;w.meta=m;w.arrays=a;w.present();w.show();app.processEvents()
assert w.begin.value()==2 and w.end.value()==5
assert len(m["runs"])==2 and w.split.count()==3
w.grab().save(str(folder/'screen.png'));w.dirty=False;w.close();print('PASS',meta['engine'],meta['bpm'],meta['warnings'],flush=True)
