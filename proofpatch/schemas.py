"""Validate the data crossing the browser boundary without coercing user input."""
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)


class RunRequest(Record):
    case_id: Literal["all","boolean-option","path-diagnostic","wrapped-help","empty-default","completion-name"]="all"
    mode: Literal["lexical","sie","replay","agent"]="sie"
    paused: bool=False


class Control(Record):
    action: Literal["pause","step","resume"]


class Review(Record):
    case_id: Literal["boolean-option","path-diagnostic","wrapped-help","empty-default","completion-name"]
    decision: Literal["approve","reject"]
    patch_sha256: str=Field(pattern=r"^[a-f0-9]{64}$")
    note: str=Field(default="",max_length=800)


class IntakeRequest(Record):
    text: str=Field(min_length=1,max_length=18000)
    mode: Literal["sie","local"]="local"


class Citation(Record):
    field: str
    line: int=Field(ge=1)
    quote: str


class Frame(Record):
    file: str
    line: int=Field(ge=0)
    function: str
    evidence_line: int=Field(ge=1)


class Incident(Record):
    test: Optional[str]
    exception: Optional[str]
    message: Optional[str]
    frames: list[Frame]
    confidence: float=Field(ge=0,le=1)
    citations: list[Citation]
    status: Literal["ready","ask","abstain"]
    reason: str
    mode: Literal["sie","local"]
