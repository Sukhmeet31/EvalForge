from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


DIMENSIONS = ('correctness', 'instruction_following', 'clarity', 'helpfulness', 'tone')
Nonempty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Score = Annotated[int, Field(strict=True, ge=1, le=5)] | None


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Login(StrictModel):
    key: str = Field(min_length=1, max_length=256)


class Ratings(StrictModel):
    correctness: Score
    instruction_following: Score
    clarity: Score
    helpfulness: Score
    tone: Score


class PairRatings(StrictModel):
    A: Ratings
    B: Ratings


class Evidence(StrictModel):
    side: Literal['A', 'B']
    kind: Literal['passage', 'omission']
    note: Nonempty
    quote: str | None = Field(default=None, max_length=10000)
    start: int | None = Field(default=None, strict=True, ge=0)
    end: int | None = Field(default=None, strict=True, ge=0)

    @model_validator(mode='after')
    def validate_shape(self):
        if self.kind == 'passage':
            if not self.quote or self.start is None or self.end is None or self.end <= self.start:
                raise ValueError('Passage evidence needs a quote and a nonempty span.')
        elif any(value is not None for value in (self.quote, self.start, self.end)):
            raise ValueError('Omission evidence must not claim a passage span.')
        return self


class Submission(StrictModel):
    outcome: Literal['A', 'B', 'tie', 'insufficient_evidence']
    ratings: PairRatings
    evidence: list[Evidence] = Field(min_length=1, max_length=20)
    rationale: Nonempty
    request_id: str = Field(min_length=8, max_length=100)


DraftScore = Score | Literal['']


class DraftRatings(StrictModel):
    correctness: DraftScore = ''
    instruction_following: DraftScore = ''
    clarity: DraftScore = ''
    helpfulness: DraftScore = ''
    tone: DraftScore = ''


class DraftPairRatings(StrictModel):
    A: DraftRatings = Field(default_factory=DraftRatings)
    B: DraftRatings = Field(default_factory=DraftRatings)


class DraftData(StrictModel):
    outcome: Literal['A', 'B', 'tie', 'insufficient_evidence', ''] = ''
    ratings: DraftPairRatings = Field(default_factory=DraftPairRatings)
    evidence: list[Evidence] = Field(default_factory=list, max_length=20)
    rationale: str = Field(default='', max_length=5000)
    request_id: str | None = Field(default=None, min_length=8, max_length=100)


class Draft(StrictModel):
    data: DraftData = Field(default_factory=DraftData)


class Finalize(StrictModel):
    abandon_pending: bool = False
