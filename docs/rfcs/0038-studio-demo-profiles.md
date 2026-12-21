# RFC-0038 — Explicit Studio demo profiles

Status: development preview, based on v0.5.0-alpha.9

## Purpose

A first-time operator can exercise a complete read and switch between two
distinct sources without owning a database, typing paths or installing Java.
The same fixtures support repeatable checks of the Connection Manager on
different screens. No protocol or profile schema changes are required.

## Behavior

* Only **Create demo profiles** opens a directory picker. Choosing an existing
  trusted local parent requests a fresh persistent `DBNavi-Demo-*` directory.
  Cancellation and closing the window while choosing a folder do nothing.
* Create two independent synthetic SQLite files, two UTF-8 queries and one
  new profile store. Reuse the CLI sales fixture, including its inaccessible
  private_notes table. Allow customers and orders on A, products on B.
* Select the new store only after both saved records validate. Preserve the
  existing Explain choice. Test and Open remain separate operator actions.
  Never read an existing store, launch a subprocess, send a prompt or
  auto-execute an example during setup.
* Save absolute paths. To move a sample, create another one or update the
  profile paths. Nothing is registered in the system. The operator may remove
  their generated directory after closing Studio and saving any personal edits.

## Trust boundary and failure modes

The chosen folder must be controlled by the operator. This feature does not
protect against another process with the same file permissions racing an
installation. Use exclusive creation inside a fresh directory. On a handled
failure, attempt to remove only files created by this operation and remove the
directory only if empty. Never recursively delete a selected directory or
overwrite an existing entry. An interruption or locked file can leave a partial
folder. Show a fixed failure message and leave startup open for another choice.

## Verification

Exercise success, Unicode paths, cancelled/closed dialogs, repeated creation,
interrupted initialization and source access policy with unit tests. Verify
the new control in synthetic scale diagnostics and exercise A → B → A in
the display test. Manual Windows checks cover real DPI transitions, keyboard
focus, native dialogs and assistive technology. See the
[operator guide](../STUDIO_DEMO.ko.md) for expected results and limitations.
