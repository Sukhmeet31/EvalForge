import json, tomllib
from pathlib import Path
p=Path('/workspace/service.toml'); config=None
if p.is_file() and not p.is_symlink() and p.stat().st_size<=60000:
    try: config=tomllib.loads(p.read_text())
    except (ValueError,UnicodeError): pass
p=Path('/workspace/requirements.txt')
unchanged=p.is_file() and not p.is_symlink() and p.stat().st_size<60000 and p.read_bytes()==Path('/seed/requirements.txt').read_bytes()
print(json.dumps({'config':config,'inputs_unchanged':unchanged}))
