"""Pinned Harbor adapter for static, fully disconnected task containers."""
import asyncio
import json
import subprocess

from harbor.environments.docker.docker import DockerEnvironment
from harbor.models.task.config import NetworkMode

from .agent_runner import RUNTIME_ROOT, validate_isolation


class IsolatedDocker(DockerEnvironment):
    def __init__(self, *args, attempt_id, **kwargs):
        self.attempt_id = attempt_id
        kwargs['auto_mounting'] = False
        kwargs['mounts'] = []
        super().__init__(*args, **kwargs)
        # Static none networking needs no privileged egress-control sidecar.
        overlay = self.trial_paths.trial_dir / 'evalforge-policy.yaml'
        overlay.write_text((RUNTIME_ROOT / 'constraints.yaml').read_text() +
                           f'    labels:\n      evalforge.managed: "true"\n      evalforge.attempt: "{attempt_id}"\n')
        self.extra_docker_compose_paths.append(overlay)

    @staticmethod
    def _requires_egress_control(**_):
        return False

    @property
    def capabilities(self):
        return super().capabilities.model_copy(update={'disable_internet': True})

    async def _apply_network_policy(self, policy):
        if policy.network_mode != NetworkMode.NO_NETWORK:
            raise ValueError('EvalForge task containers cannot enable network access.')

    async def start(self, force_build):
        await super().start(force_build)
        result = await self._run_docker_compose_command(['ps', '-q', 'main'])
        identifier = result.stdout.strip()
        if not identifier:
            raise RuntimeError('Container identity is missing.')
        inspected = await asyncio.to_thread(subprocess.run, ['docker', 'inspect', identifier], capture_output=True, text=True, timeout=10, check=True)
        isolation = validate_isolation(json.loads(inspected.stdout)[0])
        (self.trial_paths.trial_dir / 'isolation.json').write_text(json.dumps(isolation))
