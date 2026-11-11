import json, runpy
from pathlib import Path
p=Path('/workspace/pricing.py')
if not p.is_file() or p.is_symlink() or p.stat().st_size>16000: raise ValueError('Invalid source')
function=runpy.run_path(str(p))['apply_discount']
print(json.dumps([function(p,d) for p,d in [(1000,10),(400,25),(700,100),(199,0),(199,67)]]))
