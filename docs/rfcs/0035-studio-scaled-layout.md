# RFC-0035: Font-aware Studio layout and reachable controls

Status: implemented and verified (Unreleased) on feature commit
`be25e983fad5fa5a10df33a878b5b0f814734a7e`. Actual Linux/Windows Tk,
frozen/final-ZIP diagnostics and both exact-commit CI workflows passed.
Local full regression: 555 tests, 542 passed, 13 existing environment skips,
no failures (22.028 seconds). Later commits/builds require their own checks.

## Problem

The ordinary Studio workspace sets a fixed 25-pixel Treeview row height while
using point-sized fonts. Startup, connection forms and workspace action rows use
fixed window dimensions, wrap lengths and unbroken horizontal button groups.
Larger fonts can outgrow rows and make actions inaccessible in smaller clients.

## Scope and behavior

- Measure the exact configured font for an ordinary-Studio namespaced Treeview
  style. Give rows enough height for its linespace and vertical padding. Do not
  change the global Treeview style used by the separate synthetic-change UI.
- Derive initial/minimum client dimensions from current Tk scaling, bounded by
  reported screen dimensions with reserved margins. This is screen-bounded
  sizing, not work-area or current-monitor placement detection.
- Reflow action/control groups by their actual requested sizes. Adapt label
  wrapping to allocated width without changing values, commands or enabled state.
- Keep oversized forms and notebook views reachable through local scroll areas.
  Focus traversal reveals the focused control; no global wheel/focus binding is
  installed. Existing editor/grid scrollbars retain their own behavior.
- Apply the layout to startup, profile management and the ordinary read workspace.
  Preserve every existing connection, consent, exact-review, busy/closed and
  file-protection boundary. Layout never saves, connects, reads or calls a model.
- Keep ordinary Tab editing and RFC-0034 keyboard navigation intact.

## Implemented layout components

`dbnavi/studio_layout.py` provides the measured `Studio.Treeview` style,
screen-bounded window sizing, `FlowRow` and width-aware explanatory labels.
`FlowRow` uses the controls' requested sizes, wraps without recreating them,
and preserves their parent, value, state and command. The namespaced tree style
leaves the separate synthetic-change UI's global style unchanged.

`dbnavi/studio_scroll.py` provides `ScrollArea`: an outer frame suitable for a
Notebook page, a canvas with two local scrollbars and a content frame. The body
is at least its configured minimum width and viewport size, and grows to its
requested height. Local focus bindings reveal a target after geometry settles;
position-only changes from manual scrolling do not undo the chosen viewport.
Resize callbacks are coalesced and canceled on destruction. The helper neither
uses `bind_all` nor replaces editor or tree mouse-wheel handling.

Startup uses a scrollable body; the profile manager scrolls the full right form,
including notes and actions. Ordinary workspace pages cover table details, SQL,
ERD relationship tables/navigation, AI, Performance and History. All existing
named controls and initial-focus behavior are retained. Resizing and focus
changes preserve fields, SQL/bindings/limits, query tabs, displayed results,
filters/sort order, SQL file/dirty state and AI consent/exact review. SQL files
and displayed-result CSV retain their explicit confirmation and protection
contracts. Layout does not invoke source/model/probe/save/picker operations.

## Compatibility

There is no new wire/CLI/model request, source/version change, or process-wide
Windows DPI-awareness API. Production code observes the existing Tk scale; it
does not set it. Mixed-DPI monitor transitions, native Windows scaling, native
file dialogs and screen-reader behavior remain separate device validation.
The synthetic-change operator and ERD canvas card typography are outside this
increment; ordinary ERD relationship tables and navigation controls are covered.

## Verification

Headless tests cover layout arithmetic, wrapping/scroll bounds, state preservation
and cleanup. Actual Tk diagnostics create a fresh root for each window at each
controlled scale, before constructing its fonts/widgets:

| Required runtime check | Tk pixels per point | Reference scale |
|---|---|---|
| `tk_layout_100` | `96/72` | 100% at 96 DPI |
| `tk_layout_125` | `120/72` | 125% at 120 DPI |
| `tk_layout_150` | `144/72` | 150% at 144 DPI |

These are synthetic Tk font/layout conditions relative to 96 DPI, not evidence
that Windows display scaling or process DPI awareness was changed. The product
never sets Tk scaling. The diagnostic restores each root's original scaling in
a finally block before destruction.

After checking screen-bounded initial sizing, diagnostics temporarily override
minimum sizes to request physical client rectangles up to: startup 700x400 and
620x360, profile manager 1000x660 and 960x620, workspace 1100x720 and 1000x660.
Each request is bounded by the window manager's reported maximum size, which
defaults to the screen and also constrains explicit geometry on Windows. The
diagnostic keeps that maximum and requires the resulting smaller rectangle;
it does not relax containment assertions. This size policy is confined to the
diagnostic. Checks compare full
critical control bounds against clipping ancestors after real focus events,
button requested sizes, and real tree item boxes against font linespace. Large
text/tree widgets must expose a useful area for their own scrolling. Before/after
snapshots retain edited values and action state. Source/model/probe/save/picker
dispatch is guarded throughout resize and focus operations.

Source and frozen runtime diagnostics require all three named cases. The portable
verifier rejects reports missing any case, alongside the existing required
`tk_keyboard_navigation` evidence. Existing full Python, Windows/frozen and
Java/PostgreSQL regressions remain required.

The exact feature commit passed [Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033083)
and [Java/PostgreSQL integration](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033293).
Windows Studio ran 317 tests (316 passed, one filesystem skip), and the Java-enabled
full suite ran 555 (552 passed, three Windows-only skips). Source and frozen
runtime reports include all three required layout cases and keyboard navigation.
The [feature ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033083/artifacts/16384935229)
contains 1,008 files and is 14,301,298 bytes; its SHA-256 is
`d137716ae1a40866e72e55f285acdd74e9b6a64739da8667a691ff3a5defe86b`.
The CI builder extracted and reran the final archive, and its digest matches the
artifact API. This evidence belongs to that feature revision; RFC-0033/0034 ZIPs
and later builds keep their own provenance. Native Windows 125%/150% configuration,
mixed-DPI monitor transitions, native dialogs and screen-reader usability remain
separate device checks even after synthetic cases pass.

## Primary references

- [Tk 8.6.15 scaling contract](https://github.com/tcltk/tk/blob/core-8-6-15/doc/tk.n)
- [Font metrics](https://github.com/tcltk/tk/blob/core-8-6-15/doc/font.n)
- [Treeview row height](https://github.com/tcltk/tk/blob/core-8-6-15/doc/ttk_treeview.n)
- [Window pixel dimensions](https://github.com/tcltk/tk/blob/core-8-6-15/doc/winfo.n)
- [Window-manager size limits](https://github.com/tcltk/tk/blob/core-8-6-15/doc/wm.n)
