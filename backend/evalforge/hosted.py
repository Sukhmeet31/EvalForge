"""Authenticated Render workbench with the local fixture conversation worker."""

import os
import subprocess
import sys
from pathlib import Path

import uvicorn

from .main import create_app


def main():
    directory = Path(os.environ['EVALFORGE_DATA_DIR']).resolve(strict=True)
    if not directory.is_dir():
        raise RuntimeError('The hosted data directory must already exist on the mounted volume.')
    app = create_app(
        f'sqlite:///{directory / "evalforge.db"}',
        os.environ['EVALFORGE_OWNER_KEY'],
        public_origin=os.environ['RENDER_EXTERNAL_URL'],
        temporary_storage=os.environ.get('EVALFORGE_TEMPORARY_STORAGE') == '1',
    )
    runner = subprocess.Popen(
        [sys.executable, '-m', 'evalforge.worker'],
        env={'PATH': os.environ['PATH'], 'EVALFORGE_DATA_DIR': str(directory)},
    )
    app.state.fixture_worker = runner
    try:
        uvicorn.run(app, host='0.0.0.0', port=int(os.environ['PORT']), proxy_headers=False)
    finally:
        if runner.poll() is None:
            runner.terminate()
            try:
                runner.wait(timeout=5)
            except subprocess.TimeoutExpired:
                runner.kill()
                runner.wait(timeout=5)


if __name__ == '__main__':
    main()
