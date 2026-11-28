"""Optional Linux/Docker runner; never fall back to executing task code on the host."""
import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
import tempfile
from pathlib import Path

from . import tasks

HARBOR_VERSION = '0.25.0'
RUNTIME_ROOT = Path(__file__).resolve().parents[2] / 'benchmarks' / 'runtime'
ARTIFACTS = {'outcome.json': 65536, 'final.png': 1048576}


def capabilities():
    info = {'available': False, 'code': 'linux_worker_required', 'message': 'Task execution requires a Linux worker with Docker. The Windows workbench remains available.', 'harbor_version': HARBOR_VERSION}
    if platform.system() != 'Linux':
        return info
    try:
        if importlib.metadata.version('harbor') != HARBOR_VERSION:
            raise ValueError()
    except (importlib.metadata.PackageNotFoundError, ValueError):
        return {**info, 'code': 'harbor_required', 'message': 'Install the pinned optional agent-worker dependencies.'}
    try:
        result = subprocess.run(['docker', 'info', '--format', '{{.OSType}}'], capture_output=True, text=True, timeout=5, check=True)
        if result.stdout.strip() != 'linux':
            raise ValueError()
        subprocess.run(['docker', 'compose', 'version'], capture_output=True, timeout=5, check=True)
        runtime_hash = tasks.runtime_hash()
        for image in ('evalforge-terminal:1', 'evalforge-browser:1'):
            inspected = subprocess.run(['docker', 'image', 'inspect', '--format', '{{ index .Config.Labels "evalforge.runtime" }}', image],
                                       capture_output=True, text=True, timeout=5, check=True)
            if inspected.stdout.strip() != runtime_hash:
                raise ValueError()
    except (OSError, subprocess.SubprocessError, ValueError):
        return {**info, 'code': 'docker_setup_required', 'message': 'Start Docker with Compose and prepare the EvalForge runtime images; no task was executed.'}
    return {**info, 'available': True, 'code': 'ready', 'message': 'Linux Docker worker prerequisites are available. Live-model validation is separate.'}


def validate_isolation(container):
    host = container['HostConfig']
    valid = (container['Config']['User'] == '1000' and host.get('NetworkMode') == 'none'
             and host.get('ReadonlyRootfs') is True and host.get('Privileged') is False
             and 'ALL' in host.get('CapDrop', [])
             and any(x.split(':')[0] == 'no-new-privileges' for x in host.get('SecurityOpt', []))
             and 0 < host.get('Memory', 0) <= 2147483648 and 0 < host.get('NanoCpus', 0) <= 1000000000
             and 0 < host.get('PidsLimit', 0) <= 256 and not container.get('Mounts')
             and '/workspace' in host.get('Tmpfs', {}) and '/tmp' in host.get('Tmpfs', {}))
    if not valid:
        raise ValueError('Container isolation does not match the required policy.')
    return {'network': 'none', 'user': '1000', 'read_only': True, 'host_mounts': False,
            'memory_bytes': host['Memory'], 'cpus': host['NanoCpus'] / 1000000000,
            'pids': host['PidsLimit'], 'image_id': container['Image']}


def read_artifact(directory, name, maximum):
    root = Path(directory).resolve()
    path = root / name
    if not re.fullmatch(r'[a-z][a-z0-9.-]{0,60}', name) or path.is_symlink() or path.resolve().parent != root or not path.is_file() or path.stat().st_size > maximum:
        raise ValueError('Artifact is absent, unsafe, or exceeds its bound.')
    content = path.read_bytes()
    if len(content) > maximum:
        raise ValueError('Artifact exceeds its bound.')
    return {'name': name, 'size': len(content), 'sha256': hashlib.sha256(content).hexdigest(), 'available': True,
            'media_type': 'image/png' if name.endswith('.png') else 'application/json'}


def matches_child(record, command, started, directory):
    return (type(record.get('pid')) is int and record['pid'] > 1 and record.get('started') == started
            and len(command) == 4 and command[1:] == ['-m', 'evalforge.harbor_trial', str(Path(directory).resolve())])


def process_start(pid):
    return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[19]


def terminate_child(directory):
    if platform.system() != 'Linux':
        return
    root = Path(directory).resolve()
    marker = root / 'process.json'
    try:
        if marker.is_symlink() or marker.stat().st_size > 4096:
            return
        record = json.loads(marker.read_text())
        pid = record['pid']
        if type(pid) is not int or pid <= 1:
            return
        command = Path(f'/proc/{pid}/cmdline').read_bytes().decode().rstrip('\0').split('\0')
        if matches_child(record, command, process_start(pid), root) and os.getpgid(pid) == pid:
            os.killpg(pid, signal.SIGKILL)
    except (OSError, ValueError, KeyError, IndexError):
        return


def cleanup(attempt_id):
    if not re.fullmatch(r'[0-9a-f-]{36}', attempt_id) or platform.system() != 'Linux':
        return
    try:
        result = subprocess.run(['docker', 'ps', '-aq', '--filter', 'label=evalforge.managed=true', '--filter', 'label=evalforge.attempt=' + attempt_id], capture_output=True, text=True, timeout=10, check=True)
        ids = [x for x in result.stdout.split() if re.fullmatch(r'[a-f0-9]{12,64}', x)]
        if ids:
            subprocess.run(['docker', 'rm', '-f', *ids], capture_output=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError):
        # Keep the durable claim occupied until cleanup can be confirmed.
        raise RuntimeError('Container cleanup could not be confirmed. Restore Docker before restarting the worker.') from None


def failure(code, status='infrastructure_error'):
    return {'status': status, 'error_category': code, 'error_message': code.replace('_', ' ').capitalize() + '.',
            'verification': None, 'trace': [], 'artifacts': [], 'usage': None, 'cost_usd': None, 'runtime': {}, 'provenance': None}


def execute_attempt(claim, directory, cancelled):
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    task = tasks.get_task(claim['task']['id'])
    if task['hash'] != claim['task']['hash']:
        return failure('task_version_changed')
    ready = capabilities()
    if not ready['available']:
        return failure(ready['code'])
    if not re.fullmatch(r'[0-9a-f-]{36}', claim['id']):
        return failure('invalid_attempt_identity')
    if cancelled():
        return failure('cancelled', 'cancelled')
    (root / 'claim.json').write_text(json.dumps(claim), encoding='utf-8')
    child_env = {k: v for k, v in os.environ.items() if k in {'PATH', 'HOME', 'TMPDIR', 'LANG', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'VIRTUAL_ENV'}}
    child_env.update({'PYTHONPATH': str(Path(__file__).resolve().parents[1]), 'HARBOR_TELEMETRY': 'off'})
    began = time.monotonic()
    forced = None
    with (root / 'runner.log').open('wb') as log:
        process = subprocess.Popen([sys.executable, '-m', 'evalforge.harbor_trial', str(root)], stdout=log, stderr=log, env=child_env, start_new_session=True)
        try:
            (root / 'process.json').write_text(json.dumps({'pid': process.pid, 'started': process_start(process.pid)}))
        except OSError:
            pass
        try:
            while process.poll() is None:
                if cancelled():
                    forced = failure('cancelled', 'cancelled')
                    break
                if time.monotonic() - began > 600:
                    forced = failure('trial_deadline')
                    break
                if (root / 'runner.log').stat().st_size > 4 * 1024 * 1024:
                    forced = failure('runner_log_limit')
                    break
                time.sleep(0.2)
        finally:
            if process.poll() is None:
                terminate_child(root)
                process.kill()
            process.wait(timeout=10)
            cleanup(claim['id'])
    result_path = root / 'result.json'
    if forced is None and result_path.is_file() and result_path.stat().st_size <= 2 * 1024 * 1024:
        try:
            return json.loads(result_path.read_text(encoding='utf-8'))
        except (ValueError, UnicodeError):
            pass
    result = forced or failure('runner_process_failed')
    for path in root.glob('harbor/*/agent/trace.json'):
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024 * 1024:
            try:
                result['trace'] = json.loads(path.read_text())
            except ValueError:
                pass
    return result


def main():
    parser = argparse.ArgumentParser(description='Prepare the optional Linux/Docker task runtime.')
    parser.add_argument('--prepare', action='store_true')
    args = parser.parse_args()
    if args.prepare:
        if platform.system() != 'Linux':
            raise SystemExit('Prepare images on the Linux worker. Native Windows is not an execution platform.')
        with tempfile.TemporaryDirectory(prefix='evalforge-build-') as temporary:
            context = Path(temporary)
            for source in RUNTIME_ROOT.iterdir():
                if source.is_file():
                    (context / source.name).write_text(source.read_text(encoding='utf-8'), encoding='utf-8', newline='\n')
            (context / 'agent_actions.py').write_text(Path(__file__).with_name('agent_actions.py').read_text(encoding='utf-8'), encoding='utf-8', newline='\n')
            for family in ('terminal', 'browser'):
                subprocess.run(['docker', 'build', '--label', 'evalforge.runtime=' + tasks.runtime_hash(),
                                '-t', f'evalforge-{family}:1', '-f', str(context / f'{family}.Dockerfile'),
                                str(context)], check=True, timeout=900)
    print(json.dumps(capabilities(), indent=2))


if __name__ == '__main__':
    main()
