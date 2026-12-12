"""Experimental native .mpp write-back via pymppwriter (MIT, alpha).

pymppwriter is a template-and-patch writer: it needs a template .mpp
saved from Microsoft Project (ideally near-empty) and rewrites the
task/relation streams inside it. Install with:
pip install "live-mpp-mcp[mpp]"

Caveats, verified against a real 204-task plan: complex plans may lose
notes, resource rates/costs, baselines and timephased data, and the
outline hierarchy is normalised (levels may not jump). Always verify
the written file in Microsoft Project before relying on it; the MSPDI
XML export remains the reliable interchange path.
"""
from __future__ import annotations

import warnings
from datetime import datetime, time
from pathlib import Path

from .model import Plan
from .scheduler import schedule, task_dates


def _normalise_outline(tasks: list) -> None:
    prev = 0
    stack: dict[int, int] = {}
    for task in tasks:
        if task.outline_level > prev + 1:
            task.outline_level = prev + 1
        task.parent_uid = stack.get(task.outline_level - 1, 0) \
            if task.outline_level > 1 else 0
        stack[task.outline_level] = task.uid
        for level in [k for k in stack if k > task.outline_level]:
            del stack[level]
        prev = task.outline_level


def save_mpp(plan: Plan, path: str | Path, template_path: str | Path) -> list[str]:
    """Write plan as native .mpp using template_path as the template.

    Returns scheduling warnings from the writer (dates Microsoft Project
    is expected to move when it recalculates).
    """
    try:
        from pymppwriter import MppWriter, Project, Relation, Task
    except ImportError as exc:
        raise RuntimeError(
            'native .mpp writing needs: pip install "live-mpp-mcp[mpp]"'
        ) from exc
    if not Path(template_path).exists():
        raise FileNotFoundError(
            f"template not found: {template_path} "
            "(save a near-empty .mpp from Microsoft Project to use as template)")

    schedule(plan)
    tasks = []
    relations = []
    for task in sorted(plan.tasks.values(), key=lambda t: t.id):
        start, finish = task_dates(plan, task)
        start = task.file_start or start
        finish = task.file_finish or finish
        tasks.append(Task(
            uid=task.id + 1,  # uid 0/1 are reserved for the project summary
            name=task.name,
            start=datetime.combine(start, time(8, 0)),
            finish=datetime.combine(finish, time(17, 0)),
            duration_days=float(task.duration_days),
            outline_level=task.outline_level,
            percent_complete=int(task.progress),
        ))
        for pred in task.predecessors:
            relations.append(Relation(
                pred_uid=pred.task_id + 1, succ_uid=task.id + 1,
                type=pred.type, lag_days=float(pred.lag_days)))
    _normalise_outline(tasks)

    project = Project(
        title=plan.name,
        start=datetime.combine(plan.start_date, time(8, 0)),
        tasks=tasks, relations=relations,
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        MppWriter(str(template_path)).write(project, str(path))
    return [str(w.message) for w in caught]
