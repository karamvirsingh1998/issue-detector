from pydantic import BaseModel, Field
from typing import List, Optional, Literal


Priority = Literal['P0', 'P1', 'P2', 'P3']


class IssueExtract(BaseModel):
    title: str = Field(...)
    category: str = Field(default="bug")
    priority: Priority = Field(default="P2")
    impact: Optional[str] = None
    components: List[str] = Field(default_factory=list)
    environment: Optional[str] = None
    steps: List[str] = Field(default_factory=list)
    expected: Optional[str] = None
    actual: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class DuplicateCandidate(BaseModel):
    system: Literal['local', 'linear']
    id: str
    url: Optional[str] = None
    title: str
    score: float
    snippet: Optional[str] = None


class AnalyzeIssueResponse(BaseModel):
    classification: Literal['issue'] = 'issue'
    extracted: IssueExtract
    generated_description: str
    duplicates: List[DuplicateCandidate] = Field(default_factory=list)
    confidence: float = 0.0
    degraded: bool = False


class AnalyzeNotIssueResponse(BaseModel):
    classification: Literal['not_issue'] = 'not_issue'
    reason: str


class AnalyzeRequest(BaseModel):
    requirement: str
