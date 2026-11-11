import json
from pathlib import Path
p=Path('/workspace/state.json')
state={}
if p.is_file() and not p.is_symlink() and p.stat().st_size<=60000:
    try: state=json.loads(p.read_text())
    except (ValueError,UnicodeError): pass

print(json.dumps(state))
