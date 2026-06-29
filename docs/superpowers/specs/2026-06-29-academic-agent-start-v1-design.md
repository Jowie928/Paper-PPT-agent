# Academic Agent Start V1 Design

**Goal:** Make the academic multi-agent runtime startable from the normal app API and frontend, not only from demos or internal tests.

**Scope**
- Add a small dedicated academic-agent launch API for text workflows: `paper_summary`, `literature_review`, and `paper_qa`.
- Reuse the existing academic coordinator, workflow registry, session manager, scheduler, websocket progress events, trace, eval, and run report.
- Add a compact frontend entry in the current generation workspace. It should start an academic agent run and open the existing result/report page.

**Architecture**
- The coordinator/registry remains the extension point for future academic workflows.
- The API creates a normal job record, then schedules `run_academic_workflow`.
- The first UI keeps the boundary light: it is a launch panel, not a new dashboard.

**Runtime Modes**
- `external_api`: uses the configured provider/model/api key and the existing role harness.
- `local_demo`: uses the fake role runner for quick local validation and interview demos. This mode is explicitly named demo so it is not confused with production execution.

**Non-Goals**
- No new workflow platform.
- No PDF report export.
- No heavy frontend run-management screen.
- No MCP/tool marketplace work in this slice.
