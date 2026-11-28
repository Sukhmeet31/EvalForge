"""External Harbor agent: all terminal/browser actions stay inside its environment."""
import asyncio
import base64
import json
import shlex
import time

from harbor.agents.base import BaseAgent

from . import agent_actions, providers, tasks
from .worker import execute_bounded


class AgentActionError(Exception):
    pass


class EvalForgeAgent(BaseAgent):
    def __init__(self, *args, claim, **kwargs):
        self.claim = claim
        self.trace = []
        super().__init__(*args, **kwargs)

    @staticmethod
    def name():
        return 'evalforge-local'

    def version(self):
        return '1.0.0'

    def save_trace(self):
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        (self.logs_dir / 'trace.json').write_text(json.dumps(self.trace), encoding='utf-8')

    def abort(self, category, status='model_failed', possible=False):
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        (self.logs_dir / 'agent-error.json').write_text(json.dumps({'error_category': category, 'status': status, 'possibly_incurred_usage': possible}))
        raise AgentActionError(category)

    async def setup(self, environment):
        result = await environment.exec('cp -R /seed/. /workspace/', user='1000', timeout_sec=10)
        if result.return_code != 0:
            raise RuntimeError('Task seed initialization failed.')
        probe = await environment.exec('test ! -e /solution && test ! -e /tests/verify.py && test ! -e /var/run/docker.sock && id -u', user='1000', timeout_sec=5)
        if probe.return_code != 0 or probe.stdout.strip() != '1000':
            raise RuntimeError('Agent setup isolation probe failed.')
        if self.claim['task']['family'] == 'browser':
            await environment.exec('python /opt/runtime/browser_bridge.py >/tmp/browser.log 2>&1 &', user='1000', timeout_sec=5)
            for _ in range(20):
                ready = await environment.exec("python -c \"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:9001/ready', timeout=1).read().decode())\"", user='1000', timeout_sec=3)
                if ready.return_code == 0:
                    break
                await asyncio.sleep(0.5)
            else:
                raise RuntimeError('Bundled browser failed to start.')

    async def perform(self, environment, action):
        timeout = self.claim['limits']['tool_timeout_seconds']
        if action['type'] == 'terminal':
            payload = base64.b64encode(json.dumps({'command': action['command'], 'timeout': timeout}).encode()).decode()
            command = 'python -I /opt/runtime/terminal_tool.py ' + shlex.quote(payload)
        else:
            payload = base64.b64encode(json.dumps(action).encode()).decode()
            script = ("import base64, urllib.request, urllib.error; data=base64.b64decode(" + repr(payload) + "); "
                      "request=urllib.request.Request('http://127.0.0.1:9001/action',data=data,headers={'Content-Type':'application/json'}); "
                      "exec(\"try:\\n response=urllib.request.urlopen(request,timeout=10); print(response.read(20000).decode())\\nexcept urllib.error.HTTPError as error:\\n print(error.read(20000).decode())\")")
            command = 'python -I -c ' + shlex.quote(script)
        result = await environment.exec(command, user='1000', cwd='/workspace', timeout_sec=timeout + 3)
        if action['type'] == 'terminal' and result.return_code == 0:
            parsed = json.loads(result.stdout)
            # The readonly helper drains excess output; retain its truncation marker.
            return {**agent_actions.observation(parsed['text'], parsed['exit_code']), 'truncated': parsed['truncated']}
        return agent_actions.observation((result.stdout or '') + (result.stderr or ''), result.return_code)

    async def run(self, instruction, environment, context):
        task, config, limits = self.claim['task'], self.claim['config'], self.claim['limits']
        scripted = config['provider'] == 'scripted'
        actions = tasks.profiles(task['id'])[config['model']] if scripted else None
        input_tokens, output_tokens, all_usage = 0, 0, True
        self.save_trace()
        for index in range(limits['max_steps']):
            if scripted:
                if index >= len(actions):
                    break
                action = actions[index]
            else:
                request = {'config': config, 'case': {'prompt': agent_actions.model_prompt(task, self.trace), 'context': ''},
                           'timeout_seconds': limits['tool_timeout_seconds']}
                result = await asyncio.to_thread(execute_bounded, request)
                if result.status != 'succeeded':
                    self.abort(result.error_category or 'model_request_failed', result.status, result.possibly_incurred_usage)
                if result.usage:
                    input_tokens += result.usage['input_tokens']
                    output_tokens += result.usage['output_tokens']
                    if all_usage:
                        (self.logs_dir / 'usage.json').write_text(json.dumps({'input_tokens': input_tokens, 'output_tokens': output_tokens, 'total_tokens': input_tokens + output_tokens}))
                else:
                    all_usage = False
                try:
                    action = json.loads(result.output)
                except ValueError:
                    self.abort('invalid_action_json', possible=True)
            try:
                agent_actions.validate_action(action, task['family'])
            except ValueError:
                self.abort('invalid_action', possible=not scripted)
            if action['type'] == 'finish':
                break
            started = time.monotonic()
            observed = await self.perform(environment, action)
            try:
                agent_actions.append_trace(self.trace, action, {**observed, 'elapsed_ms': round((time.monotonic() - started) * 1000, 3)}, limits['max_steps'])
            except ValueError:
                self.abort('trace_budget_exhausted', possible=not scripted)
            self.save_trace()
        else:
            if not scripted or len(actions) > limits['max_steps']:
                self.abort('action_budget_exhausted', possible=not scripted)
        if not scripted and all_usage:
            context.n_input_tokens, context.n_output_tokens = input_tokens, output_tokens
        context.metadata = {'provenance': 'scripted' if scripted else 'local_ollama', 'harness_version': self.version()}
