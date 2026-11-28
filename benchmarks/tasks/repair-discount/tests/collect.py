import json
from pathlib import Path
p=Path('/workspace/pricing.py')
print(json.dumps({'source_regular':not p.is_symlink() and p.is_file() and p.stat().st_size<=16000}))
