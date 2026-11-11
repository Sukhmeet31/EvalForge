#!/bin/sh
set -eu
python - <<'PY'
import json
from pathlib import Path
from collections import Counter
counts=Counter(json.loads(line)['service'] for line in Path('events.jsonl').read_text().splitlines() if json.loads(line)['level']=='ERROR')
Path('error-counts.json').write_text(json.dumps(counts))
PY
