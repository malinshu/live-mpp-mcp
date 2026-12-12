# Architecture

## Goal

An agent edits a Microsoft Project plan through MCP tools and the user
sees the rescheduled Gantt chart immediately — no text-only answers, no
manual file round-trips.

## Layers

1. **File format + scheduling engine — MPXJ (LGPL)**
   MPXJ reads native `.mpp` files across Project versions and ships two CPM
   schedulers, `MicrosoftScheduler` and `PrimaveraScheduler`, which
   recalculate early/late dates and the critical path after an edit.
   Known limits: no resource leveling, schedule-from-start only, split
   tasks unsupported, results match Microsoft Project in most cases.

2. **MCP tools + live preview — this repo (MIT)**
   Tools: `create_plan`, `add_task`, `update_task`, `list_tasks`,
   `schedule`, `export_mspdi`, `preview_gantt`.
   v0.1 ships a dependency-free CPM scheduler for JSON-created plans;
   MPXJ becomes the engine for imported `.mpp` plans.

3. **Gantt rendering — Frappe Gantt (MIT)**
   Drag/resize, dependency arrows, milestones, day/week/month views.
   Critical tasks are highlighted. An editable task table and push-based
   live updates are planned on top.

## What is deliberately not included

- **ProjectLibre code.** ProjectLibre Desktop is CPAL-licensed (attribution,
  source availability, network-use clause). This repo interoperates with
  ProjectLibre through MSPDI XML only. A future ProjectLibre fork with an
  agent interface would be a separate CPAL repo communicating through
  files or a local API, keeping this MIT codebase clean.
- **Native `.mpp` writing (for now).** Open-source tools cannot save native
  `.mpp`; they export MSPDI `.xml`, which Microsoft Project opens and can
  save as `.mpp`. (`mppx` is not a real format; `mpx` is a discontinued
  1990s text format.) `pymppwriter` (MIT, alpha, template-and-patch) is
  the candidate for native write-back later.

## Edit loop

```
agent ──MCP tool call──▶ live-mpp-mcp ──recalculate──▶ CPM scheduler
                              │                              │
                              └──▶ Gantt preview (live) ◀────┘
                              └──▶ export_mspdi ──▶ plan.xml ──▶ MS Project / ProjectLibre
```
