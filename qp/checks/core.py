"""Shared core declaration check for QDev-1 (qdev) and QHPC-1 (qhpc)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys

from .. import gitops
from .. import layer
from .. import names


def check_declared_state(
    repo, expected_family, expected_protocol, staged=False, out=None, refresh=True
):
    out = out if out is not None else sys.stdout

    def emit(text=""):
        print(text, file=out)

    try:
        mapping = layer.load_mapping(repo)
        paths = layer.mapping_paths(mapping)
    except layer.LayerError as exc:
        emit("qp check: %s" % exc)
        return 2

    family = mapping.get("family")
    protocol = mapping.get("protocol")
    if family != expected_family or protocol != expected_protocol:
        emit(
            "qp check: unsupported protocol/family (%r, %r); expected %s/%s"
            % (family, protocol, expected_family, expected_protocol)
        )
        return 2

    project_rel = paths.get("project")
    if not project_rel:
        emit("qp check: layer mapping has no project declaration")
        return 2
    project_path = repo.toplevel / project_rel
    declared_text = gitops.read_worktree_file(project_path)
    if declared_text is None:
        emit("qp check: %s is missing; the layer is absent or incomplete." % project_rel)
        return 2
    try:
        state = json.loads(declared_text)
    except ValueError as exc:
        emit("qp check: %s is not valid JSON: %s" % (project_rel, exc))
        return 2
    if not isinstance(state, dict):
        emit("qp check: %s must be a JSON object" % project_rel)
        return 2
    declared_protocol = state.get("protocol")
    if declared_protocol != expected_protocol:
        emit(
            "qp check: unsupported protocol %r in %s (expected %s)"
            % (declared_protocol, project_rel, expected_protocol)
        )
        return 2

    if refresh:
        layer.refresh_mirror(repo, mapping)

    rows = []

    def row(name, expected, found, ok, blocking=True):
        rows.append((name, str(expected), str(found), bool(ok), bool(blocking)))

    def field(name, default=None):
        value = state.get(name, default)
        return value if value not in ("", None) else default

    def read_decl(relative, binary=False):
        rel = names.safe_relative(relative)
        if rel is None:
            return None
        path = repo.toplevel / rel
        if not path.is_file():
            return None
        data = gitops.read_worktree_file(path, binary=binary)
        return data

    def read_fact(relative, binary=False):
        rel = names.safe_relative(relative)
        if rel is None:
            return None
        if staged:
            return gitops.read_index_file(repo, rel, binary=binary)
        path = repo.toplevel / rel
        if not path.is_file():
            return None
        return gitops.read_worktree_file(path, binary=binary)

    # 1. declared version against its file (local layer file from working tree,
    #    tracked project fact from the index when --staged).
    layer_files = {rel for _key, rel in layer.layer_file_items(mapping)}
    declared_version = field("version")
    if declared_version is not None:
        declared_version_text = str(declared_version)
        version_file = field("version_file")
        if version_file is None:
            if "version_file" in paths:
                version_file = paths["version_file"]
            elif layer.tracked_version(repo):
                version_file = "VERSION"
            else:
                version_file = "QVERSION"
        version_rel = names.safe_relative(str(version_file))
        if version_rel is None:
            emit("qp check: invalid version_file path %r in %s" % (version_file, project_rel))
            return 2
        local_version = version_rel in layer_files or not gitops.is_tracked(repo, version_rel)
        found_data = (
            read_decl(version_rel) if local_version else read_fact(version_rel)
        )
        if found_data is not None:
            found_version = found_data.strip()
            row(
                "version (%s)" % version_rel,
                declared_version_text,
                found_version,
                found_version == declared_version_text,
            )
        else:
            row(
                "version (%s)" % version_rel,
                declared_version_text,
                "file missing",
                False,
                False,
            )

    # 2. git: branch, release commit, tag (project facts).
    code, inside, _err = gitops.git(repo, "rev-parse", "--is-inside-work-tree")
    in_git = code == 0 and inside.strip() == "true"
    declared_branch = str(field("branch", "main"))
    release = field("release_commit")
    tag = field("tag")
    if not in_git:
        row("git repository", "yes", "no", False, False)
    else:
        if release:
            code, _out, _err = gitops.git(
                repo, "merge-base", "--is-ancestor", str(release), declared_branch
            )
            contains = code == 0
            code2, tip, _err2 = gitops.git(
                repo, "rev-parse", "--short=7", declared_branch
            )
            tip_text = tip.strip() if code2 == 0 else "?"
            row(
                "%s contains the release" % declared_branch,
                str(release)[:7],
                "%s (tip %s)" % ("yes" if contains else "NO", tip_text or "?"),
                contains,
            )
        else:
            code, _out, _err = gitops.git(
                repo, "rev-parse", "--verify", "--quiet", "HEAD"
            )
            if code != 0:
                row(
                    "%s exists" % declared_branch,
                    "yes",
                    "no commits yet",
                    False,
                    False,
                )
            else:
                code, _out, _err = gitops.git(
                    repo, "rev-parse", "--verify", "--quiet", declared_branch
                )
                row(
                    "%s exists" % declared_branch,
                    "yes",
                    "yes" if code == 0 else "no",
                    code == 0,
                )
        if tag:
            code, tag_out, _err = gitops.git(repo, "tag", "--list", str(tag))
            existing_tag = tag_out.strip() if code == 0 else ""
            if not existing_tag:
                row(
                    "tag %s" % tag,
                    str(release or "-")[:7],
                    "missing",
                    False,
                )
            elif release:
                code, pointing, _err = gitops.git(
                    repo, "rev-list", "-n", "1", str(tag)
                )
                pointing_text = pointing.strip() if code == 0 else ""
                row(
                    "tag %s" % tag,
                    str(release)[:7],
                    (pointing_text or "error")[:7],
                    pointing_text == str(release),
                )
            else:
                row(
                    "tag %s" % tag,
                    "-",
                    "without release_commit",
                    False,
                    False,
                )

    # 3. manifest: count and SHA-256 hashes of declared artifacts.
    entry_count = field("manifest_n")
    if entry_count:
        manifest_name = field("manifest", "MANIFEST.sha256")
        manifest_rel = names.safe_relative(str(manifest_name))
        if manifest_rel is None:
            emit(
                "qp check: invalid manifest path %r in %s"
                % (manifest_name, project_rel)
            )
            return 2
        manifest_text = read_fact(manifest_rel)
        if manifest_text is None:
            row(
                "MANIFEST",
                manifest_rel.rsplit("/", 1)[-1],
                "missing",
                False,
            )
        else:
            entries = []
            for line in manifest_text.splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split(None, 1)
                if len(parts) == 2:
                    entries.append((parts[0], parts[1].strip()))
            row(
                "files in MANIFEST",
                entry_count,
                len(entries),
                str(entry_count) == str(len(entries)),
            )
            wrong = []
            for digest, relative in entries:
                rel = names.safe_relative(relative)
                if rel is None:
                    wrong.append("%s (unsafe path)" % relative)
                    continue
                data = read_fact(rel, binary=True)
                if data is None:
                    wrong.append(rel + " (missing)")
                elif hashlib.sha256(data).hexdigest() != digest:
                    wrong.append(rel)
            row(
                "MANIFEST hashes",
                "%d/%d ok" % (len(entries), len(entries)),
                "%d/%d ok" % (len(entries) - len(wrong), len(entries)),
                not wrong,
            )
            for relative in wrong[:10]:
                row("  differs", "-", relative, False)

    # 4. docker image, only if declared.
    image = field("image")
    if image:
        found_image = None
        try:
            completed = subprocess.run(
                ("docker", "image", "inspect", "--format", "{{.Id}}", str(image)),
                capture_output=True,
                text=True,
                timeout=60,
            )
            if completed.returncode == 0:
                found_image = (
                    completed.stdout.strip().replace("sha256:", "")[:12]
                )
        except (OSError, subprocess.SubprocessError):
            found_image = None
        if found_image is None:
            row(
                "image " + str(image),
                field("image_id"),
                "not verifiable (docker not running)",
                False,
                False,
            )
        else:
            row(
                "image " + str(image),
                field("image_id"),
                found_image,
                found_image == str(field("image_id")),
            )

    # 5. live state: local file read from the working tree even with --staged.
    live_state = field("live_state", "QHANDOFF.md")
    live_rel = names.safe_relative(str(live_state))
    if live_rel is None:
        emit("qp check: invalid live_state path %r in %s" % (live_state, project_rel))
        return 2
    live_path = repo.toplevel / live_rel
    if not live_path.is_file():
        row("live state (%s)" % live_rel, "exists", "missing", False, False)
    else:
        state_text = gitops.read_worktree_file(live_path) or ""
        version = str(field("version", ""))
        if not version:
            row(
                "live state names the version",
                "-",
                "no version declared",
                False,
                False,
            )
        else:
            row(
                "live state names the version",
                version,
                "yes" if version in state_text else "no",
                version in state_text,
                False,
            )

    # 5b. operating contract: the file declared in agents must exist (local layer).
    agents = field("agents", "QAGENTS.md")
    agents_rel = names.safe_relative(str(agents))
    if agents_rel is None:
        emit("qp check: invalid agents path %r in %s" % (agents, project_rel))
        return 2
    if not (repo.toplevel / agents_rel).is_file():
        row(
            "operating contract (%s)" % agents_rel,
            "exists",
            "missing",
            False,
            False,
        )

    # 6. leak guard: exact resolved layer path set, case-insensitive against the index.
    leaks = layer.leaked_layer_paths(repo, mapping)
    for tracked in leaks:
        row(
            "layer path tracked (%s)" % tracked,
            "not tracked/staged",
            "tracked",
            False,
            True,
        )

    width = max(len(entry[0]) for entry in rows) + 2 if rows else 2
    failed = 0
    for name, expected, found, ok, blocking in rows:
        if ok:
            sign = "OK  "
        elif blocking:
            sign = "FAIL"
            failed += 1
        else:
            sign = "WARN"
        emit(
            "%s %-*s  expected: %-26s found: %s"
            % (sign, width, name, expected, found)
        )
    emit("")
    if failed:
        emit(
            "%d checks failed: the declared state does not match the repo."
            % failed
        )
        return 1
    emit("state consistent: %s describes the layer." % project_rel)
    return 0
