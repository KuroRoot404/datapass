"""Data models for the content bank.

Pydantic checks every record when the JSON file is loaded: a missing field,
a wrong type or an unknown item type raises a clear ValidationError.
"""
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class Competency(BaseModel):
    name: str
    short: str


class Section(BaseModel):
    """A short lesson on one idea; the unit of remediation, retrieval and review."""
    id: str = Field(pattern=r"^[A-Z]+-L[1-4]-S\d\d$")
    comp: str
    level: int = Field(ge=1, le=4)
    course: str
    title: str
    objective: str
    body: str
    example: str
    keywords: List[str]


class Option(BaseModel):
    t: str                       # text shown to the learner
    ok: bool = False             # True only for the correct option
    mis: Optional[str] = None    # misconception id, for wrong options


class WrongValue(BaseModel):
    """A common wrong numeric answer and the misconception it reveals."""
    v: float
    mis: str
    tol: Optional[float] = None


class Item(BaseModel):
    id: str
    section: str
    role: Literal["practice", "transfer"]
    type: Literal["mcq", "num"]
    stem: str
    code: Optional[str] = None
    hint: Optional[str] = None
    options: Optional[List[Option]] = None   # mcq only
    answer: Optional[float] = None           # num only
    tol: Optional[float] = None
    wrong: List[WrongValue] = []


class Misconception(BaseModel):
    label: str
    section: str


class RubricElement(BaseModel):
    label: str
    re: str          # regular expression searched in the learner's text
    section: str


class RubricMisconception(BaseModel):
    re: str
    mis: str


class Task(BaseModel):
    """An interpretation task: the learner explains a statistical output in words."""
    id: str
    comp: str
    level: int = Field(ge=1, le=4)
    title: str
    output: str
    prompt: str
    elements: List[RubricElement]
    misconceptions: List[RubricMisconception]


class ContentBank(BaseModel):
    COMPS: Dict[str, Competency]
    LEVELS: Dict[str, str]
    SECTIONS: List[Section]
    MISCONCEPTIONS: Dict[str, Misconception]
    ITEMS: List[Item]
    TASKS: List[Task]
    SYNONYMS: Dict[str, List[str]]
