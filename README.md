# live-mpp-mcp

MCP server for live editing Microsoft Project plans (`.mpp`) with a visual
Gantt preview. An agent edits the plan through MCP tools; you see the
rescheduled Gantt chart immediately.

> Status: early skeleton (v0.1). The plan model, CPM scheduler, MSPDI XML
> export and Gantt preview work today. Native `.mpp` import via MPXJ and
> write-back of native `.mpp` are on the roadmap below.

## Why

Existing MS Project MCP servers answer questions about a schedule in text.
`live-mpp-mcp` focuses on the editing loop:

1. Open a plan (`.mpp`, MSPDI `.xml`, or JSON).
2. Ask the agent to change it: "delay task 3 by a week", "add a milestone
   after testing", "link design → build".
3. The schedule is recalculated (critical path, float, working-day calendar)
   and the Gantt preview updates.
4. Export MSPDI XML that Microsoft Project, ProjectLibre and GanttProject
   can open, then save as `.mpp` from Project if a native file is required.

## Architecture

| Layer | Source | License |
| --- | --- | --- |
| `.mpp` reading, task model, CPM scheduling (`MicrosoftScheduler`) | [MPXJ](https://www.mpxj.org/) | LGPL |
| MCP tools, live preview, editing logic | this repo | MIT |
| Gantt rendering | [Frappe Gantt](https://github.com/frappe/gantt) | MIT |

ProjectLibre code is **not** included. ProjectLibre is CPAL-licensed; this
project only interoperates with it through MSPDI XML files. If a
ProjectLibre fork is ever needed, it will live in a separate CPAL repo and
talk to this server through files or a local API.

Known scheduling limits inherited from MPXJ's `MicrosoftScheduler`: no
resource leveling, scheduling from the project start date only, split tasks
are not handled correctly, and results match Microsoft Project in most but
not all cases.

## Tools

- `create_plan` — start a new plan with a start date
- `add_task` — add a task (name, duration in working days, predecessors)
- `update_task` — change name, duration or predecessors
- `list_tasks` — list tasks with scheduled dates and critical flag
- `schedule` — recalculate CPM dates, float and critical path
- `export_mspdi` — export Microsoft Project XML (`.xml`)
- `preview_gantt` — render an HTML Gantt preview
- `save_mpp` — save native `.mpp` via pymppwriter (experimental;
  needs a template `.mpp` saved from Microsoft Project)
- `open_plan` — open a `.mpp` / MSPDI `.xml` / `.xer` file via MPXJ
  (needs `pip install "live-mpp-mcp[mpp]"` and a Java runtime, JAVA_HOME set)

## Quick start

```bash
pip install -e .
live-mpp-mcp            # MCP server over stdio
python -m pytest        # tests
```

Example MCP client configuration:

```json
{
  "mcpServers": {
    "live-mpp-mcp": { "command": "live-mpp-mcp" }
  }
}
```

## Roadmap

- [x] Import native `.mpp` via MPXJ (`mpxj` Python package + JVM)
- [x] Use MPXJ `MicrosoftScheduler` as the engine for imported plans
  (edits to imported plans reschedule with calendars/constraints;
  verified on a real 204-task plan: all file dates reproduced exactly)
- [ ] Live preview server with push updates (edit → browser updates, no refresh)
- [ ] Editable task table next to the Gantt chart
- [ ] Resource assignments, calendars with holidays, baselines
- [x] Native `.mpp` write-back via `pymppwriter` (experimental,
  template-and-patch; verify in Microsoft Project before relying on it)

## License

MIT. MPXJ and other dependencies keep their own licenses.
