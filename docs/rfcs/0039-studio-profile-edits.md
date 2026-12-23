# RFC-0039 — Protect unsaved connection edits in Studio

Development preview based on v0.5.0-alpha.10.

## User actions

A saved profile may be valid even when the form is temporarily invalid.
**Revert changes** restores the selected profile without requiring a save,
a new selection or a reload of the whole form list. New profiles have no
saved record to restore. Use **New** to reset them.

Before switching profiles, starting a new one, reloading or closing, ask
whether to discard any edits. Default to **No**. Restore the tree selection
and keyboard anchor on a declined switch, including the empty selection
of a new profile. Do not prompt when the form matches its initial values,
after a successful save, or a second time after an explicit deletion.

## State and compatibility

- Compare every raw field against the values used to populate the form.
  This protects incomplete drafts, whitespace and temporarily inactive
  fields across engine changes. The existing [readiness rules](0037-studio-connection-guidance.md)
  still validate only the normalized active fields for Test and Open.
- Use fixed confirmation text. Disable conflicting actions while the dialog
  is active. Accept an explicit Yes only for the same selected record,
  form revision, engine scope, tree selection and idle manager.
- Revert checks the captured profile against the store after confirmation.
  An external change, removal or read error keeps the draft. The usual
  revision checks still apply when saving, testing and opening.
- Drafts remain in memory. No automatic connection, model request, save,
  credential prompt or change to the profile schema or Core Read contract
  is introduced. A process crash can still lose unsaved edits.

## Verification

The Tcl suite covers saved and new drafts, cancellation, conflicts,
reentrant actions and stale dialogs. The display smoke test exercises
selection and focus in the [demo](../STUDIO_DEMO.ko.md). The portable
SQLite diagnostic exercises cancellation and restoration under
`tk_profile_manager`. The new button participates in all three layout
checks. These tests use scripted dialog responses. Test the native dialog,
keyboard focus and mixed-DPI monitor movement separately on Windows.
