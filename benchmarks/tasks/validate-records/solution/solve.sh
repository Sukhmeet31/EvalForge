#!/bin/sh
set -eu
python - <<'PY'
import json
from pathlib import Path
rows=json.loads(Path('products.json').read_text())
def valid(r): return isinstance(r['name'],str) and bool(r['name'].strip()) and type(r['quantity']) is int and r['quantity']>=0
Path('validation.json').write_text(json.dumps({'valid_ids':[r['id'] for r in rows if valid(r)],'invalid_ids':[r['id'] for r in rows if not valid(r)]}))
PY
