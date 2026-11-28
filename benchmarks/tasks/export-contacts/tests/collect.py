import json
from pathlib import Path
p=Path('/workspace/state.json')
state={}
if not p.is_symlink() and p.is_file() and p.stat().st_size<=60000:
    try: state=json.loads(p.read_text())
    except (ValueError,UnicodeError): pass
import csv, io
p=Path('/workspace/export.csv'); state['export_rows']=None
if not p.is_symlink() and p.is_file() and p.stat().st_size<=60000:
    try: state['export_rows']=list(csv.DictReader(io.StringIO(p.read_text())))
    except (ValueError,UnicodeError,csv.Error): pass

print(json.dumps(state))
