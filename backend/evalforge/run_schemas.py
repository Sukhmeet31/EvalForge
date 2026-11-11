from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from .schemas import DIMENSIONS, StrictModel

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Identifier = Annotated[str, StringConstraints(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')]
Text = Annotated[str, StringConstraints(max_length=10000)]


class Case(StrictModel):
    id: Identifier
    version: Label
    title: Label
    category: Label
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]
    context: Text = ''
    reference: Text = ''
    provenance: Label = 'owner_authored'


class Dataset(StrictModel):
    name: Label
    version: Label
    cases: list[Case] = Field(min_length=1, max_length=50)

    @model_validator(mode='after')
    def unique_cases(self):
        if len({c.id for c in self.cases}) != len(self.cases):
            raise ValueError('Case IDs must be unique within a dataset.')
        return self


class Anchors(StrictModel):
    label: Label
    description: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    anchors: dict[str, Label]

    @model_validator(mode='after')
    def anchored(self):
        if set(self.anchors) != {'1', '3', '5'}:
            raise ValueError('Rubric anchors must define 1, 3 and 5.')
        return self


class RubricVersion(StrictModel):
    version: Label
    dimensions: dict[str, Anchors]

    @model_validator(mode='after')
    def dimensions_match(self):
        if set(self.dimensions) != set(DIMENSIONS):
            raise ValueError('The five supported rubric dimensions are required.')
        return self


class CatalogCreate(StrictModel):
    kind: Literal['dataset', 'rubric']
    data: dict


class Configuration(StrictModel):
    id: Identifier
    name: Label
    provider: Literal['fixture', 'ollama']
    model: Annotated[str, StringConstraints(pattern=r'^[A-Za-z0-9][A-Za-z0-9._:/-]{0,149}$')]
    model_digest: Annotated[str, StringConstraints(pattern=r'^[a-f0-9]{64}$')] | None = None
    instructions: Annotated[str, StringConstraints(max_length=4000)] = ''
    temperature: float | None = Field(default=None, ge=0, le=2, allow_inf_nan=False)
    seed: int = Field(default=42, strict=True, ge=0, le=2147483647)
    think: bool = False

    @model_validator(mode='after')
    def fixture_model(self):
        if self.provider == 'fixture' and self.model not in {'precise', 'flawed'}:
            raise ValueError('Fixture models are precise or flawed.')
        if self.provider == 'ollama' and (not self.model_digest or ':cloud' in self.model.lower()):
            raise ValueError('Select an installed local Ollama model and its digest. Cloud models are not supported.')
        return self


class Limits(StrictModel):
    max_attempts: int = Field(strict=True, ge=1, le=400)
    max_output_tokens: int = Field(strict=True, ge=16, le=4096)
    request_timeout_seconds: int = Field(strict=True, ge=1, le=60)
    max_elapsed_seconds: int = Field(strict=True, ge=1, le=3600)


class ExperimentCreate(StrictModel):
    title: Label
    dataset_id: Identifier
    rubric_id: Identifier
    case_ids: list[Identifier] = Field(min_length=1, max_length=50)
    configurations: list[Configuration] = Field(min_length=2, max_length=2)
    repetitions: int = Field(default=1, strict=True, ge=1, le=3)
    limits: Limits
    request_id: Identifier
    confirm_live: bool = False

    @model_validator(mode='after')
    def validate_bounds(self):
        if len(set(self.case_ids)) != len(self.case_ids):
            raise ValueError('Select each case only once.')
        if len({c.id for c in self.configurations}) != 2:
            raise ValueError('Configuration IDs must be distinct.')
        providers = {c.provider for c in self.configurations}
        if len(providers) != 1:
            raise ValueError('Do not mix fixture and live outputs in one experiment.')
        if 'ollama' in providers and not self.confirm_live:
            raise ValueError('Confirm the live run and its limits before creating it.')
        if len(self.case_ids) * 2 * self.repetitions > self.limits.max_attempts:
            raise ValueError('The attempt limit is smaller than the scheduled run.')
        return self
