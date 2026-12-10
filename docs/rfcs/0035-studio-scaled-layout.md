# RFC-0035: Font-aware Studio layout and reachable controls

Status: implemented (Unreleased); actual Tk/source/frozen and exact-commit CI
validation pending. Local full regression: 555 tests, 542 passed, 13 existing
environment skips, no failures (22.160 seconds).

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
minimum sizes to test explicit physical client rectangles: startup 700x400 and
620x360, profile manager 1000x660 and 960x620, workspace 1100x720 and 1000x660.
This forced size policy is confined to the diagnostic. Checks compare full
critical control bounds against clipping ancestors after real focus events,
button requested sizes, and real tree item boxes against font linespace. Large
text/tree widgets must expose a useful area for their own scrolling. Before/after
snapshots retain edited values and action state. Source/model/probe/save/picker
dispatch is guarded throughout resize and focus operations.

Source and frozen runtime diagnostics require all three named cases. The portable
verifier rejects reports missing any case, alongside the existing required
`tk_keyboard_navigation` evidence. Existing full Python, Windows/frozen and
Java/PostgreSQL regressions remain required.

Local headless/full regression is recorded above; actual Tk, Windows source,
frozen EXE and final-ZIP execution of this increment is pending. Record the exact
tested feature commit, CI runs and new artifact hashes before marking those
checks complete. RFC-0033/0034 ZIPs retain their original artifact provenance and
are not evidence of the RFC-0035 layout. Native Windows 125%/150% configuration,
mixed-DPI monitor transitions, native dialogs and screen-reader usability remain
separate device checks even after synthetic cases pass.

## Primary references

- [Tk 8.6.15 scaling contract](https://github.com/tcltk/tk/blob/core-8-6-15/doc/tk.n)
- [Font metrics](https://github.com/tcltk/tk/blob/core-8-6-15/doc/font.n)
- [Treeview row height](https://github.com/tcltk/tk/blob/core-8-6-15/doc/ttk_treeview.n)
- [Window pixel dimensions](https://github.com/tcltk/tk/blob/core-8-6-15/doc/winfo.n)
