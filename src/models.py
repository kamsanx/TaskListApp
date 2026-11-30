from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional


@dataclass
class User:
    id: Optional[int]
    username: str
    password: str = ""


@dataclass
class Task:
    id: Optional[int]
    title: str
    description: str = ""
    deadline: Optional[date] = None
    status: str = "В работе"
    subtasks: list[dict[str, Any]] = field(default_factory=list)
    user_id: Optional[int] = None