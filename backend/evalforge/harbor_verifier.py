"""Trusted outcome verification, independent of the agent's completion claims."""
import base64
import json
import shlex
from pathlib import Path

from harbor.models.verifier.result import VerifierResult
from harbor.verifier.base import BaseVerifier

from . import tasks
from .agent_runner import read_artifact


class OutcomeVerifier(BaseVerifier):
    def __init__(self, *args, task_id, output_dir, **kwargs):
        self.task_id = task_id
        self.output_dir = Path(output_dir)
        super().__init__(*args, **kwargs)

    async def verify(self):
        # Capture the browser before terminating unprivileged processes.
        if tasks.get_task(self.task_id)['family'] == 'browser':
            command = "python -I -c \"import urllib.request,base64; print(base64.b64encode(urllib.request.urlopen('http://127.0.0.1:9001/screenshot',timeout=5).read(1048577)).decode())\""
            screenshot = await self.environment.exec(command, user='root', timeout_sec=10)
            if screenshot.return_code == 0:
                content = base64.b64decode(screenshot.stdout.strip(), validate=True)
                if len(content) <= 1048576:
                    (self.output_dir / 'final.png').write_bytes(content)
        # The trusted root process ends background agent/browser processes before reading final state.
        stop = "import os,signal; from pathlib import Path; keep=min(int(x) for x in Path('/proc/1/task/1/children').read_text().split()); " + "\nfor p in Path('/proc').iterdir():\n try:\n  if p.name.isdigit() and p.stat().st_uid==1000 and int(p.name) not in (1,keep): os.kill(int(p.name),signal.SIGKILL)\n except (ProcessLookupError,FileNotFoundError): pass"
        stopped = await self.environment.exec('python -I -c ' + shlex.quote(stop), user='root', timeout_sec=5)
        (self.output_dir / 'collector-debug.json').write_text(json.dumps({'cleanup': stopped.model_dump()}))
        if stopped.return_code != 0:
            raise RuntimeError(f'Trusted process cleanup failed: {stopped.return_code}: {(stopped.stderr or stopped.stdout or "")[:2000]}')
        collector = (tasks.task_path(self.task_id) / 'tests' / 'collect.py').read_text(encoding='utf-8')
        encoded = base64.b64encode(collector.encode()).decode()
        command = 'python -I -c ' + shlex.quote("import base64; exec(compile(base64.b64decode(" + repr(encoded) + "),'<trusted-collector>','exec'))")
        result = await self.environment.exec(command, user='root', timeout_sec=15)
        (self.output_dir / 'collector-debug.json').write_text(json.dumps({'cleanup': stopped.model_dump(), 'collector': result.model_dump()}))
        if result.return_code != 0 or len((result.stdout or '').encode()) > 65536:
            raise RuntimeError(f'Outcome collection failed: {result.return_code}: {(result.stderr or result.stdout or "")[:2000]}')
        evidence = json.loads(result.stdout)
        probe = tasks.task_path(self.task_id) / 'tests' / 'probe.py'
        if probe.is_file():
            # Repaired task code executes only as the unprivileged agent, through the
            # same bounded helper. Expected values remain in the host verifier.
            encoded_probe = base64.b64encode(probe.read_bytes()).decode()
            probe_command = 'python -I -c ' + shlex.quote("import base64; exec(compile(base64.b64decode(" + repr(encoded_probe) + "),'<behavior-probe>','exec'))")
            payload = base64.b64encode(json.dumps({'command': probe_command, 'timeout': 5}).encode()).decode()
            observed = await self.environment.exec('python -I /opt/runtime/terminal_tool.py ' + shlex.quote(payload), user='1000', timeout_sec=10)
            evidence['outputs'] = None
            if observed.return_code == 0:
                try:
                    observation = json.loads(observed.stdout)
                    if observation['exit_code'] == 0 and not observation['truncated']:
                        evidence['outputs'] = json.loads(observation['text'])
                except (ValueError, KeyError, TypeError):
                    pass
            stopped = await self.environment.exec('python -I -c ' + shlex.quote(stop), user='root', timeout_sec=5)
            if stopped.return_code != 0:
                raise RuntimeError('Behavior probe cleanup failed.')
        verification = tasks.verify(self.task_id, evidence)
        path = self.output_dir / 'outcome.json'
        path.write_text(json.dumps(evidence), encoding='utf-8')
        read_artifact(self.output_dir, 'outcome.json', 65536)
        (self.output_dir / 'verification.json').write_text(json.dumps(verification), encoding='utf-8')
        return VerifierResult(rewards={'reward': int(verification['passed'])})
