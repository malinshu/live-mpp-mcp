"""CPM scheduler: forward/backward pass on a working-day timeline.

This is the v0.1 engine. When MPXJ import lands, MPXJ's MicrosoftScheduler
becomes the engine for plans that come from .mpp files; this module remains
the dependency-free fallback and the reference for tests.
"""
from __future__ import annotations

from datetime import date, timedelta

from .model import Plan, Task


def _topo_order(plan: Plan) -> list[Task]:
    order: list[Task] = []
    state: dict[int, int] = {}  # 0=unvisited 1=in-stack 2=done

    def visit(task: Task) -> None:
        mark = state.get(task.id, 0)
        if mark == 2:
            return
        if mark == 1:
            raise ValueError(f"dependency cycle involving task {task.id}")
        state[task.id] = 1
        for pred in task.predecessors:
            if pred.task_id not in plan.tasks:
                raise ValueError(f"task {task.id} depends on missing task {pred.task_id}")
            visit(plan.tasks[pred.task_id])
        state[task.id] = 2
        order.append(task)

    for task in plan.tasks.values():
        visit(task)
    return order


def schedule(plan: Plan) -> Plan:
    order = _topo_order(plan)

    # Forward pass: earliest start/finish in working-day offsets.
    for task in order:
        start = 0.0
        for pred in task.predecessors:
            p = plan.tasks[pred.task_id]
            if pred.type == "FS":
                candidate = p.finish_offset + pred.lag_days
            elif pred.type == "SS":
                candidate = p.start_offset + pred.lag_days
            elif pred.type == "FF":
                candidate = p.finish_offset + pred.lag_days - task.duration_days
            elif pred.type == "SF":
                candidate = p.start_offset + pred.lag_days - task.duration_days
            else:
                raise ValueError(f"unknown dependency type {pred.type!r}")
            start = max(start, candidate)
        task.start_offset = start
        task.finish_offset = start + task.duration_days

    project_finish = max((t.finish_offset for t in order), default=0.0)

    # Backward pass: latest finish, total float, critical flag.
    successors: dict[int, list[tuple[Task, str, float]]] = {t.id: [] for t in order}
    for task in order:
        for pred in task.predecessors:
            successors[pred.task_id].append((task, pred.type, pred.lag_days))

    latest_finish: dict[int, float] = {}
    for task in reversed(order):
        lf = project_finish
        for succ, dep_type, lag in successors[task.id]:
            succ_ls = latest_finish[succ.id] - succ.duration_days
            if dep_type == "FS":
                candidate = succ_ls - lag
            elif dep_type == "SS":
                candidate = succ_ls - lag + task.duration_days
            elif dep_type == "FF":
                candidate = latest_finish[succ.id] - lag
            else:  # SF
                candidate = latest_finish[succ.id] - lag + task.duration_days
            lf = min(lf, candidate)
        latest_finish[task.id] = lf
        task.total_float = lf - task.finish_offset
        task.is_critical = abs(task.total_float) < 1e-9
    return plan


def offset_to_date(start: date, offset: float) -> date:
    """Convert a working-day offset to a calendar date (Mon-Fri calendar)."""
    # Roll a weekend start forward to Monday.
    while start.weekday() >= 5:
        start += timedelta(days=1)
    whole = int(offset)
    current = start
    remaining = whole
    while remaining > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            remaining -= 1
    return current


def task_dates(plan: Plan, task: Task) -> tuple[date, date]:
    start = offset_to_date(plan.start_date, task.start_offset)
    # Finish is exclusive in offset terms; show the last working day.
    finish_offset = max(task.start_offset, task.finish_offset - 1) \
        if task.duration_days > 0 else task.finish_offset
    finish = offset_to_date(plan.start_date, finish_offset)
    return start, finish
