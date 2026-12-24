# RFC-0041 — Replace text in the active SQL editor

## Interaction

Open the replacement row with **Ctrl+H** in the editor or **Replace…** in
the [find bar](0040-studio-sql-find.md). Use **F3** and **Shift+F3** to
review matches before applying a change.

When opened from a SQL selection, start at that occurrence. If the
selection overlaps an earlier match or exceeds the input limits, clear
the search so a different occurrence cannot be edited by mistake.

- **Replace** changes only the highlighted occurrence.
- **Replace all** uses all non-overlapping matches in the active query
  as they stood before the edit. Replacing `a` with `aa` in `aba` yields
  `aabaa`. Inserted characters are never searched again during that action.
- **Undo** in the bar or **Ctrl+Z** in the SQL editor reverses the last
  edit. A single replacement and a batch each form one undo step.
- **Esc** closes the bar and clears both fields. Applied edits remain.
  Switching query tabs or loading a file clears the fields and resets the
  shared editor's undo history.

## Bounds and compatibility

Use the original character boundaries and **Match case** setting from
RFC-0040. Matching includes quoted strings, comments and partial identifiers.
Treat replacement text literally, including backslashes and dollar signs.
An empty replacement deletes matches. An empty search term never matches.
Each field accepts a single line of at most 256 characters.

Validate the active text and the complete result before changing the editor.
An invalid field or a result above 16 KiB of UTF-8 leaves the SQL intact.
Reject edits while busy or closed. Keep the saved file baseline and use
normal editor change tracking. No replacement action saves a file, runs
SQL, contacts a model, alters bind values or refreshes previous results.
Core Read, file formats and profile storage remain unchanged.

## Checks

Exercise literal punctuation, Unicode case folding, deletion, repeated
matches, empty input and oversized UTF-8 output. In a real Tk workspace,
replace one of two occurrences, undo, replace both and undo once. Verify
the original text, saved state and keyboard focus after closing the bar.
