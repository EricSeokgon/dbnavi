# RFC-0034: Studio keyboard navigation and profile file selection

Status: implemented; local regression and exact feature-commit Reference CI verified (Unreleased).

Feature commit `c002693f197516fe9b7c307f6cf82a3446b8c02a` passed
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48492405725),
including Linux/Windows source Tk key events and the frozen EXE/ZIP. Subsequent
documentation and main commits require their own CI; integration is tracked in
[PR #86](https://github.com/EricSeokgon/dbnavi/pull/86).

## Purpose

The first Windows usability increment makes the existing read workspace easier
to navigate with a keyboard and gives profile file selection the same explicit
state/error handling as the existing launcher, SQL-file and CSV workflows.
It does not change the Core Read request contract.

## Behavior

| Shortcut | Action |
|---|---|
| F6 / Shift+F6 | Next / previous focusable control, including leaving multiline text |
| Ctrl+F6 / Ctrl+Shift+F6 | Next / previous workspace view; focus the selected view's notebook header |
| Ctrl+PageUp / Ctrl+PageDown | Previous / next SQL query tab, only from the SQL workspace |
| F1 / Keyboard button | Show the fixed shortcut guide |

- Navigation shortcuts only select a view or move focus. They never execute a
  query, grant model consent, accept a proposal, save a profile or send a request.
- Keyboard access covers the six workspace views and SQL query tabs. Changing a
  query tab uses the existing editor switch path, preserving its SQL, bindings,
  limits, local result and unsaved state. Busy/closed guards block view/query
  switching; focus-only movement remains available while a bounded task runs.
- Editable text keeps ordinary Tab input. A documented keyboard path moves focus
  out of multiline text; read-only review text remains reachable for inspection.
- Startup has an initial focus target; the workspace has keyboard help. Query
  execution and AI review confirmation remain explicit existing actions.
- Profile Browse accepts only the existing file fields that are editable for the
  current engine and scope. It rejects busy, closed or active-workspace states
  before opening a picker, then rechecks state and the captured form/selection
  after the modal picker returns. A stale selection does not modify the form.
- Cancellation preserves the form. Picker/path-resolution failures use fixed
  public guidance without disclosing exception text. A successful selection only
  edits an unsaved path field; it neither persists settings nor connects.

## Compatibility and boundaries

SQLite/JDBC source support and SQLite-only portable scope are unchanged. No
global Return-to-run binding, background connection, automatic model request,
new CLI switch, DPI-awareness API, installation or update mechanism is added.
Actual monitor scaling, native picker appearance, screen readers and user-device
accessibility require separate Windows checks; event-driven Tk checks must not
be described as completing those manual checks.

## Verification

Positive fixtures cover allowed SQLite/JDBC paths, keyboard view/query switching,
focus movement and preservation of edited SQL/results. Negative fixtures cover
unsupported fields/engines, busy/closed/workspace state, cancellation, dialog and
path failures, selection/form changes while modal, and no source/model dispatch.
The new navigation path must run with actual Tk in CI and in the frozen runtime
diagnostic. Full Python regression and the existing source/frozen Windows and
Java/PostgreSQL workflows remain required.

The diagnostic adds `tk_keyboard_navigation` to its ordered required checks.
The build verifier must reject reports missing that check. The report shape and
schema version stay unchanged; the verifier and diagnostic come from the same
source revision. Windows source CI also runs the existing launcher diagnostic,
so event handling is verified before and after freezing.

## Data and execution boundaries

Only explicitly selected local paths enter the unsaved connection form. No new
filesystem writer, remote endpoint, credential persistence or execution authority
is introduced. Existing reviewed execution, file protection and audit behavior
continue to own their respective operations.

## Binding references

The existing shared SQL editor is outside the query notebook's empty frames.
Use instance bindings before Tk's class bindings and call the existing explicit
editor switch operation; do not infer the intended query notebook from ancestry.
Bindings stay within one workspace and its current controls, with no `bind_all`.

- [Official Tk 8.6.15 Text bindings](https://github.com/tcltk/tk/blob/core-8-6-15/library/text.tcl)
- [Official Tk 8.6.15 notebook traversal](https://github.com/tcltk/tk/blob/core-8-6-15/library/ttk/notebook.tcl)
