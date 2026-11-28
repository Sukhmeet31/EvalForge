"""One hard-bounded child process per attempt. Imported only on the Linux worker."""
import asyncio
import json
import platform
import sys
from pathlib import Path

from harbor.models.trial.config import AgentConfig, EnvironmentConfig, TaskConfig, TrialConfig, VerifierConfig
from harbor.trial.trial import Trial

from . import tasks
from .agent_runner import ARTIFACTS, HARBOR_VERSION, failure, read_artifact


async def run(root):
    claim = json.loads((root / 'claim.json').read_text(encoding='utf-8'))
    if tasks.get_task(claim['task']['id'])['hash'] != claim['task']['hash']:
        (root / 'result.json').write_text(json.dumps(failure('task_version_changed')))
        return
    config = TrialConfig(task=TaskConfig(path=tasks.task_path(claim['task']['id'])), trial_name='ef-' + claim['id'], trials_dir=root / 'harbor',
        agent=AgentConfig(import_path='evalforge.harbor_agent:EvalForgeAgent', kwargs={'claim': claim},
                          override_timeout_sec=claim['limits']['agent_timeout_seconds'], override_setup_timeout_sec=45),
        environment=EnvironmentConfig(import_path='evalforge.harbor_environment:IsolatedDocker', kwargs={'attempt_id': claim['id'], 'auto_mounting': False},
                                      delete=True, override_cpus=1, override_memory_mb=2048),
        verifier=VerifierConfig(import_path='evalforge.harbor_verifier:OutcomeVerifier', kwargs={'task_id': claim['task']['id'], 'output_dir': str(root)}, override_timeout_sec=45))
    trial = await Trial.create(config)
    result = await trial.run()
    result_dir = root / 'harbor' / config.trial_name
    record = failure('execution_failed')
    error_path = result_dir / 'agent' / 'agent-error.json'
    if error_path.is_file():
        record.update(json.loads(error_path.read_text()))
    elif result.exception_info:
        category = type(result.exception_info).__name__
        # Harbor exception names, not exception messages (which can contain private provider data).
        detail = result.exception_info.model_dump()
        category = detail.get('exception_type', category)
        record['error_category'] = 'agent_timeout' if 'AgentTimeout' in category else 'execution_failed'
        record['status'] = 'model_failed' if 'AgentTimeout' in category else 'infrastructure_error'
    elif result.reward_valid and (root / 'verification.json').is_file():
        record.update({'status': 'succeeded', 'verification': json.loads((root / 'verification.json').read_text()), 'error_category': None, 'error_message': None})
    trace = result_dir / 'agent' / 'trace.json'
    if trace.is_file() and trace.stat().st_size <= 1024 * 1024:
        record['trace'] = json.loads(trace.read_text())
    isolation = result_dir / 'isolation.json'
    record['runtime'] = {'harbor': HARBOR_VERSION, 'python': platform.python_version(), 'platform': platform.system(),
                         'harness': 'evalforge-agent-1', 'isolation': json.loads(isolation.read_text()) if isolation.is_file() else None}
    record['provenance'] = 'scripted' if claim['config']['provider'] == 'scripted' else 'local_ollama'
    record['artifacts'] = [read_artifact(root, name, maximum) for name, maximum in ARTIFACTS.items() if (root / name).is_file()]
    if result.agent_result and result.agent_result.n_input_tokens is not None and result.agent_result.n_output_tokens is not None:
        record['usage'] = {'input_tokens': result.agent_result.n_input_tokens, 'output_tokens': result.agent_result.n_output_tokens,
                           'total_tokens': result.agent_result.n_input_tokens + result.agent_result.n_output_tokens}
    elif (result_dir / 'agent' / 'usage.json').is_file():
        record['usage'] = json.loads((result_dir / 'agent' / 'usage.json').read_text())
        record['possibly_incurred_usage'] = True
    (root / 'result.json').write_text(json.dumps(record), encoding='utf-8')


if __name__ == '__main__':
    asyncio.run(run(Path(sys.argv[1]).resolve()))
