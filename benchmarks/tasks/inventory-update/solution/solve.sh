#!/bin/sh
set -eu
python - <<'PY'
import sqlite3
with sqlite3.connect('inventory.db') as db: db.execute('UPDATE inventory SET reorder = CASE WHEN quantity < 5 THEN 1 ELSE 0 END')
PY
