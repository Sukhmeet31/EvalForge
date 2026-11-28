import json
from pathlib import Path

path = Path('/workspace/summary.json')
output = None
if not path.is_symlink() and path.is_file() and path.stat().st_size <= 65536:
    try:
        output = json.loads(path.read_text())
    except (ValueError, UnicodeError):
        pass
source = Path('/workspace/orders.json')
unchanged = not source.is_symlink() and source.is_file() and source.stat().st_size <= 65536 and source.read_bytes() == Path('/seed/orders.json').read_bytes()
print(json.dumps({'output': output, 'inputs_unchanged': unchanged}))
