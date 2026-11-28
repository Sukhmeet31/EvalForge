import json
from pathlib import Path

path = Path('/workspace/state.json')
if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
    raise ValueError('Browser state is unavailable or exceeds its bound.')
print(json.dumps(json.loads(path.read_text())))
