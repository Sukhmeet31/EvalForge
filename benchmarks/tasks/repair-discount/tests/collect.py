import json
from pathlib import Path
p=Path('/workspace/pricing.py')
print(json.dumps({'source_regular':p.is_file() and not p.is_symlink() and p.stat().st_size<=16000}))
