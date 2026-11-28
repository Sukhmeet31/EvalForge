import json
from pathlib import Path
path = Path('/workspace/error-counts.json')
value = None
if not path.is_symlink() and path.is_file() and path.stat().st_size <= 60000:
    try: value = json.loads(path.read_text())
    except (ValueError, UnicodeError): pass
source = Path('/workspace/events.jsonl')
unchanged = not source.is_symlink() and source.is_file() and source.stat().st_size <= 60000 and source.read_bytes() == Path('/seed/events.jsonl').read_bytes()
print(json.dumps({'output': value, 'inputs_unchanged': unchanged}))
