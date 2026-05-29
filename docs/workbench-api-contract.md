# Workbench UI to API Contract

This document is the working contract between the immersive writing workbench UI and the API layer. It keeps product panels tied to stable endpoints, response shapes, error expectations, and long-running behavior.

## Contract Rules

- UI panels should call one product intent, not several competing AI actions.
- Long-running AI actions should either stream progress or expose an operation id.
- Errors should be displayable without parsing raw backend text.
- Shared schemas in `packages/shared` and `packages/shared-ts` should remain the source of truth for durable payloads.
- Debug-only data such as raw JSON, gate internals, mutation diffs, and audit trails should stay behind an advanced view.

## Panel Contracts

### Bookshelf

- UI: `apps/web/src/app/(workbench)/page.tsx`
- Reads: `GET /books`
- Writes: `POST /books`
- Expected schemas: `BookCreate`, `BookOut`
- Product state: synchronous
- Gaps: creation can open onboarding, but onboarding progress is not represented as a persisted operation.

### Writing Canvas

- UI: `apps/web/src/app/(workbench)/books/[id]/page.tsx`
- Reads: `GET /books/{book_id}/chapters`, `GET /chapters/{chapter_id}`
- Writes: `PATCH /chapters/{chapter_id}`, `POST /books/{book_id}/outline/chapters`, `POST /chapters/{chapter_id}/outline/sync-from-content`
- Streams: `POST /chapters/{chapter_id}/generate`, `POST /chapters/{chapter_id}/regenerate`
- Expected schemas: `Chapter`, `ChapterUpdateOut`, `ChapterGenerateResult`
- Product state: generation streams `token`, `done`, and `error`
- Gaps: SSE `error` events are message-only; gate failures should include structured `issues` and `repair_hints`.

### Copilot

- UI: `CopilotBar`, `FloatingToolbar`, `useCopilotStream`
- Active trigger: continue writing from `CopilotBar`
- Context trigger: rewrite, expand, polish, diagnose from selected text toolbar
- Expected behavior: one persistent AI input, contextual toolbar only after selection
- Gaps: no operation history endpoint for previous Copilot runs.

### Chapter Health Pane

- UI: `ChapterHealthPane`, `useChapterHealth`
- Writes: `POST /authoring/chapters/{chapter_id}/diagnosis`, `POST /authoring/chapters/{chapter_id}/continuity`
- Expected schemas: should align with `DiagnosisReportOut` and continuity snapshot data
- Product state: synchronous long-running checks
- Gaps: authoring facade returns dict payloads instead of strict shared schemas; diagnosis and continuity history are saved but not queryable.

### Foreshadow Pane

- UI: `ForeshadowPane`
- Reads: `GET /books/{book_id}/foreshadowing`
- Writes: `POST /books/{book_id}/foreshadowing`, `PATCH /books/{book_id}/foreshadowing/{foreshadowing_id}`, `DELETE /books/{book_id}/foreshadowing/{foreshadowing_id}`
- Expected schemas: `ForeshadowingCreate`, `ForeshadowingUpdate`, `ForeshadowingOut`
- Product state: synchronous
- Gaps: no recommendation endpoint for “which伏笔 should be planted or resolved next”.

### Narrative Pane

- UI: `NarrativePane`, `NarrativeStatePanel`
- Reads: `GET /books/{book_id}/narrative-state`
- Writes: `POST /books/{book_id}/narrative-state/rebuild`, `POST /chapters/{chapter_id}/scene-plan/rebuild`, `POST /chapters/{chapter_id}/beat-plan/rebuild`, `POST /chapters/{chapter_id}/consistency-gate/run`, `POST /chapters/{chapter_id}/state-mutation/preview`, `POST /chapters/{chapter_id}/state-mutation/apply`
- Expected schemas: `NarrativeStateOverviewOut`, `NarrativeRebuildOut`, `ScenePlanOut`, `BeatPlanOut`, `ConsistencyGateReportOut`
- Product state: synchronous long-running actions
- Gaps: should move rebuilds and mutation application behind advanced mode with operation status and history.

### Structure Page

- UI: `apps/web/src/app/(workbench)/books/[id]/structure/page.tsx`, `OutlinePlanPanel`, `OutlineCatalogEditor`
- Reads: `GET /books/{book_id}/outline/plan`, `GET /books/{book_id}/chapters`
- Writes: `POST /books/{book_id}/outline/generate`, `POST /books/{book_id}/outline/plan/build`, `POST /books/{book_id}/outline/plan/steps/{step_index}/generate`, `POST /books/{book_id}/outline/chapters/ensure-slots`
- Expected schemas: `OutlineGenerateRequest`, `OutlineGenerateOut`, `OutlinePlanBuildRequest`, `OutlinePlanOut`, `OutlinePlanStepGenerateOut`
- Product state: synchronous long-running actions
- Gaps: destructive replacement still relies on browser confirm; staged generation should expose operation progress.

### Bible Page

- UI: `apps/web/src/app/(workbench)/books/[id]/bible/page.tsx`
- Reads: `GET /books/{book_id}/world`
- Writes: `POST /books/{book_id}/world/generate`, `PATCH /books/{book_id}/world`, `POST /books/{book_id}/characters/bootstrap`, `POST /books/{book_id}/style/bootstrap`
- Expected schemas: world setting payload, character roster, style profile
- Product state: synchronous long-running actions
- Gaps: character create/update/delete and setting version diff are not available.

### Export

- UI: `ExportMenu`
- Downloads: `GET /books/{book_id}/export`, `GET /books/{book_id}/export-outline`
- Expected behavior: `Content-Disposition` filename preferred; fallback filename in UI
- Product state: synchronous download
- Gaps: export history is not tracked.

## Error Envelope Target

Future API errors should converge on:

```json
{
  "code": "narrative_gate_blocked",
  "message": "本章与前文状态冲突",
  "details": {},
  "issues": [],
  "repair_hints": []
}
```

The same shape should be available through normal HTTP responses and SSE `error` events.

## Long Task Target

Future long-running actions should return or emit:

- `operation_id`
- `status`: `queued`, `running`, `completed`, `failed`, `cancelled`
- `progress`: numeric percentage or current step label
- `result_ref`: stable resource id when complete
- `error`: the standard error envelope when failed

