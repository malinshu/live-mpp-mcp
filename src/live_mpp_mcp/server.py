"""Minimal MCP server over stdio (JSON-RPC 2.0).

Implements initialize, tools/list and tools/call with no dependencies, so
the skeleton runs anywhere Python does. Swap in the official `mcp` SDK
when transports beyond stdio are needed.
"""
from __future__ import annotations

import json
import sys
from datetime import date

from .model import Plan, Predecessor
from .mspdi import export_mspdi
from .preview import render_preview
from .scheduler import schedule, task_dates

TOOLS = [
    {"name": "create_plan", "description": "Start a new plan",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string"},
         "start_date": {"type": "string", "description": "YYYY-MM-DD"}}}},
    {"name": "add_task", "description": "Add a task to the plan",
     "inputSchema": {"type": "object", "required": ["name"], "properties": {
         "name": {"type": "string"},
         "duration_days": {"type": "number"},
         "predecessors": {"type": "array", "items": {"type": "object",
             "required": ["task_id"], "properties": {
                 "task_id": {"type": "integer"},
                 "type": {"type": "string", "enum": ["FS", "SS", "FF", "SF"]},
                 "lag_days": {"type": "number"}}}}}}},
    {"name": "update_task", "description": "Change a task's name, duration or predecessors",
     "inputSchema": {"type": "object", "required": ["task_id"], "properties": {
         "task_id": {"type": "integer"}, "name": {"type": "string"},
         "duration_days": {"type": "number"}}}},
    {"name": "list_tasks", "description": "List tasks with scheduled dates",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "schedule", "description": "Recalculate CPM dates and critical path",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "export_mspdi", "description": "Export Microsoft Project XML (.xml)",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "preview_gantt", "description": "Render an HTML Gantt preview",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "save_mpp", "description": "Save native .mpp via pymppwriter (experimental, needs template)",
     "inputSchema": {"type": "object", "required": ["path"], "properties": {
         "path": {"type": "string"}, "template_path": {"type": "string"}}}},
    {"name": "open_plan", "description": "Open a .mpp / MSPDI .xml / .xer file via MPXJ",
     "inputSchema": {"type": "object", "required": ["path"], "properties": {
         "path": {"type": "string"}}}},
]


class Server:
    def __init__(self) -> None:
        self.plan = Plan()
        self.mpxj = None  # MpxjSession when a .mpp file is open

    def _task_view(self, task) -> dict:
        start, finish = task_dates(self.plan, task)
        start = task.file_start or start
        finish = task.file_finish or finish
        return {"id": task.id, "name": task.name,
                "duration_days": task.duration_days,
                "start": start.isoformat(), "finish": finish.isoformat(),
                "outline_level": task.outline_level,
                "summary": task.is_summary,
                "file_start": task.file_start.isoformat() if task.file_start else None,
                "file_finish": task.file_finish.isoformat() if task.file_finish else None,
                "total_float_days": task.total_float,
                "critical": task.is_critical,
                "predecessors": [{"task_id": p.task_id, "type": p.type,
                                  "lag_days": p.lag_days}
                                 for p in task.predecessors]}

    def call(self, name: str, args: dict) -> object:
        if name == "create_plan":
            self.mpxj = None
            start = date.fromisoformat(args["start_date"]) if args.get("start_date") else date.today()
            self.plan = Plan(name=args.get("name", "Untitled plan"), start_date=start)
            return {"plan": self.plan.name, "start_date": start.isoformat()}
        if name == "add_task":
            preds = [Predecessor(task_id=p["task_id"], type=p.get("type", "FS"),
                                 lag_days=p.get("lag_days", 0.0))
                     for p in args.get("predecessors", [])]
            if self.mpxj is not None:
                self.plan = self.mpxj.add_task(
                    args["name"], args.get("duration_days", 1.0), preds)
                return self._task_view(self.plan.tasks[max(self.plan.tasks)])
            task = self.plan.add_task(args["name"], args.get("duration_days", 1.0), preds)
            schedule(self.plan)
            return self._task_view(task)
        if name == "update_task":
            if self.mpxj is not None:
                self.plan = self.mpxj.update_task(
                    args["task_id"], name=args.get("name"),
                    duration_days=args.get("duration_days"))
                return self._task_view(self.plan.tasks[args["task_id"]])
            task = self.plan.tasks[args["task_id"]]
            if "name" in args:
                task.name = args["name"]
            if "duration_days" in args:
                task.duration_days = args["duration_days"]
            schedule(self.plan)
            return self._task_view(task)
        if name in ("list_tasks", "schedule"):
            if self.mpxj is not None:
                self.plan = self.mpxj.reschedule()
            else:
                schedule(self.plan)
            return [self._task_view(t) for t in sorted(self.plan.tasks.values(), key=lambda t: t.id)]
        if name == "export_mspdi":
            return {"filename": "plan.xml", "content": export_mspdi(self.plan)}
        if name == "save_mpp":
            from .mpp_writer import save_mpp
            template = args.get("template_path") or (
                str(self.mpxj.path) if self.mpxj is not None else None)
            if not template:
                raise ValueError("template_path is required when no .mpp file is open")
            if self.mpxj is not None:
                self.plan = self.mpxj.reschedule()
            warnings = save_mpp(self.plan, args["path"], template)
            return {"path": args["path"], "warnings": warnings}
        if name == "open_plan":
            from .mpxj_import import MpxjSession
            self.mpxj = MpxjSession(args["path"])
            self.plan = self.mpxj.reschedule()
            return {"plan": self.plan.name,
                    "start_date": self.plan.start_date.isoformat(),
                    "tasks": [self._task_view(t) for t in
                              sorted(self.plan.tasks.values(), key=lambda t: t.id)]}
        if name == "preview_gantt":
            return {"filename": "preview.html", "content": render_preview(self.plan)}
        raise ValueError(f"unknown tool {name!r}")


def main() -> None:
    server = Server()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        method, msg_id = msg.get("method"), msg.get("id")
        if msg_id is None:
            continue  # notification
        try:
            if method == "initialize":
                result = {"protocolVersion": "2024-11-05",
                          "capabilities": {"tools": {}},
                          "serverInfo": {"name": "live-mpp-mcp", "version": "0.1.0"}}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = msg.get("params", {})
                value = server.call(params["name"], params.get("arguments", {}))
                result = {"content": [{"type": "text",
                                       "text": json.dumps(value, ensure_ascii=False)}]}
            else:
                raise ValueError(f"unknown method {method!r}")
            reply = {"jsonrpc": "2.0", "id": msg_id, "result": result}
        except Exception as exc:  # noqa: BLE001 - report to client
            reply = {"jsonrpc": "2.0", "id": msg_id,
                     "error": {"code": -32000, "message": str(exc)}}
        sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
