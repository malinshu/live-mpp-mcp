"""Export a plan as Microsoft Project XML (MSPDI).

The resulting .xml file opens in Microsoft Project, ProjectLibre and
GanttProject. There is no .mppx format; MSPDI files use the .xml suffix.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, time

from .model import Plan
from .scheduler import schedule, task_dates

NS = "http://schemas.microsoft.com/project"
ET.register_namespace("", NS)

_DEP_TYPE = {"FF": 0, "FS": 1, "SF": 2, "SS": 3}


def _sub(parent: ET.Element, tag: str, text: object) -> ET.Element:
    el = ET.SubElement(parent, f"{{{NS}}}{tag}")
    el.text = str(text)
    return el


def _dt(d) -> str:
    return datetime.combine(d, time(8, 0)).isoformat()


def export_mspdi(plan: Plan) -> str:
    schedule(plan)
    root = ET.Element(f"{{{NS}}}Project")
    _sub(root, "Name", plan.name)
    _sub(root, "StartDate", _dt(plan.start_date))
    _sub(root, "MinutesPerDay", 480)
    _sub(root, "MinutesPerWeek", 2400)
    _sub(root, "DaysPerMonth", 20)

    tasks_el = ET.SubElement(root, f"{{{NS}}}Tasks")
    for task in sorted(plan.tasks.values(), key=lambda t: t.id):
        start, finish = task_dates(plan, task)
        t = ET.SubElement(tasks_el, f"{{{NS}}}Task")
        _sub(t, "UID", task.id)
        _sub(t, "ID", task.id)
        _sub(t, "Name", task.name)
        _sub(t, "Start", _dt(start))
        _sub(t, "Finish", _dt(finish))
        hours = task.duration_days * 8
        _sub(t, "Duration", f"PT{hours:g}H0M0S")
        _sub(t, "Milestone", 1 if task.is_milestone else 0)
        _sub(t, "PercentComplete", int(task.progress))
        _sub(t, "Critical", 1 if task.is_critical else 0)
        for pred in task.predecessors:
            link = ET.SubElement(t, f"{{{NS}}}PredecessorLink")
            _sub(link, "PredecessorUID", pred.task_id)
            _sub(link, "Type", _DEP_TYPE[pred.type])
            _sub(link, "LinkLag", int(pred.lag_days * 4800))  # tenths of a minute
            _sub(link, "LagFormat", 7)  # days

    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=True)
