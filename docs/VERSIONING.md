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

After reviewed changes are merged to main and both required push CI workflows succeed on that exact commit, open [Publish DBNavi prerelease](https://github.com/EricSeokgon/dbnavi/actions/workflows/release.yml), select main and choose Run workflow. The workflow checks the version, main tip, the latest successful required push CI runs for the **exact same commit**, and the absence of an existing tag/release. On a Windows runner it builds and verifies a fresh portable ZIP with disposable PostgreSQL, checks the ZIP SHA-256 against the build report, then creates the tag and GitHub prerelease with the **verified** `DBNaviStudio-windows-x64.zip` and `SHA256SUMS.txt` attached. The published source is the verified main commit. If validation fails, it does not publish a new release. Publication is manual only; it does not publish on a push or PR and does not upload packages to package registries. If the tag exists or CI failed, investigate rather than overwrite a published version. Releases before v1.0 remain experimental.

## Portable prerelease operator checklist

1. Bump the prerelease counter and the synchronized source-version files in one reviewed change. Add a nonempty `## [VERSION]` section to `CHANGELOG.md`. Existing source `0.5.0-alpha.8` alone does not authorize publication.
2. Merge to `main` and check that **both** required push workflows succeeded on the exact resulting main SHA.
3. Manually dispatch `.github/workflows/release.yml` on `main`. The Windows runner verifies an isolated, disposable PostgreSQL fixture; no customer database is accessed.
4. Inspect the published GitHub prerelease's source SHA, unsigned ZIP and `SHA256SUMS.txt`. Verify the ZIP locally using `Get-FileHash -Algorithm SHA256`. Keep `DBNaviStudio.exe` and `_internal` together when extracting.
5. Before broader distribution, separately perform native Windows display DPI/multi-monitor, keyboard, file-dialog and accessibility checks, plus publisher identity, code signing and malware scanning. Automated Tk tests do not establish these operator checks.

Releasing the portable ZIP does **not** bundle Java 21, PostgreSQL driver/wire JARs, database data, credentials, Ollama or model weights. The ZIP remains an experimental unsigned preview; do not represent it as a signed installer or a production-certified release. If a release or tag already exists, investigate it rather than overwriting it. If GitHub publishes a tag but fails to complete all uploads, inspect and manually resolve the partial release; never force-move the tag.
