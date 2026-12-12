from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Predecessor:
    task_id: int
    type: str = "FS"  # FS, SS, FF, SF
    lag_days: float = 0.0


@dataclass
class Task:
    id: int
    name: str
    duration_days: float = 1.0
    predecessors: list[Predecessor] = field(default_factory=list)
    progress: float = 0.0  # 0..100
    outline_level: int = 1
    is_summary: bool = False
    # Dates as stored in the source file, when imported. Preferred for
    # display until MicrosoftScheduler drives rescheduling of imports.
    file_start: date | None = None
    file_finish: date | None = None
    # filled by scheduler, in working-day offsets from project start
    start_offset: float = 0.0
    finish_offset: float = 0.0
    total_float: float = 0.0
    is_critical: bool = False

    @property
    def is_milestone(self) -> bool:
        return self.duration_days == 0


@dataclass
class Plan:
    name: str = "Untitled plan"
    start_date: date = field(default_factory=date.today)
    tasks: dict[int, Task] = field(default_factory=dict)

    def add_task(self, name: str, duration_days: float = 1.0,
                 predecessors: list[Predecessor] | None = None) -> Task:
        task_id = max(self.tasks, default=0) + 1
        task = Task(id=task_id, name=name, duration_days=duration_days,
                    predecessors=predecessors or [])
        self.tasks[task_id] = task
        return task
