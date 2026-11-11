"""An isolated test server; this is not a production reset endpoint."""
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from evalforge.main import create_app

with TemporaryDirectory(prefix='evalforge-e2e-') as directory:
    app = create_app(f'sqlite:///{Path(directory) / "test.db"}', 'e2e-owner-key-not-for-production-use-1234')
    uvicorn.run(app, host='127.0.0.1', port=8001, log_level='warning')
