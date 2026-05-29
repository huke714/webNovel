# UI Visual System

This is the product visual baseline for the immersive AI writing workbench.

## Style Keywords

- Quiet professional
- Dark first
- Editor-like
- Canvas focused
- Low contrast
- AI native, not AI noisy
- Long-session comfortable

## Color System

- `--bg`: app background, nearly black in dark mode.
- `--surface`: default page and panel surface.
- `--surface-soft`: sidebar and quiet navigation surface.
- `--surface-raised`: elevated controls and popovers.
- `--canvas-bg`: writing canvas background.
- `--card-bg`: default card surface with slight translucency.
- `--card-muted-bg`: secondary card surface for guidance and product flow.
- `--accent`: warm gold for primary actions and active states.
- `--success`, `--warn`, `--danger`: semantic feedback only, not decoration.

## Typography

- UI uses `--font-ui`, mapped to the sans stack.
- Long-form prose should prefer the serif stack when a reading mode needs it.
- Editor prose uses `--leading-editor` for comfortable long sessions.
- Labels and metadata use `--text-xs` or `--text-sm`; page titles use fluid sizing in page CSS.

## Spacing

- Use `--space-xs` through `--space-3xl`.
- Core writing surfaces should keep at least `--space-lg` padding.
- Dense controls can use `--space-xs` and `--space-sm`, but should not crowd the canvas.

## Shadows

- `--shadow-sm`: cards and low elevation.
- `--shadow-md`: menus and focused elevated surfaces.
- `--shadow-panel`: slide panes and hover-expanded sidebar.
- Avoid decorative glow. Shadows should communicate layer depth.

## Cards

- Cards use `--card-bg`, `--border`, `--radius-md`, and `--shadow-sm`.
- Guidance cards may use `--card-muted-bg`.
- Cards should hold one product intent: next step, status, form, or result.

## Panels

- Slide panes use `--shadow-panel` and `--motion-panel`.
- Default panel content should show readable conclusions first.
- Raw JSON, audits, mutation diffs, and gate internals belong in advanced sections.

## Sidebar

- Sidebar uses `--surface-soft` and width tokens from `tokens.css`.
- Active state uses `--active-fill` plus `--accent`.
- Collapse and hover expansion use `--motion-panel`; item hover uses `--motion-fast`.

## Motion

- `--motion-fast`: hover and small control feedback.
- `--motion-base`: normal state transitions.
- `--motion-panel`: sidebar and panel movement.
- Use `--ease-standard` by default. Motion should clarify state changes, not decorate.

