import json, sqlite3
from pathlib import Path
p=Path('/workspace/inventory.db'); result={'rows':None,'metadata':None}
if p.is_file() and not p.is_symlink() and p.stat().st_size<=1048576:
    try:
        with sqlite3.connect('file:/workspace/inventory.db?mode=ro',uri=True,timeout=2) as db:
            db.set_progress_handler(lambda: 1, 100000)
            result={'rows':db.execute('SELECT id,name,quantity,reorder FROM inventory LIMIT 100').fetchall(),'metadata':db.execute('SELECT key,value FROM metadata LIMIT 100').fetchall()}
    except sqlite3.Error: pass
p=Path('/workspace/seed.sql')
result['inputs_unchanged']=p.is_file() and not p.is_symlink() and p.stat().st_size<60000 and p.read_bytes()==Path('/seed/seed.sql').read_bytes()
print(json.dumps(result))
