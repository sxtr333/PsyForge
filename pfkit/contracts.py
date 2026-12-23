"""PsyForge v1. Shared types and the stable entry points for the six packages."""
from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Actor = Literal["mother", "self", "brother", "client", "psych"]
Branch = Literal["A", "B"]
Action = Literal["say", "ask", "offer", "disclose", "accept", "reject", "pass"]
Mood = Literal["ожидание", "тревога", "напряжение", "интерес",
               "удивление", "радость", "спокойствие"]
Slot = Literal["18:00", "19:00", "20:00", "21:00"]
Backend = Literal["mock", "ollama", "deepseek"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=110)]
NAMES = dict(mother="Мама", self="Я", brother="Брат", client="Клиент", psych="Психолог")
FIGURES = ("mother", "self", "brother")
ORDER = ("client", "psych", "self", "mother", "brother",
         "self", "mother", "brother", "client", "psych")
SLOTS = ("18:00", "19:00", "20:00", "21:00")


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False,
                              str_strip_whitespace=True, strict=True)


class Pose(Data):
    x: float = Field(ge=-3, le=3)
    z: float = Field(ge=-2, le=1.5)
    yaw: float = Field(ge=-180, le=180)
    mood: Mood


Positions = tuple[Pose, Pose, Pose]


class Case(Data):
    case_id: Short
    seed: int = Field(ge=0)
    mother_busy: Slot
    brother_busy: Slot
    start: Positions


class Decision(Data):
    action: Action
    slot: Slot | None
    line: Short
    mood: Mood
    dx: float = Field(ge=-0.6, le=0.6)
    dz: float = Field(ge=-0.6, le=0.6)
    yaw: float = Field(ge=-180, le=180)

    @model_validator(mode="after")
    def coherent(self) -> Decision:
        if (self.action in {"offer", "disclose", "accept", "reject"}) != (self.slot is not None):
            raise ValueError("slot must match action")
        if "\n" in self.line or "\r" in self.line:
            raise ValueError("one line per turn")
        return self


class Public(Data):
    tick: int = Field(ge=0, le=9)
    actor: Actor
    action: Action
    slot: Slot | None
    line: Short
    poses: Positions


class View(Data):
    tick: int = Field(ge=2, le=9)
    actor: Actor
    own_busy: Slot | None
    allowed: tuple[Action, ...] = Field(min_length=1)
    history: tuple[Public, ...]
    memory: tuple[Short, ...] = ()


class Prompt(Data):
    system: str = Field(min_length=1)
    user: str = Field(min_length=1)


class Route(Data):
    backend: Backend
    model: Short
    timeout_s: float = Field(default=60.0, gt=0, le=300)
    max_tokens: int = Field(default=256, ge=64, le=2048)


class Reply(Data):
    decision: Decision
    attempts: int = Field(ge=1, le=2)
    elapsed_ms: int = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


class Record(Data):
    branch: Branch
    public: Public
    raw: Decision
    source: Literal["intro", "mock", "ollama", "deepseek", "fallback"]
    flags: tuple[Short, ...] = ()


class Pair(Data):
    case: Case
    a: tuple[Record, ...]
    b: tuple[Record, ...]


class Failure(Exception):
    """Only a redacted short code, no response text or credentials."""
    def __init__(self, code: str, attempts: int = 0):
        self.code, self.attempts = code, attempts
        super().__init__(code)


class World(Protocol):
    def make_case(self, seed: int) -> Case: ...
    def opening(self, case: Case, branch: Branch) -> tuple[Record, Record]: ...
    def observe(self, case: Case, branch: Branch, past: tuple[Record, ...]) -> View: ...
    def apply(self, case: Case, branch: Branch, past: tuple[Record, ...],
              decision: Decision, source: str, flags: tuple[str, ...] = ()) -> Record: ...


class Roles(Protocol):
    def build(self, view: View) -> Prompt: ...
    def mock(self, view: View) -> Decision: ...


class Providers(Protocol):
    async def request(self, route: Route, prompt: Prompt, *, allow_cloud: bool,
                      max_attempts: int) -> Reply: ...


class Archive(Protocol):
    def export_session(self, pair: Pair) -> dict: ...
    def save(self, directory: Path, pair: Pair, metadata: dict) -> None: ...
    def load(self, directory: Path) -> Pair: ...


class Study(Protocol):
    def score(self, case: Case, records: tuple[Record, ...]) -> bool | None: ...
    def summarize(self, pairs: tuple[Pair, ...]) -> dict: ...
