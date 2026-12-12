"""Render a standalone HTML Gantt preview (Frappe Gantt via CDN)."""
from __future__ import annotations

import html
import json

from .model import Plan
from .scheduler import schedule, task_dates


def render_preview(plan: Plan) -> str:
    schedule(plan)
    tasks = []
    for task in sorted(plan.tasks.values(), key=lambda t: t.id):
        start, finish = task_dates(plan, task)
        start = task.file_start or start
        finish = task.file_finish or finish
        tasks.append({
            "id": str(task.id),
            "name": task.name,
            "start": start.isoformat(),
            "end": finish.isoformat(),
            "progress": task.progress,
            "dependencies": ",".join(str(p.task_id) for p in task.predecessors),
            "custom_class": "critical" if task.is_critical else "",
        })
    title = html.escape(plan.name)
    data = json.dumps(tasks)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{title} — live-mpp-mcp preview</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/frappe-gantt/dist/frappe-gantt.css">
<style>.critical .bar {{ fill: #d9534f; }}</style></head>
<body><h1>{title}</h1><div id="gantt"></div>
<script src="https://cdn.jsdelivr.net/npm/frappe-gantt/dist/frappe-gantt.umd.js"></script>
<script>new Gantt("#gantt", {data}, {{ view_mode: "Week" }});</script>
</body></html>"""
