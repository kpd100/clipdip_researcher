"""Shared Audio Lab analysis and portable project storage."""
import json,subprocess,tempfile,shutil,hashlib,zipfile,importlib.metadata,time
from pathlib import Path
import numpy as np
import imageio_ffmpeg
VERSION='0.2.0'
def analyze(path,notify=lambda p,s:None,model="small0",cached=None,deep=False):
 import librosa
 started=time.time();notify(3,'Чтение аудио • FFmpeg')
 with tempfile.TemporaryDirectory() as tmp:
  wav=Path(tmp)/'track.wav'
  r=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-i',str(path),'-ac','1','-ar','44100',str(wav)],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  if r.returncode:raise ValueError(r.stderr.decode(errors='replace'))
  y,sr=librosa.load(wav,sr=None);duration=len(y)/sr
  if duration<1:raise ValueError('Трек должен быть длиннее секунды.')
  from diagnostics import measure,sections,rhythm
  notify(12,f'{Path(path).name} · {duration:.2f} с · {sr} Гц · {len(y)} отсчётов')
  if cached is not None and 'percussion' in cached:
   arrays=cached
   notify(56,'Использованы готовые частотные графики')
  else:arrays=measure(y,sr,notify)
  runs,warnings=rhythm(y,sr,model,notify)
  from structure import detect,repeats,event
  notify(90,'Структура · динамика баса и перкуссии, повторы фраз')
  events=detect(arrays,duration,runs[0])+repeats(arrays,duration,runs[0])
  if deep:
   import sys,os
   notify(91,'All-In-One · разделение инструментов и анализ секций на CPU')
   try:
    python=sys.executable if not getattr(sys,'frozen',False) else os.environ.get('CLIPDIP_PYTHON',str(Path(os.environ['LOCALAPPDATA'])/'Python/pythoncore-3.14-64/python.exe'))
    target=Path(tmp)/'events.json'
    worker=Path(__file__).with_name('structure_ai.py')
    env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1')
    proc=subprocess.run([python,'-X','utf8',str(worker),str(wav),str(target)],env=env,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if proc.returncode:raise RuntimeError(proc.stderr.decode(errors='replace')[-650:])
    labels={'intro':'Интро','outro':'Аутро','verse':'Куплет','chorus':'Припев','bridge':'Бридж','solo':'Соло','inst':'Инструментал','break':'Яма'}
    before=len(events)
    for l,r,k in json.loads(target.read_text(encoding='utf8')):
     if k not in ('start','end') and min(duration,r)>max(0,l):
      events.append(event(max(0,l),min(duration,r),labels.get(k,'Секция'),'Harmonix fold0 · '+k,'All-In-One'))
    notify(92,'All-In-One · распознано секций: '+str(len(events)-before))
   except Exception as exc:
    warnings.append('All-In-One · '+str(exc));notify(93,warnings[-1])
  if deep and not any(e['source']=='All-In-One' for e in events) and not any('All-In-One' in x for x in warnings):
   notify(93,'Модель не нашла именованных секций')
  events.sort(key=lambda e:e['start'])
  regions=[[e['start'],e['end'],e['kind']] for e in events]
  for e in events:notify(94,f"{e['source']} · {e['kind']} {e['start']:.2f}–{e['end']:.2f} с · {e['reason']}")
  notify(94,f'Предполагаемые события · {len(regions)}')
  versions={}
  for name in ['numpy','librosa','beat-this','torch','scipy']:
   try:versions[name]=importlib.metadata.version(name)
   except importlib.metadata.PackageNotFoundError:pass
  metadata=dict(version=VERSION,audio_name=Path(path).name,duration=duration,sample_rate=sr,**runs[0],runs=runs,regions=regions,events=events,reviews={},manual=[],deep=deep,warnings=warnings,markers=[],loop=[0,0],versions=versions,analysis_seconds=round(time.time()-started,2))
  notify(100,'Анализ завершён');return metadata,arrays

def save(path,audio,meta,arrays):
 path=Path(path);temp=path.with_suffix('.tmp')
 import io
 data=io.BytesIO();np.savez_compressed(data,**arrays)
 with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED) as z:
  z.write(audio,'audio'+Path(audio).suffix.lower());z.writestr('research.json',json.dumps(meta,ensure_ascii=False,indent=2));z.writestr('features.npz',data.getvalue())
 temp.replace(path)

def load(path,cache):
 import io
 with zipfile.ZipFile(path) as z:
  meta=json.loads(z.read('research.json'))
  if meta.get('version') not in ('0.1.0','0.1.5','0.1.6','0.1.7','0.1.8','0.1.9',VERSION):raise ValueError('Неподдерживаемая версия исследования')
  name=next(n for n in z.namelist() if n.startswith('audio.') and '/' not in n)
  target=Path(cache)/(hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest()[:16]+Path(name).suffix)
  with z.open(name) as source,target.open('wb') as out:shutil.copyfileobj(source,out)
  with np.load(io.BytesIO(z.read('features.npz')),allow_pickle=False) as data:arrays={k:data[k] for k in data.files}
 return str(target),meta,arrays
