from typing import Literal

from pydantic import Field, model_validator

from .run_schemas import Identifier, Label, StrictModel


class AgentConfiguration(StrictModel):
    id: Identifier
    name: Label
    provider: Literal['scripted', 'ollama']
    model: str = Field(min_length=1, max_length=150, pattern=r'^[A-Za-z0-9][A-Za-z0-9._:/-]*$')
    model_digest: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    instructions: str = Field(default='', max_length=12000)
    temperature: float | None = Field(default=None, ge=0, le=2, allow_inf_nan=False)
    seed: int = Field(default=42, strict=True, ge=0, le=2147483647)
    think: Literal[False] = False
    max_output_tokens: int = Field(default=1024, strict=True, ge=16, le=4096)

    @model_validator(mode='after')
    def supported_model(self):
        if self.provider == 'scripted' and self.model not in {'reference', 'alternative', 'incorrect'}:
            raise ValueError('Select a repository scripted profile.')
        if self.provider == 'ollama' and (not self.model_digest or ':cloud' in self.model.lower()):
            raise ValueError('Select an installed local Ollama model and digest; cloud entries are excluded.')
        return self


class AgentLimits(StrictModel):
    max_attempts: int = Field(default=120, strict=True, ge=1, le=120)
    max_steps: int = Field(default=20, strict=True, ge=1, le=40)
    tool_timeout_seconds: int = Field(default=15, strict=True, ge=5, le=30)
    agent_timeout_seconds: int = Field(default=120, strict=True, ge=15, le=300)
    max_elapsed_seconds: int = Field(default=3600, strict=True, ge=30, le=7200)


class AgentRunCreate(StrictModel):
    title: Label
    task_ids: list[Identifier] = Field(min_length=1, max_length=10)
    configurations: list[AgentConfiguration] = Field(min_length=2, max_length=2)
    repetitions: int = Field(default=1, strict=True, ge=1, le=3)
    limits: AgentLimits = Field(default_factory=AgentLimits)
    request_id: Identifier
    confirm_live: bool = False

    @model_validator(mode='after')
    def bounds(self):
        if len(set(self.task_ids)) != len(self.task_ids) or len({c.id for c in self.configurations}) != 2:
            raise ValueError('Task and configuration identifiers must be distinct.')
        providers = {c.provider for c in self.configurations}
        if len(providers) != 1:
            raise ValueError('Do not mix scripted and live agents in one run.')
        if providers == {'ollama'} and not self.confirm_live:
            raise ValueError('Confirm live execution and limits before queuing it.')
        if len(self.task_ids) * 2 * self.repetitions > self.limits.max_attempts:
            raise ValueError('The attempt budget is smaller than the requested run.')
        return self
