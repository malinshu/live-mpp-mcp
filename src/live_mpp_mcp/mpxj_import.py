"""Import native .mpp (and other MPXJ formats) via MPXJ.

MPXJ is a Java library; the `mpxj` Python package bundles its jars and
talks to them through JPype, so a Java runtime (8+) must be installed and
JAVA_HOME set (or java on PATH). Install with: pip install "live-mpp-mcp[mpp]"

Scheduling note: MPXJ also ships MicrosoftScheduler, a CPM engine that
replicates Microsoft Project's scheduling. v0.2 imports the plan into our
model and reschedules with the built-in scheduler; wiring MicrosoftScheduler
in as the engine for imported plans is the next step.
"""
from __future__ import annotations

import glob
import os
from datetime import date
from pathlib import Path

from .model import Plan, Predecessor, Task

# Convert an MPXJ duration to working days (8h day, 5d week, 20d month).
_UNIT_TO_DAYS = {
    "m": 1 / 480, "h": 1 / 8, "d": 1.0, "w": 5.0, "mo": 20.0, "y": 240.0,
    "em": 1 / 1440, "eh": 1 / 24, "ed": 1.0, "ew": 7 / 5, "emo": 20.0,
    "ey": 240.0, "%": 0.0, "e%": 0.0,
}


def duration_to_days(value: float, unit: str) -> float:
    return value * _UNIT_TO_DAYS.get(unit, 1.0)


def _ensure_jvm() -> None:
    try:
        import jpype
        import jpype.imports  # noqa: F401
        import mpxj
    except ImportError as exc:
        raise RuntimeError(
            "MPXJ import needs the optional dependencies: "
            'pip install "live-mpp-mcp[mpp]" and a Java runtime (8+)'
        ) from exc
    if jpype.isJVMStarted():
        return
    lib_dir = os.path.join(os.path.dirname(mpxj.__file__), "lib")
    jars = glob.glob(os.path.join(lib_dir, "*.jar"))
    if not jars:
        raise RuntimeError(f"no MPXJ jars found in {lib_dir}")
    try:
        jpype.startJVM(classpath=jars)
    except Exception as exc:
        raise RuntimeError(
            "could not start a JVM for MPXJ; install a Java runtime (8+) "
            "and set JAVA_HOME"
        ) from exc


def open_plan(path: str | Path) -> Plan:
    """Read a .mpp / MSPDI .xml / Primavera .xer file into a Plan."""
    _ensure_jvm()
    from org.mpxj.reader import UniversalProjectReader

    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(str(path))
    project = UniversalProjectReader().read(str(path))
    props = project.getProjectProperties()
    start = props.getStartDate()
    plan = Plan(
        name=str(props.getName()) if props.getName() else path.stem,
        start_date=date(start.getYear(), start.getMonthValue(), start.getDayOfMonth())
        if start else date.today(),
    )

    # First pass: tasks. Skip the ID-0 project summary row.
    id_map: dict[int, int] = {}  # MPXJ unique ID -> our task ID
    java_tasks = [t for t in project.getTasks()
                  if t.getName() is not None and int(t.getID()) != 0]
    for jt in java_tasks:
        duration = jt.getDuration()
        days = duration_to_days(float(duration.getDuration()),
                                str(duration.getUnits())) if duration else 0.0
        task = plan.add_task(str(jt.getName()), days)
        task.progress = float(jt.getPercentageComplete() or 0)
        task.outline_level = int(jt.getOutlineLevel() or 1)
        task.is_summary = bool(jt.getSummary())
        for attr, getter in (("file_start", jt.getStart), ("file_finish", jt.getFinish)):
            value = getter()
            if value is not None:
                setattr(task, attr, date(value.getYear(), value.getMonthValue(),
                                         value.getDayOfMonth()))
        id_map[int(jt.getUniqueID())] = task.id

    # Second pass: predecessors (MPXJ relation types are already FS/SS/FF/SF).
    for jt, task in zip(java_tasks, sorted(plan.tasks.values(), key=lambda t: t.id)):
        for rel in jt.getPredecessors():
            pred_uid = int(rel.getPredecessorTask().getUniqueID())
            if pred_uid not in id_map:
                continue
            lag = rel.getLag()
            lag_days = duration_to_days(float(lag.getDuration()),
                                        str(lag.getUnits())) if lag else 0.0
            task.predecessors.append(Predecessor(
                task_id=id_map[pred_uid], type=str(rel.getType()),
                lag_days=lag_days))
    return plan
