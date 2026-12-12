"""Optional local All-In-One worker, separate from the packaged Qt process."""
import json,sys,tempfile,os
from pathlib import Path

if __name__=='__main__':
 import allin1_infer,torch
 torch.set_num_threads(min(6,os.cpu_count() or 2))
 src,out=map(lambda x:Path(x).resolve(),sys.argv[1:3])
 with tempfile.TemporaryDirectory() as tmp:
  cwd=os.getcwd()
  try:
   os.chdir(tmp)
   r=allin1_infer.analyze(str(src),model='harmonix-fold0',device='cpu')
   out.write_text(json.dumps([[float(s.start),float(s.end),s.label] for s in r.segments]),encoding='utf8')
  finally:os.chdir(cwd)
