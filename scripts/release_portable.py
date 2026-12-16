"""Promote an exact main CI portable artifact; publish only by explicit dispatch."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import quote, urlencode

from scripts.portable_release_assets import (
    CHECKSUM_NAME, PROVENANCE_NAME, ZIP_NAME, ReleaseError, artifact_names,
    decode_json, read_json, require, seal_ci, sha256_file, stage_ci, validate_payload,
    validate_provenance,
)


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = {
    "ci.yml": ("Reference conformance", (
        "test (3.11)", "test (3.12)", "test (3.13)", "studio-display",
        "studio-windows", "studio-windows-portable",
    )),
    "java-ci.yml": ("Java Core and PostgreSQL integration", ("jdbc",)),
}
LIMITS = {"zip": 512 * 1024 * 1024, "checksum": 256, "provenance": 1024 * 1024}


@dataclass(frozen=True)
class Context:
    repository: str
    repository_id: int
    sha: str
    version: str

    def __post_init__(self):
        require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", self.repository), "Invalid repository")
        require(type(self.repository_id) is int and self.repository_id > 0, "Invalid repository ID")
        require(re.fullmatch(r"[0-9a-f]{40}", self.sha), "A full source SHA is required")
        require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+-(alpha|beta|rc)\.[0-9]+", self.version),
                "Only explicit prerelease versions may be published")

    @property
    def tag(self):
        return "v" + self.version


class GitHub:
    """A small gh transport. No shell evaluation, retries, clobber or tag updates."""

    def __init__(self, repository):
        self.base = "repos/" + repository + "/"

    @staticmethod
    def _failure(method, path, *, returncode=None, stderr=None, reason="failed"):
        # Only our relative API route and numeric status are diagnostic output.
        # Never echo a query string, command arguments, response, token or local path.
        route = path.split("?", 1)[0].split("#", 1)[0]
        if (method in ("GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS")
                and len(route) <= 160
                and re.fullmatch(r"(?:actions|git|releases)(?:/[A-Za-z0-9_.-]+)*", route)):
            operation = "GitHub " + method + " " + route
        else:
            operation = "GitHub request"
        statuses = re.findall(rb"\bHTTP(?:/[0-9.]+)?[ \t]+([1-5][0-9]{2})\b", stderr or b"")
        http_status = statuses[-1].decode("ascii") if statuses else "unknown"
        exit_status = str(returncode) if type(returncode) is int else "unavailable"
        return (operation + " " + reason + " (exit " + exit_status + "; HTTP " + http_status
                + "); inspect remote state before retrying")

    def _run(self, args, *, method, path, payload=None, output=None):
        try:
            result = subprocess.run(
                ["gh", "api", "--hostname", "github.com", *args],
                input=None if payload is None else json.dumps(payload).encode("utf-8"),
                stdout=output if output is not None else subprocess.PIPE,
                stderr=subprocess.PIPE, timeout=180, check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise ReleaseError(self._failure(method, path, stderr=error.stderr, reason="timed out")) from None
        except OSError:
            raise ReleaseError(self._failure(method, path, reason="could not start")) from None
        require(result.returncode == 0, self._failure(
            method, path, returncode=result.returncode, stderr=result.stderr))
        return None if output is not None else decode_json(result.stdout)

    def request(self, method, path, payload=None):
        args = ["--method", method, self.base + path]
        if payload is not None:
            args += ["--input", "-"]
        return self._run(args, method=method, path=path, payload=payload)

    def list(self, path, key=None):
        separator = "&" if "?" in path else "?"
        pages = self._run(["--method", "GET", "--paginate", "--slurp",
                           self.base + path + separator + "per_page=100"], method="GET", path=path)
        require(isinstance(pages, list), "Invalid paginated GitHub response")
        rows = []
        for page in pages:
            items = page if key is None else page[key]
            require(isinstance(items, list), "Invalid GitHub collection")
            rows.extend(items)
        if key is not None:
            require(all(page.get("total_count") == len(rows) for page in pages),
                    "Incomplete or changing GitHub collection; retry the read")
        return rows

    def download(self, path, destination):
        # Raw REST bytes: archive:false artifacts must never be decompressed here.
        # Actions uses the JSON media type to negotiate its download redirect;
        # Release assets use octet-stream to select bytes instead of metadata.
        if re.fullmatch(r"actions/artifacts/[1-9][0-9]*/zip", path):
            accept = "application/vnd.github+json"
        elif re.fullmatch(r"releases/assets/[1-9][0-9]*", path):
            accept = "application/octet-stream"
        else:
            raise ReleaseError("Unsupported GitHub binary download endpoint")
        with Path(destination).open("xb") as stream:
            self._run(["--method", "GET", "-H", "Accept: " + accept,
                       self.base + path], method="GET", path=path, output=stream)

    def upload(self, release_id, path):
        path = Path(path)
        route = "releases/" + str(release_id) + "/assets"
        endpoint = ("https://uploads.github.com/" + self.base + route
                    + "?name=" + quote(path.name, safe=""))
        return self._run(["--method", "POST", "-H", "Content-Type: application/octet-stream",
                          endpoint, "--input", str(path)], method="POST", path=route)


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(parsed.tzinfo is not None, "Timestamp lacks a timezone")
    return parsed


def select_latest_run(runs, workflow, context):
    """The API is already filtered; unexpected provenance fails, never falls back."""
    require(runs, "No main push CI run for " + workflow["name"])
    for run in runs:
        require(run["workflow_id"] == workflow["id"]
                and run["path"] == workflow["path"] and run["name"] == workflow["name"]
                and run["head_sha"] == context.sha and run["event"] == "push"
                and run["head_branch"] == "main"
                and run["repository"]["id"] == context.repository_id
                and run["head_repository"]["id"] == context.repository_id
                and run["repository"]["full_name"] == context.repository,
                "CI workflow, repository or source provenance does not match")
        require(type(run["id"]) is int and run["id"] > 0
                and type(run["run_attempt"]) is int and run["run_attempt"] > 0,
                "Invalid CI run identity")
    latest = max(runs, key=lambda run: (timestamp(run["created_at"]), run["id"], run["run_attempt"]))
    require(latest["status"] == "completed" and latest["conclusion"] == "success",
            "Latest required workflow is not successful: " + workflow["name"])
    return latest


def required_runs(api, context):
    selected = {}
    query = urlencode({"head_sha": context.sha, "branch": "main", "event": "push"})
    for filename, (name, required_jobs) in WORKFLOWS.items():
        workflow = api.request("GET", "actions/workflows/" + filename)
        require(workflow["path"] == ".github/workflows/" + filename
                and workflow["name"] == name and workflow["state"] == "active",
                "Required workflow identity or state changed")
        runs = api.list(f"actions/workflows/{workflow['id']}/runs?{query}", "workflow_runs")
        run = dict(select_latest_run(runs, workflow, context))
        jobs = api.list(f"actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs", "jobs")
        require(jobs and all(job["status"] == "completed" and job["conclusion"] == "success"
                            and job["head_sha"] == context.sha and job["run_id"] == run["id"]
                            and job["run_attempt"] == run["run_attempt"] for job in jobs),
                "Every required job must succeed in this attempt; rerun all jobs")
        for job_name in required_jobs:
            require(sum(job["name"] == job_name for job in jobs) == 1,
                    "Missing or ambiguous CI job: " + job_name + "; rerun all jobs")
        run["jobs"] = jobs
        selected[filename] = run
    return selected


def run_identity(runs):
    return {filename: (run["id"], run["run_attempt"], run["workflow_id"],
                       tuple(sorted(job["id"] for job in run["jobs"])))
            for filename, run in runs.items()}


def validate_artifact(artifact, kind, context, run):
    names = artifact_names(run["id"], run["run_attempt"])
    origin = artifact["workflow_run"]
    job = next(job for job in run["jobs"] if job["name"] == "studio-windows-portable")
    require(type(artifact["id"]) is int and artifact["id"] > 0
            and artifact["name"] == names[kind]
            and origin["id"] == run["id"] and origin["head_sha"] == context.sha
            and origin["head_branch"] == "main"
            and origin["repository_id"] == context.repository_id
            and origin["head_repository_id"] == context.repository_id,
            "Artifact source or producing attempt does not match")
    require(artifact["expired"] is False and timestamp(artifact["expires_at"]) > datetime.now(timezone.utc),
            "CI artifact expired; rerun all required CI jobs for the exact source commit")
    require(timestamp(job["started_at"]) <= timestamp(artifact["created_at"]) <= timestamp(job["completed_at"]),
            "Artifact was not created by this portable job attempt")
    require(type(artifact["size_in_bytes"]) is int and 0 < artifact["size_in_bytes"] <= LIMITS[kind]
            and re.fullmatch(r"sha256:[0-9a-f]{64}", artifact["digest"] or ""),
            "Artifact size or SHA-256 metadata is invalid")


def verify_download(path, metadata):
    require(path.stat().st_size == metadata["size_in_bytes"]
            and "sha256:" + sha256_file(path) == metadata["digest"],
            "Downloaded artifact bytes do not match GitHub size/SHA-256")


def assert_main(api, context):
    ref = api.request("GET", "git/ref/heads/main")
    require(ref["object"]["type"] == "commit" and ref["object"]["sha"] == context.sha,
            "main advanced; start a new release candidate on the current main commit")


def assert_no_tag(api, context):
    refs = api.request("GET", "git/matching-refs/tags/" + context.tag)
    require(isinstance(refs, list), "Invalid tag reference response")
    require(not any(ref["ref"] == "refs/tags/" + context.tag for ref in refs),
            "Tag already exists; never overwrite or automatically adopt it, even during recovery")


def changelog_notes(text, version):
    lines = text.splitlines()
    heading = re.compile(r"## \[" + re.escape(version) + r"\](?:[ \t]+.*)?")
    starts = [i for i, line in enumerate(lines) if heading.fullmatch(line)]
    require(len(starts) == 1, "Missing or ambiguous versioned changelog entry")
    start = starts[0]
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"##(?:[ \t]|$)", lines[i])), len(lines))
    notes = "\n".join(lines[start + 1:end]).strip()
    require(notes, "Empty versioned changelog entry")
    return notes


def prepare_release(api, context, directory, changelog):
    """Read-only preflight. Every byte is validated before any remote mutation."""
    directory = Path(directory)
    version_notes = changelog_notes(changelog, context.version)
    assert_main(api, context)
    assert_no_tag(api, context)
    runs = required_runs(api, context)
    portable = runs["ci.yml"]
    available = api.list(f"actions/runs/{portable['id']}/artifacts", "artifacts")
    artifacts = {}
    for kind, name in artifact_names(portable["id"], portable["run_attempt"]).items():
        matches = [artifact for artifact in available if artifact["name"] == name]
        require(len(matches) == 1, "Missing or ambiguous " + kind + " artifact; rerun all CI jobs")
        artifacts[kind] = matches[0]
        validate_artifact(matches[0], kind, context, portable)
    require(len({artifact["id"] for artifact in artifacts.values()}) == 3, "Artifact IDs must be distinct")
    paths = {"zip": directory / ZIP_NAME, "checksum": directory / CHECKSUM_NAME,
             "provenance": directory / PROVENANCE_NAME}
    # Download the small sealed proof first; do not accept filenames or URLs from it.
    for kind in ("provenance", "checksum", "zip"):
        api.download(f"actions/artifacts/{artifacts[kind]['id']}/zip", paths[kind])
        verify_download(paths[kind], artifacts[kind])
    proof = read_json(paths["provenance"])
    validate_provenance(proof)
    expected = {"schema_version": 1, "repository": context.repository,
                "repository_id": context.repository_id, "source_revision": context.sha,
                "product_version": context.version, "event": "push", "ref": "refs/heads/main",
                "run_id": portable["id"], "run_attempt": portable["run_attempt"]}
    require(all(type(proof.get(key)) is type(value) and proof[key] == value for key, value in expected.items()),
            "Sealed CI provenance does not identify this exact main run/attempt")
    for kind in ("zip", "checksum"):
        record, artifact = proof["artifacts"][kind], artifacts[kind]
        require(record == {"id": artifact["id"], "name": artifact["name"],
                           "release_name": paths[kind].name, "bytes": artifact["size_in_bytes"],
                           "sha256": artifact["digest"].removeprefix("sha256:")},
                "Sealed proof and immutable artifact metadata disagree")
    validate_payload(paths["zip"], paths["checksum"], proof["build_result"], context.sha, context.version)
    base = "https://github.com/" + context.repository
    evidence = {"source_revision": context.sha, "product_version": context.version,
                "repository_id": context.repository_id,
                "ci": {key: {"id": run["id"], "attempt": run["run_attempt"], "workflow_id": run["workflow_id"]}
                       for key, run in runs.items()},
                "artifacts": {kind: {key: artifact[key] for key in ("id", "name", "digest", "size_in_bytes")}
                              for kind, artifact in artifacts.items()}}
    notes = [version_notes, "", "## Windows x64 portable preview", "",
             "**Unsigned portable preview; experimental. No installer or code-signing claim.**",
             "Includes Python and Tcl/Tk. PostgreSQL needs separately installed Java 21 and operator-selected JARs.",
             "Java, JARs, databases, models and passwords are not bundled. Windows may show publisher warnings.",
             "SHA-256 verifies file integrity; it is not a publisher signature.", "",
             f"Source: [`{context.sha}`]({base}/commit/{context.sha}).",
             "The copied EXE and the final extracted ZIP passed SQLite and external JDBC diagnostics.",
             "The attached provenance JSON preserves the final report and original CI artifact identities.", ""]
    for filename, run in runs.items():
        notes.append(f"- {filename}: [run {run['id']}, attempt {run['run_attempt']}]({base}/actions/runs/{run['id']}/attempts/{run['run_attempt']})")
    for kind, artifact in artifacts.items():
        notes.append(f"- `{paths[kind].name}`: artifact `{artifact['id']}`, {artifact['size_in_bytes']} bytes, `{artifact['digest']}`.")
    notes += ["", "<!-- dbnavi-portable-release-v1 " + json.dumps(evidence, sort_keys=True, separators=(",", ":")) + " -->", ""]
    return {"runs": runs, "artifacts": artifacts, "paths": paths, "body": "\n".join(notes)}


def assert_evidence_current(api, context, plan):
    assert_main(api, context)
    require(run_identity(required_runs(api, context)) == run_identity(plan["runs"]),
            "Required CI run/attempt changed; prepare a new candidate")
    for kind, previous in plan["artifacts"].items():
        current = api.request("GET", f"actions/artifacts/{previous['id']}")
        validate_artifact(current, kind, context, plan["runs"]["ci.yml"])
        require(all(current[key] == previous[key] for key in ("id", "name", "digest", "size_in_bytes")),
                "CI artifact identity changed")
        verify_download(plan["paths"][kind], current)


def assert_plan_current(api, context, plan):
    assert_no_tag(api, context)
    assert_evidence_current(api, context, plan)


def validate_release(release, context, body, *, draft):
    require(type(release["id"]) is int and release["id"] > 0
            and release["draft"] is draft and release["prerelease"] is True
            and release["tag_name"] == context.tag and release["target_commitish"] == context.sha
            and release["name"] == "DBNavi " + context.tag and release["body"] == body,
            "Release metadata/provenance differs, or release is already published; do not modify it")


def verify_asset(api, asset, path):
    expected_digest = "sha256:" + sha256_file(path)
    require(asset["state"] == "uploaded" and asset["size"] == path.stat().st_size
            and asset.get("digest") == expected_digest,
            "Conflicting or incomplete draft asset; preserve it for operator inspection")
    with tempfile.TemporaryDirectory(prefix="dbnavi-asset-readback-", dir=path.parent) as temporary:
        downloaded = Path(temporary) / "asset"
        api.download(f"releases/assets/{asset['id']}", downloaded)
        require(downloaded.stat().st_size == path.stat().st_size
                and sha256_file(downloaded) == expected_digest.removeprefix("sha256:"),
                "Uploaded Release asset failed byte verification; leave the draft unpublished")


def verified_assets(api, release_id, paths, *, complete):
    assets = api.list(f"releases/{release_id}/assets")
    expected = {path.name: path for path in paths.values()}
    names = [asset["name"] for asset in assets]
    require(len(set(names)) == len(names) and set(names) <= set(expected),
            "Unexpected or duplicate draft assets; preserve them for operator inspection")
    for asset in assets:
        verify_asset(api, asset, expected[asset["name"]])
    require(not complete or set(names) == set(expected), "Release asset set is incomplete")
    return set(names)


def assert_created_tag(api, context):
    ref = api.request("GET", "git/ref/tags/" + context.tag)
    require(ref["ref"] == "refs/tags/" + context.tag and ref["object"]["type"] == "commit"
            and ref["object"]["sha"] == context.sha, "Created release tag no longer identifies the verified commit")


def publish_release(api, context, plan, resume_draft_id=None):
    """No remote write until preflight; no tag exists until every asset is verified."""
    assert_plan_current(api, context, plan)
    matching = [release for release in api.list("releases") if release["tag_name"] == context.tag]
    if resume_draft_id is None:
        require(not matching, "Release/draft already exists; inspect it and explicitly select resume_draft_id")
        release = api.request("POST", "releases", {
            "tag_name": context.tag, "target_commitish": context.sha, "name": "DBNavi " + context.tag,
            "body": plan["body"], "draft": True, "prerelease": True, "make_latest": "false",
        })
    else:
        require(type(resume_draft_id) is int and resume_draft_id > 0, "Invalid draft release ID")
        require(len(matching) == 1 and matching[0]["id"] == resume_draft_id,
                "Only the explicitly selected matching draft may be resumed")
        release = api.request("GET", f"releases/{resume_draft_id}")
    validate_release(release, context, plan["body"], draft=True)
    release_id = release["id"]
    print(f"Prepared draft {release_id}; source {context.sha}; tag {context.tag}. "
          "On failure inspect this draft; never overwrite a tag or conflicting asset.")
    # Check all existing bytes before adding anything during explicit recovery.
    existing = verified_assets(api, release_id, plan["paths"], complete=False)
    for path in plan["paths"].values():
        if path.name not in existing:
            api.upload(release_id, path)
    verified_assets(api, release_id, plan["paths"], complete=True)
    validate_release(api.request("GET", f"releases/{release_id}"), context, plan["body"], draft=True)
    assert_plan_current(api, context, plan)
    # Create, never update: a racing pre-existing tag produces a conflict and aborts.
    created = api.request("POST", "git/refs", {"ref": "refs/tags/" + context.tag, "sha": context.sha})
    require(created["ref"] == "refs/tags/" + context.tag
            and created["object"]["type"] == "commit" and created["object"]["sha"] == context.sha,
            "Tag creation result is uncertain; preserve state and reconcile manually")
    assert_created_tag(api, context)
    assert_evidence_current(api, context, plan)
    validate_release(api.request("GET", f"releases/{release_id}"), context, plan["body"], draft=True)
    # A failure after this boundary needs manual reconciliation: retries reject the tag.
    published = api.request("PATCH", f"releases/{release_id}", {
        "draft": False, "prerelease": True, "make_latest": "false",
    })
    validate_release(published, context, plan["body"], draft=False)
    assert_created_tag(api, context)
    verified_assets(api, release_id, plan["paths"], complete=True)
    return published


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    stage = commands.add_parser("stage-ci")
    stage.add_argument("--build-result", type=Path, required=True)
    stage.add_argument("--output-directory", type=Path, required=True)
    seal = commands.add_parser("seal-ci")
    seal.add_argument("--provenance", type=Path, required=True)
    publish = commands.add_parser("publish")
    publish.add_argument("--resume-draft-id", default=os.environ.get("DBNAVI_RESUME_DRAFT_ID", ""))
    args = parser.parse_args(argv)
    try:
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        if args.command == "stage-ci":
            outputs = stage_ci(args.build_result, args.output_directory, os.environ, version)
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8", newline="\n") as output:
                for key, value in outputs.items():
                    require("\n" not in str(value) and "\r" not in str(value), "Invalid output path")
                    output.write(f"{key}={value}\n")
        elif args.command == "seal-ci":
            seal_ci(args.provenance, os.environ["DBNAVI_ZIP_ARTIFACT_ID"], os.environ["DBNAVI_ZIP_DIGEST"],
                    os.environ["DBNAVI_CHECKSUM_ARTIFACT_ID"], os.environ["DBNAVI_CHECKSUM_DIGEST"])
        else:
            require(os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
                    and os.environ.get("GITHUB_REF") == "refs/heads/main"
                    and os.environ.get("GITHUB_SERVER_URL") == "https://github.com",
                    "Publication requires an explicit main workflow_dispatch on GitHub.com")
            context = Context(os.environ["GITHUB_REPOSITORY"], int(os.environ["GITHUB_REPOSITORY_ID"]),
                              os.environ["GITHUB_SHA"], version)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                  text=True, timeout=20, check=True).stdout.strip()
            require(head == context.sha, "Release checkout is not the requested exact commit")
            require(not args.resume_draft_id or re.fullmatch(r"[1-9][0-9]*", args.resume_draft_id),
                    "resume_draft_id must be an explicit positive release ID")
            resume_id = int(args.resume_draft_id) if args.resume_draft_id else None
            api = GitHub(context.repository)
            with tempfile.TemporaryDirectory(prefix="dbnavi-release-", dir=os.environ["RUNNER_TEMP"]) as temporary:
                plan = prepare_release(api, context, temporary, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
                publish_release(api, context, plan, resume_id)
            print("Published verified unsigned portable prerelease: " + context.tag)
    except (ReleaseError, KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError) as error:
        print("Portable release stopped: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
