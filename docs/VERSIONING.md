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

After reviewed changes are merged to main and both required push CI workflows succeed on that exact commit, open [Publish DBNavi prerelease](https://github.com/EricSeokgon/dbnavi/actions/workflows/release.yml), select main and choose Run workflow. The workflow checks the version, main tip, CI and absence of an existing tag before creating the Git tag and GitHub prerelease using the changelog. It does not publish on a push or a PR and does not upload packages to package registries. If the tag exists or CI failed, investigate rather than overwrite a published version. Releases before v1.0 remain experimental.
