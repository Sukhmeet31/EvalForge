import os
from pathlib import Path

import uvicorn

from .main import create_app


def main():
    import secrets

    directory = Path(os.environ.get('EVALFORGE_DATA_DIR', '.data')).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    key = os.environ.get('EVALFORGE_OWNER_KEY')
    key_path = directory / 'owner-key'
    if not key:
        if not key_path.exists():
            key_path.write_text(secrets.token_urlsafe(32), encoding='utf-8')
            key_path.chmod(0o600)
        key = key_path.read_text(encoding='utf-8').strip()
    port = int(os.environ.get('EVALFORGE_PORT', '8000'))
    print(f'EvalForge local workspace: http://127.0.0.1:{port}', flush=True)
    print(f'Owner access key (keep private): {key}', flush=True)
    print('Sample responses are authored fixtures, not live model output.', flush=True)
    app = create_app(f'sqlite:///{directory / "evalforge.db"}', key)
    uvicorn.run(app, host='127.0.0.1', port=port)


if __name__ == '__main__':
    main()
