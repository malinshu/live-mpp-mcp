"""Import and edit native .mpp plans via MPXJ + MicrosoftScheduler.

MPXJ is a Java library; the `mpxj` Python package bundles its jars and
talks to them through JPype, so a Java runtime (8+) must be installed and
JAVA_HOME set (or java on PATH). Install with: pip install "live-mpp-mcp[mpp]"

Imported plans keep their MPXJ ProjectFile alive in an MpxjSession.
Edits are applied to the Java tasks and rescheduled with MPXJ's
MicrosoftScheduler, a CPM engine that replicates Microsoft Project's
scheduling (calendars, constraints, summary rollups), then converted
back into our Plan model. On a real 204-task plan this reproduced every
task date in the file exactly.
"""
from __future__ import annotations

import glob
import os
from datetime import date
from pathlib import Path

from .model import Plan, Predecessor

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


def _to_date(value) -> date | None:
    if value is None:
        return None
    return date(value.getYear(), value.getMonthValue(), value.getDayOfMonth())


class MpxjSession:
    """A live MPXJ ProjectFile plus its converted Plan view."""

    def __init__(self, path: str | Path):
        _ensure_jvm()
        from org.mpxj.reader import UniversalProjectReader

        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(str(path))
        self.project = UniversalProjectReader().read(str(self.path))
        self._uid_by_task_id: dict[int, int] = {}
        self.plan: Plan = self._convert()

    # -- scheduling ----------------------------------------------------
    def reschedule(self) -> Plan:
        """Recalculate dates/critical path with MicrosoftScheduler."""
        from org.mpxj.cpm import MicrosoftScheduler

        props = self.project.getProjectProperties()
        MicrosoftScheduler().schedule(self.project, props.getStartDate())
        self.plan = self._convert()
        return self.plan

    # -- edits ----------------------------------------------------------
    def update_task(self, task_id: int, name: str | None = None,
                    duration_days: float | None = None) -> Plan:
        from org.mpxj import Duration, TimeUnit

        jt = self._java_task(task_id)
        if name is not None:
            jt.setName(name)
        if duration_days is not None:
            jt.setDuration(Duration.getInstance(float(duration_days), TimeUnit.DAYS))
        return self.reschedule()

    def add_task(self, name: str, duration_days: float = 1.0,
                 predecessors: list[Predecessor] | None = None) -> Plan:
        from org.mpxj import Duration, Relation, RelationType, TimeUnit

        jt = self.project.addTask()
        existing = list(self.project.getTasks())
        jt.setID(max(int(t.getID() or 0) for t in existing) + 1)
        jt.setUniqueID(max(int(t.getUniqueID() or 0) for t in existing) + 1)
        jt.setOutlineLevel(1)
        jt.setName(name)
        jt.setDuration(Duration.getInstance(float(duration_days), TimeUnit.DAYS))
        jt.setActualDuration(Duration.getInstance(0.0, TimeUnit.DAYS))
        jt.setRemainingDuration(Duration.getInstance(float(duration_days), TimeUnit.DAYS))
        for pred in predecessors or []:
            jt.addPredecessor(
                Relation.Builder()
                .predecessorTask(self._java_task(pred.task_id))
                .type(RelationType.valueOf(
                    {"FS": "FINISH_START", "SS": "START_START",
                     "FF": "FINISH_FINISH", "SF": "START_FINISH"}[pred.type]))
                .lag(Duration.getInstance(float(pred.lag_days), TimeUnit.DAYS)))
        return self.reschedule()

    def _java_task(self, task_id: int):
        uid = self._uid_by_task_id[task_id]
        return self.project.getTaskByUniqueID(uid)

    # -- conversion ------------------------------------------------------
    def _convert(self) -> Plan:
        props = self.project.getProjectProperties()
        plan = Plan(
            name=str(props.getName()) if props.getName() else self.path.stem,
            start_date=_to_date(props.getStartDate()) or date.today(),
        )
        java_tasks = [t for t in self.project.getTasks()
                      if t.getName() is not None and int(t.getID()) != 0]
        id_map: dict[int, int] = {}
        self._uid_by_task_id = {}
        for jt in java_tasks:
            duration = jt.getDuration()
            days = duration_to_days(float(duration.getDuration()),
                                    str(duration.getUnits())) if duration else 0.0
            task = plan.add_task(str(jt.getName()), days)
            task.progress = float(jt.getPercentageComplete() or 0)
            task.outline_level = int(jt.getOutlineLevel() or 1)
            task.is_summary = bool(jt.getSummary())
            task.is_critical = bool(jt.getCritical())
            slack = jt.getTotalSlack()
            if slack is not None:
                task.total_float = duration_to_days(
                    float(slack.getDuration()), str(slack.getUnits()))
            task.file_start = _to_date(jt.getStart())
            task.file_finish = _to_date(jt.getFinish())
            id_map[int(jt.getUniqueID())] = task.id
            self._uid_by_task_id[task.id] = int(jt.getUniqueID())

        for jt, task in zip(java_tasks,
                            sorted(plan.tasks.values(), key=lambda t: t.id)):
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


def open_plan(path: str | Path) -> Plan:
    """Read a .mpp / MSPDI .xml / Primavera .xer file into a Plan."""
    return MpxjSession(path).plan
