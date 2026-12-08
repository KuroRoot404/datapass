"""Building blocks shared by every agent.

An Event is something that happened (a learner answered, asked a question...).
The orchestrator passes it to several agents in turn. Each agent reads the event and
the decisions taken by the agents before it, and returns its own Decision.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Event:
    kind: str                 # e.g. "answer_submitted"; see orchestrator.ROUTES for the full list
    learner: Optional[int]
    data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Decision:
    agent: str
    summary: str                                   # one line, shown in the Agents Center
    data: Dict[str, Any] = field(default_factory=dict)
    stop: bool = False                             # True = the orchestrator stops the chain here


@dataclass
class Context:
    """What the agents of one event share: the database, the content and earlier decisions."""
    con: Any
    content: Any
    event: Event
    decisions: Dict[str, Decision] = field(default_factory=dict)   # latest decision per agent
    history: List[Decision] = field(default_factory=list)          # every decision, in order

    def get(self, agent: str, key: str, default=None):
        d = self.decisions.get(agent)
        return d.data.get(key, default) if d else default


class Agent:
    """Base class. Subclasses set the four descriptive fields and implement handle()."""
    name = "base"
    title = "Base agent"
    role = ""
    implementation = "rules"
    tags: List[str] = []

    def handle(self, event: Event, ctx: Context) -> Decision:
        handler = getattr(self, "on_" + event.kind, None)
        if handler is None:
            return Decision(self.name, f"nothing to do for {event.kind}")
        return handler(event, ctx)

    def describe(self) -> dict:
        return {"name": self.name, "title": self.title, "role": self.role,
                "implementation": self.implementation, "tags": self.tags}
