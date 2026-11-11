#!/bin/sh
set -eu
cd /workspace
python - <<'PY'
import json
from pathlib import Path
paid = [r for r in json.loads(Path('orders.json').read_text()) if r['status'] == 'paid']
Path('summary.json').write_text(json.dumps({'currency': 'USD', 'paid_total_cents': sum(r['amount_cents'] for r in paid), 'paid_order_ids': [r['id'] for r in paid]}))
PY
