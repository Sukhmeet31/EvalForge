#!/bin/sh
set -eu
python - <<'PY'
from pathlib import Path
p=Path('service.toml'); text=p.read_text().replace('"0.0.0.0"','"127.0.0.1"').replace('port = 80','port = 8080').replace('debug = true','debug = false'); p.write_text(text)
PY
