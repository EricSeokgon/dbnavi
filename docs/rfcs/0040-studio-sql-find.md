# RFC-0040 — Find text in the active SQL editor

## Interaction

A query may reference the same column many times. **Find SQL** or Ctrl+F
opens an inline bar for the active editor. A single-line selection of up
to 256 characters can seed the field. F3 and Shift+F3 wrap in both
directions. Enter and Shift+Enter do the same in the find entry. Esc or
**Close find** removes the marker, drops the search and returns focus to SQL.

Search is literal across all editor text, including strings and comments.
Matches do not overlap. The default Unicode case fold uses original character
boundaries even if the folded string grows. **Match case** compares exact
characters. There is no regular expression, wildcard or normalization syntax.
The status reports the current match number, total and one-based line and
character column. Tabs count as one character.

## State and compatibility

- Limit input to one line of 256 characters and the existing 16 KiB SQL
  buffer limit. Empty, invalid and unmatched terms remove the marker.
- A single presentation tag marks the active occurrence. Searching leaves
  the cursor, SQL selection, undo history, file baseline and result filter
  alone. Editing the SQL refreshes the count without scrolling to the first hit.
- Switching query tabs, loading another SQL file or disconnecting clears the
  search. Cancelling the file picker retains it. There is no search history.
- Keep shortcuts local to the SQL editor and find controls. Block find while
  busy or closed. No query, metadata, clipboard, file, audit or model request
  is dispatched by search. Core Read and profile storage are unchanged.

## Checks

Headless tests cover literal punctuation, Unicode expansion, bounds, selection,
wrapping, resets and blocked controls. The existing keyboard and layout
diagnostics exercise real Tk widgets with synthetic SQL, including scaled
layouts. Their report schema stays unchanged. Native input methods and
screen readers still require hands-on checks.
