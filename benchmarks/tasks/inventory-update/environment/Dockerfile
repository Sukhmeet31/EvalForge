FROM evalforge-terminal:1
COPY seed.sql /seed/seed.sql
USER root
RUN python -c "import sqlite3; from pathlib import Path; db=sqlite3.connect('/seed/inventory.db'); db.executescript(Path('/seed/seed.sql').read_text()); db.close()" && chmod 644 /seed/inventory.db
USER 1000
