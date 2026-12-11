# Version and release policy

DBNavi uses SemVer for source snapshots and Git tags (e.g. `v0.3.0-alpha.1`). Python uses equivalent PEP 440 package versions (e.g. `0.3.0a1`). The Core Read specification version is independent of product releases.

## Locate versions

- [Default branch VERSION](https://github.com/EricSeokgon/dbnavi/blob/main/VERSION)
- [Development branch VERSION](https://github.com/EricSeokgon/dbnavi/blob/develop/VERSION)
- [Published GitHub Releases](https://github.com/EricSeokgon/dbnavi/releases)
- [Git tags](https://github.com/EricSeokgon/dbnavi/tags)

A source version is not a published release. The branch README reports that branch's source version, not the latest release. `python -m dbnavi --version` reports the checked-out or installed runtime's version and Core Read protocol version without connecting to a database.

## Update a source version

In the same change, update VERSION, dbnavi/__init__.py, pyproject.toml, both READMEs and CHANGELOG.md. The version test enforces consistency. Never change the protocol version simply because the application version changes. Increment the prerelease counter for subsequent distinct release candidates.

## Publish a prerelease

After reviewed changes are merged to main and both required push CI workflows succeed on that exact commit, open [Publish DBNavi prerelease](https://github.com/EricSeokgon/dbnavi/actions/workflows/release.yml), select main and choose Run workflow. Leave `resume_draft_id` empty for a new candidate. The workflow checks the version, main tip, CI and absence of an existing tag, prepares and verifies the release assets in a draft, then creates the Git tag and publishes the GitHub prerelease using the changelog. It does not publish on a push or a PR and does not upload packages to package registries. If the tag exists or CI failed, investigate rather than overwrite a published version. Releases before v1.0 remain experimental.

### Portable assets and provenance

Each prerelease carries these files from the exact release commit:

| Asset | Purpose |
| --- | --- |
| `DBNaviStudio-windows-x64.zip` | The unchanged Windows x64 portable ZIP tested by CI. |
| `DBNaviStudio-windows-x64.zip.sha256` | The original build checksum, naming that exact ZIP. |
| `DBNaviStudio-windows-x64.provenance.json` | Retained source, CI run/attempt, artifact identity, digest and final verification evidence. |

The Windows job still runs the disposable PostgreSQL fixture, copied-bundle checks
and final extracted-ZIP checks, and requires the owned cluster to stop. Only then
does it copy the tested ZIP and existing checksum to attempt-specific upload names
and seal their immutable artifact IDs/digests into provenance. All three uploads
use the pinned upload action with `archive: false`; the product ZIP is the actual
artifact content, not a ZIP nested inside an Actions-generated envelope.

The release workflow selects the latest run of each required workflow by fixed
path and name: `.github/workflows/ci.yml` (Reference conformance) and
`.github/workflows/java-ci.yml` (Java Core and PostgreSQL integration). Both must
belong to this repository, be completed successfully for the exact release SHA,
and be main push runs. Every required job must succeed in that run's latest
attempt. A newer failed, cancelled or running run blocks an older success; PR
runs, feature branches and artifacts from earlier attempts are not substitutes.

Before creating a draft, it downloads assets by their selected artifact IDs and
checks repository identity, source SHA, version, event/ref, run/attempt, expiry,
sizes and SHA-256 digests. It checks the checksum syntax and filename, the ZIP's
full manifest inventory and unsigned status, and the final SQLite/JDBC diagnostic
results. It never executes a downloaded EXE or rebuilds/repackages the ZIP during
release. Missing, duplicate, expired or inconsistent evidence stops publication.

After uploading into the draft, it downloads and hashes every release asset,
rechecks the CI snapshot and main tip, and atomically creates a previously absent
tag. Publication follows with prerelease enabled and latest disabled. An existing
tag always blocks this workflow, even if it already points to the expected SHA.
No path overwrites or moves a tag or overwrites an existing release asset.

### Explicit recovery after a failed release run

Inspect the failed run and draft before taking action. No automatic cleanup,
published-release repair or retry that discards conflicting evidence is allowed.

| Observed state | Recovery |
| --- | --- |
| Failure before any draft/tag exists | Resolve the reported cause and explicitly run the workflow again on main. All gates run again. |
| Draft exists, no tag, same main SHA and CI/artifact evidence | Enter that numeric draft release ID in `resume_draft_id`. The draft must match the version, exact target SHA and recorded provenance. Only missing assets are uploaded; existing identical assets are retained. |
| Draft contains conflicting bytes, unexpected assets or an incomplete `starter` asset | Stop and investigate. The workflow does not delete or clobber assets. Operator review is required before retiring an unpublished draft and starting a fresh candidate. |
| Artifact expired/deleted, or CI run/attempt changed | Rerun **all jobs of both required workflows on the exact candidate SHA**, not only failed jobs. Inspect/retire any unpublished draft with old evidence and prepare a fresh candidate. |
| Main advanced | Prepare the new main commit as a new candidate after its own required CI completes. Do not attach an older commit's ZIP to it. |
| Tag creation succeeded, publication failed or the response is uncertain | Stop; do not blindly retry, delete or move the tag. Inspect the tag target, draft/published state and every asset's bytes. Explicitly reconcile the outcome: recognize an already-completed matching publication, manually finish the verified draft with prerelease/latest settings preserved, or increment the prerelease version for a new candidate. |
| Release is already published or tag predates this attempt | No automatic repair or reuse. Investigate the existing version and increment the prerelease counter for a distinct candidate. |

Resume is limited to an unpublished draft with **no existing tag**. It also
requires unchanged selected CI run IDs/attempts and artifact IDs; it cannot turn a
fresh rebuild into the old candidate. Builds record `byte_reproducible: false`,
so rerunning the same source commit may produce a different ZIP and hash. Verify
and record those new bytes rather than assuming the old checksum still applies.

### PR #88 is historical validation, not a release asset shortcut

[PR #88](https://github.com/EricSeokgon/dbnavi/pull/88) distinguishes these builds:

| Build | Source SHA | Verified ZIP SHA-256 | Actions expiry (KST) |
| --- | --- | --- | --- |
| [Feature verification](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121/artifacts/16401445326) | `42ba4b021be3d2bcdd12b23d912d809733e81338` | `0fee245a69731d87c70018feeb6aca6a50673e8782997382ec0d00219d08e393` | 2026-12-24 20:30:40 |
| [Merged main verification](https://github.com/EricSeokgon/dbnavi/actions/runs/48537750026/artifacts/16402176251) | `86ed45c43219ed54ee81abaebbd582d6ab6a4013` | `437a8a5c104d6552d1fa7ff0a0d9744b16ea4bd4e0c572c4ce4ea59017ded939` | 2026-12-24 20:41:55 |

The feature ZIP is 14,325,960 bytes; the merged-main ZIP is 14,326,798 bytes.
They are separate tested outputs. Neither is automatically adopted by the new
release flow: these older runs lack its sealed provenance artifact. Merging this
release patch creates another source SHA, whose own complete CI must generate
and validate its own release assets. Publishing a different version also requires
the normal coordinated version update and new exact-commit CI.

### Download verification and preview status

Download the ZIP and its `.sha256` file from the same GitHub Release. On systems
with `sha256sum`, run `sha256sum --check DBNaviStudio-windows-x64.zip.sha256` in
their directory. On Windows, run
`Get-FileHash -Algorithm SHA256 -LiteralPath .\DBNaviStudio-windows-x64.zip`
and compare its hash with the checksum file. Retained provenance identifies the
source and CI evidence after the temporary Actions downloads expire.

This remains an **unsigned portable preview**, without an installer or a code
signature. Windows SmartScreen may warn about it; do not interpret a matching
checksum as a publisher signature or disable security controls on that basis.
Python and Tcl/Tk are bundled; PostgreSQL use requires separately installed Java
21 and operator-selected JARs. Java, JARs, databases and model files are not bundled.

Release regression tests run without contacting GitHub or creating releases:

```sh
python -m unittest discover -s tests -p 'test_*release*.py' -v
python -m unittest discover -s tests -p test_version.py -v
```
