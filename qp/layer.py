"""Layer lifecycle: init, exclude, mirror, hook chaining, verify, uninstall, restore."""

from __future__ import annotations

import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import gitops
from . import names
from .data import read_text as read_data_text

try:
    from . import __version__
except ImportError:  # pragma: no cover - package init always defines it
    __version__ = "0.1.0"

EXCLUDE_BEGIN = "# --- qp layer (managed by qp; do not edit) ---"
EXCLUDE_END = "# --- end qp layer ---"
HOOK_MARKER_PREFIX = "# qp chain wrapper: "

HOOK_NAMES = (
    "applypatch-msg",
    "pre-applypatch",
    "post-applypatch",
    "pre-commit",
    "pre-merge-commit",
    "prepare-commit-msg",
    "commit-msg",
    "post-commit",
    "pre-rebase",
    "post-checkout",
    "post-merge",
    "pre-push",
    "pre-auto-gc",
    "post-rewrite",
    "sendemail-validate",
    "post-index-change",
)

DELEGATE_SCOPES = ("local", "global", "system", "worktree", "command", "default")


class LayerError(Exception):
    def __init__(self, message, code=2):
        Exception.__init__(self, message)
        self.code = code


def names_path(repo):
    return repo.gitdir / "qprotocol" / "names.json"


def proofs_path(repo):
    return repo.gitdir / "qprotocol" / "proofs.json"


def mirror_dir(repo):
    return repo.gitdir / "qprotocol" / "layer"


def shared_dir(repo):
    return repo.common_dir / "qprotocol"


def hooks_dir(repo):
    return shared_dir(repo) / "hooks"


def config_path(repo):
    return shared_dir(repo) / "config"


def qp_path_file(repo):
    return shared_dir(repo) / "qp-path"


def runner_path(repo):
    return shared_dir(repo) / "qp-run"


def exclude_path(repo):
    return repo.common_dir / "info" / "exclude"


def _write_text_lf(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _json_text(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def mapping_paths(mapping):
    if not isinstance(mapping, dict):
        raise LayerError("invalid qp layer mapping", 2)
    raw_paths = mapping.get("paths")
    if not isinstance(raw_paths, dict) or not raw_paths:
        raise LayerError("invalid qp layer mapping: missing paths", 2)
    result = {}
    for key, value in raw_paths.items():
        if not isinstance(key, str) or not key:
            raise LayerError("invalid logical name in qp layer mapping", 2)
        rel = names.safe_relative(value)
        if rel is None:
            raise LayerError(
                "invalid path for %s in qp layer mapping: %r" % (key, value), 2
            )
        result[key] = rel
    return result


def load_mapping(repo, missing_ok=False):
    path = names_path(repo)
    if not path.is_file():
        if missing_ok:
            return None
        raise LayerError(
            "no qp layer in this worktree; run `qp init qdev|qhpc|qmath` first", 2
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise LayerError("cannot read layer mapping %s: %s" % (path, exc), 2)
    if not isinstance(data, dict):
        raise LayerError("invalid qp layer mapping: not a JSON object", 2)
    mapping_paths(data)
    return data


def save_mapping(repo, mapping):
    _write_text_lf(names_path(repo), _json_text(mapping))


def load_config(repo):
    path = config_path(repo)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def save_config(repo, config):
    _write_text_lf(config_path(repo), _json_text(config))


def layer_file_items(mapping):
    paths = mapping_paths(mapping)
    return [
        (key, rel)
        for key, rel in paths.items()
        if key not in names.DIRECTORY_KEYS
    ]


def layer_exclude_patterns(mapping):
    paths = mapping_paths(mapping)
    patterns = set()
    for key, rel in paths.items():
        if key in names.DIRECTORY_KEYS:
            patterns.add("/" + rel.rstrip("/") + "/")
        else:
            patterns.add("/" + rel)
    return sorted(patterns)


def is_layer_path(path, mapping):
    """Return True when a repo-relative POSIX path belongs to the qp layer."""
    paths = mapping_paths(mapping)
    lowered = str(path).replace("\\", "/").lower()
    for key, rel in paths.items():
        target = rel.replace("\\", "/").lower()
        if key in names.DIRECTORY_KEYS:
            prefix = target.rstrip("/")
            if lowered == prefix or lowered.startswith(prefix + "/"):
                return True
        elif lowered == target:
            return True
    return False


def leaked_layer_paths(repo, mapping):
    paths = mapping_paths(mapping)
    file_targets = set()
    dir_targets = []
    for key, rel in paths.items():
        if key in names.DIRECTORY_KEYS:
            dir_targets.append(rel.lower().rstrip("/"))
        else:
            file_targets.add(rel.lower())
    leaks = []
    for tracked in gitops.ls_files(repo):
        lowered = tracked.replace("\\", "/").lower()
        if lowered in file_targets:
            leaks.append(tracked)
            continue
        if any(
            lowered == prefix or lowered.startswith(prefix + "/")
            for prefix in dir_targets
        ):
            leaks.append(tracked)
    return leaks


# ---------------------------------------------------------------- exclude file


def _read_lines(path):
    path = Path(path)
    if not path.is_file():
        return []
    data = path.read_bytes().decode("utf-8", errors="surrogateescape")
    return data.splitlines(keepends=True)


def _strip_eol(line):
    return line.rstrip("\r\n")


def _find_block(lines, path_text):
    begin = None
    for index, line in enumerate(lines):
        if _strip_eol(line) == EXCLUDE_BEGIN:
            begin = index
            break
    if begin is None:
        return None
    end = None
    for index in range(begin + 1, len(lines)):
        if _strip_eol(lines[index]) == EXCLUDE_END:
            end = index
            break
    if end is None:
        raise LayerError(
            "malformed qp exclude block in %s (missing end marker)" % path_text, 2
        )
    patterns = []
    for line in lines[begin + 1 : end]:
        stripped = _strip_eol(line).strip()
        if stripped and not stripped.startswith("#"):
            patterns.append(stripped)
    return begin, end, patterns


def read_exclude_patterns(repo):
    path = exclude_path(repo)
    lines = _read_lines(path)
    info = _find_block(lines, str(path))
    if info is None:
        return None
    return info[2]


def _write_lines(path, lines):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(lines)
    path.write_bytes(data.encode("utf-8", errors="surrogateescape"))


def update_exclude_add(repo, patterns):
    path = exclude_path(repo)
    lines = _read_lines(path)
    info = _find_block(lines, str(path))
    new_patterns = list(patterns)
    if info is None:
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] = lines[-1] + "\n"
        block = (
            [EXCLUDE_BEGIN + "\n"]
            + [pattern + "\n" for pattern in new_patterns]
            + [EXCLUDE_END + "\n"]
        )
        lines = lines + block
    else:
        begin, end, existing = info
        merged = list(existing)
        for pattern in new_patterns:
            if pattern not in merged:
                merged.append(pattern)
        block = (
            [EXCLUDE_BEGIN + "\n"]
            + [pattern + "\n" for pattern in merged]
            + [EXCLUDE_END + "\n"]
        )
        lines = lines[:begin] + block + lines[end + 1 :]
    _write_lines(path, lines)


def update_exclude_remove(repo, patterns, clear_block=False):
    path = exclude_path(repo)
    if not path.is_file():
        return
    lines = _read_lines(path)
    info = _find_block(lines, str(path))
    if info is None:
        return
    begin, end, existing = info
    if clear_block:
        new_lines = lines[:begin] + lines[end + 1 :]
    else:
        remove = set(patterns)
        remaining = [pattern for pattern in existing if pattern not in remove]
        if not remaining:
            new_lines = lines[:begin] + lines[end + 1 :]
        else:
            block = (
                [EXCLUDE_BEGIN + "\n"]
                + [pattern + "\n" for pattern in remaining]
                + [EXCLUDE_END + "\n"]
            )
            new_lines = lines[:begin] + block + lines[end + 1 :]
    _write_lines(path, new_lines)


# --------------------------------------------------------------- name resolution


def tracked_version(repo):
    return "VERSION" in gitops.ls_files_set(repo)


def _default_candidate(logical, family, resolved):
    if logical == "bench":
        base_dir = resolved.get("bench_dir") or names.NAME_TABLE["bench_dir"]
        default = names.default_path("bench", family)
        name = default.split("/", 1)[1] if "/" in default else default
        return base_dir.rstrip("/") + "/" + name
    return names.default_path(logical, family)


def _mapping_keys_for_family(family, existing_paths):
    keys = list(names.base_keys(family))
    allowed = set(names.base_keys(family))
    for extension in names.EXTENSIONS:
        if family in names.FAMILY_PROTOCOLS and names.FAMILY_PROTOCOLS[family] in names.EXTENSION_CORES[extension]:
            allowed.update(names.EXTENSION_TARGETS[extension])
    for key in existing_paths:
        if key in allowed and key not in keys:
            keys.append(key)
    return keys


def resolve_mapping(repo, family, existing=None):
    protocol = names.FAMILY_PROTOCOLS[family]
    existing_paths = {}
    if existing is not None:
        existing_paths = mapping_paths(existing)
    external_version = tracked_version(repo)
    key_list = _mapping_keys_for_family(family, existing_paths)
    active = [
        key for key in key_list if not (external_version and key == "version_file")
    ]
    resolved = {}
    for logical in active:
        if logical in existing_paths:
            rel = existing_paths[logical]
            target = repo.toplevel / rel
            exists = target.exists() or target.is_symlink()
            if exists:
                if logical in ("contract", "version_file"):
                    if target.is_dir():
                        raise LayerError(
                            "refusing destination %s: directory where a file is expected"
                            % rel,
                            2,
                        )
                elif logical in names.DIRECTORY_KEYS:
                    if target.exists() and not target.is_dir():
                        raise LayerError(
                            "refusing foreign file at mapped destination %s" % rel, 2
                        )
                else:
                    if target.is_dir():
                        raise LayerError(
                            "refusing destination %s: directory where a file is expected"
                            % rel,
                            2,
                        )
                    if not names.is_owned(target, logical, family, protocol):
                        raise LayerError(
                            "refusing foreign file at mapped destination %s (no %s marker); move it or restore the layer"
                            % (rel, protocol),
                            2,
                        )
            resolved[logical] = rel
            continue

        candidate = _default_candidate(logical, family, resolved)
        used = {value.lower() for value in resolved.values()}
        guard = 0
        while True:
            guard += 1
            if guard > 64:
                raise LayerError("cannot resolve a free name for %s" % logical, 2)
            if candidate.lower() in used:
                candidate = names.prepend_q(candidate)
                continue
            target = repo.toplevel / candidate
            exists = target.exists() or target.is_symlink()
            if not exists:
                break
            if logical == "contract":
                if target.is_file():
                    break
                candidate = names.prepend_q(candidate)
                continue
            if logical == "version_file":
                candidate = names.prepend_q(candidate)
                continue
            if logical in names.DIRECTORY_KEYS:
                candidate = names.prepend_q(candidate)
                continue
            if target.is_file() and names.is_owned(target, logical, family, protocol):
                break
            candidate = names.prepend_q(candidate)
        resolved[logical] = candidate

    mapping = {
        "format": 1,
        "protocol": protocol,
        "family": family,
        "paths": resolved,
    }
    if external_version:
        mapping["external"] = {"version_file": "VERSION"}
    return mapping


# ----------------------------------------------------------------- templates/data


def _qproject_state(mapping, project_name, version, branch, updated):
    paths = mapping_paths(mapping)
    external = mapping.get("external")
    if isinstance(external, dict) and isinstance(external.get("version_file"), str):
        version_file = external["version_file"]
    else:
        version_file = paths.get("version_file", "VERSION")
    return {
        "schema": 1,
        "protocol": mapping["protocol"],
        "project": project_name,
        "version": version,
        "version_file": version_file,
        "branch": branch,
        "live_state": paths["live_state"],
        "agents": paths["agents"],
        "release_commit": None,
        "tag": None,
        "manifest": None,
        "manifest_n": None,
        "image": None,
        "image_id": None,
        "updated": updated,
    }


def _read_version_from_file(repo, relative, staged_fact):
    text = gitops.read_worktree_file(repo.toplevel / relative)
    if text is None and staged_fact:
        text = gitops.read_index_file(repo, relative)
    if not text:
        return None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[0] if lines else None


def _layer_state(repo, mapping, name):
    paths = mapping_paths(mapping)
    project_rel = paths["project"]
    existing_state = None
    text = gitops.read_worktree_file(repo.toplevel / project_rel)
    if text is None:
        mirror_file = mirror_dir(repo) / project_rel
        if mirror_file.is_file():
            try:
                text = mirror_file.read_bytes().decode("utf-8-sig", errors="replace")
            except OSError:
                text = None
    if text is not None:
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict) and data.get("protocol") == mapping["protocol"]:
            existing_state = data

    version_file = paths.get("version_file", "VERSION")
    if isinstance(mapping.get("external"), dict):
        version_file = mapping["external"].get("version_file", "VERSION")

    if existing_state is not None:
        version = str(existing_state.get("version") or "")
        project_name = str(existing_state.get("project") or name)
        branch = str(existing_state.get("branch") or "main")
        if not version:
            version = (
                _read_version_from_file(repo, version_file, version_file == "VERSION")
                or "0.1.0"
            )
        return {
            "existing": existing_state,
            "state": existing_state,
            "version": version,
            "project_name": project_name,
            "branch": branch,
            "version_file": version_file,
        }

    if "version_file" in paths:
        version = _read_version_from_file(repo, version_file, False) or "0.1.0"
    elif version_file == "VERSION":
        version = _read_version_from_file(repo, "VERSION", True) or "0.1.0"
    else:
        version = "0.1.0"
    updated = datetime.date.today().isoformat()
    state = _qproject_state(mapping, name, version, "main", updated)
    return {
        "existing": None,
        "state": state,
        "version": version,
        "project_name": name,
        "branch": "main",
        "version_file": version_file,
    }


def _render(template_name, replacements):
    text = read_data_text(template_name)
    for key, value in replacements.items():
        text = text.replace("{{%s}}" % key, str(value))
    return text


CREATED_KEYS = {
    "qdev": ("agents", "project", "live_state", "version_file"),
    "qhpc": ("agents", "project", "live_state", "version_file"),
    "qmath": (
        "agents",
        "project",
        "live_state",
        "version_file",
        "claims",
        "negatives",
        "probes",
    ),
}


def _active_base_keys(mapping):
    paths = mapping_paths(mapping)
    family = mapping.get("family", "qdev")
    keys = [key for key in CREATED_KEYS.get(family, ()) if key in paths]
    return keys


def _render_base_file(logical, info, mapping):
    paths = mapping_paths(mapping)
    family = mapping.get("family", "qdev")
    today = datetime.date.today().isoformat()
    state = info["state"]
    replacements = {
        "PROJECT": info["project_name"],
        "VERSION": info["version"],
        "BRANCH": info["branch"],
        "DATE": today,
        "AGENTS": paths.get("agents", "QAGENTS.md"),
        "PROJECT_FILE": paths.get("project", "QPROJECT.json"),
        "LIVE_STATE": paths.get("live_state", "QHANDOFF.md"),
        "CONTRACT": paths.get("contract", "QDEVhandoff.md"),
        "STATE": paths.get("state", "QSTATE.md"),
        "VERSION_FILE": info["version_file"],
        "CLAIMS": paths.get("claims", "QCLAIMS.md"),
        "NEGATIVES": paths.get("negatives", "QNEGATIVES.md"),
        "PROBES": paths.get("probes", "QPROBES.md"),
    }
    if logical == "agents":
        return _render("%s/AGENTS.md" % family, replacements)
    if logical == "live_state":
        return _render("%s/handoff.template.md" % family, replacements)
    if logical == "claims":
        return _render("qmath/claims.template.md", replacements)
    if logical == "negatives":
        return _render("qmath/negatives.template.md", replacements)
    if logical == "probes":
        return _render("qmath/probes.template.md", replacements)
    if logical == "project":
        return _json_text(state)
    if logical == "version_file":
        return info["version"].strip() + "\n"
    return ""


# ------------------------------------------------------------------- hook chaining


def _sh_quote(value):
    return "'" + str(value).replace("'", "'\\''") + "'"


def render_wrapper(hook_name, delegate_raw):
    raw = delegate_raw
    if os.name == "nt":
        raw = raw.replace("\\", "/")
    lines = [
        "#!/bin/sh",
        "# qp chain wrapper: %s (generated by qp init; do not edit)" % hook_name,
        "DELEGATE=%s" % _sh_quote(raw),
        'case "$DELEGATE" in',
        "    /*) ;;",
        "    [A-Za-z]:/*) ;;",
        "    *)",
        "        TOP=$(git rev-parse --show-toplevel 2>/dev/null) || {",
        '            echo "qp hook wrapper: cannot resolve relative delegate path $DELEGATE" >&2',
        "            exit 1",
        "        }",
        '        DELEGATE="$TOP/$DELEGATE"',
        "        ;;",
        "esac",
        'HOOK="$DELEGATE/%s"' % hook_name,
        'if [ -f "$HOOK" ] && [ -x "$HOOK" ]; then',
        '    "$HOOK" "$@"',
        "    STATUS=$?",
    ]
    if hook_name == "pre-commit":
        lines += [
            '    if [ "$STATUS" -ne 0 ]; then',
            '        exit "$STATUS"',
            "    fi",
            "fi",
            'QP=""',
            'SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1',
            'QP_FILE="$SCRIPT_DIR/../qp-path"',
            'if [ -f "$QP_FILE" ]; then',
            '    IFS= read -r QP < "$QP_FILE" || QP=""',
            "fi",
            'if [ -z "$QP" ] || [ ! -e "$QP" ]; then',
            '    FALLBACK=$(command -v qp 2>/dev/null || true)',
            '    if [ -n "$FALLBACK" ] && [ -e "$FALLBACK" ]; then',
            '        QP="$FALLBACK"',
            "    else",
            '        echo "pre-commit: qp not found (qp-path missing or invalid); commit blocked." >&2',
            '        echo "  Restore qp or bypass knowingly with: git commit --no-verify" >&2',
            "        exit 1",
            "    fi",
            "fi",
            '"$QP" hook pre-commit',
            "STATUS=$?",
            'if [ "$STATUS" -eq 126 ] || [ "$STATUS" -eq 127 ]; then',
            '    echo "pre-commit: qp cannot be executed; commit blocked." >&2',
            "    exit 1",
            "fi",
            'exit "$STATUS"',
        ]
    else:
        lines += [
            '    exit "$STATUS"',
            "fi",
            "exit 0",
        ]
    return "\n".join(lines) + "\n"


def _valid_delegate(delegate):
    if not isinstance(delegate, dict):
        return False
    if delegate.get("scope") not in DELEGATE_SCOPES:
        return False
    raw = delegate.get("raw")
    return isinstance(raw, str) and bool(raw)


def _normalize_previous_local(value):
    if value is None:
        return None
    if not isinstance(value, dict) or not isinstance(value.get("present"), bool):
        return None
    if value.get("present"):
        raw = value.get("raw")
        if isinstance(raw, str):
            return {"present": True, "raw": raw}
        return None
    return {"present": False, "raw": None}


def _external_delegate(repo, entries):
    candidates = []
    priority = {"system": 0, "global": 1, "worktree": 2, "command": 3}
    for index, (scope, raw) in enumerate(entries):
        if scope in ("local", "default"):
            continue
        if scope in priority:
            candidates.append((priority[scope], index, scope, raw))
    if candidates:
        best = max(candidates)
        return {"scope": best[2], "raw": best[3]}
    return {"scope": "default", "raw": gitops.forward_path(gitops.default_hooks_dir(repo))}


def _hook_setup(repo, existing_config):
    entries = gitops.config_show_scope(repo, "core.hooksPath")
    local_values = [value for scope, value in entries if scope == "local"]
    ours = hooks_dir(repo)

    def is_ours(raw):
        return gitops.paths_equal(
            gitops.resolve_delegate_path(raw, repo.toplevel), ours
        )

    if local_values and is_ours(local_values[-1]):
        hooks = existing_config.get("hooks") if isinstance(existing_config, dict) else None
        delegate = hooks.get("delegate") if isinstance(hooks, dict) else None
        previous = hooks.get("previous_local") if isinstance(hooks, dict) else None
        if not _valid_delegate(delegate):
            delegate = _external_delegate(repo, entries)
        previous = _normalize_previous_local(previous)
        return delegate, previous

    if local_values:
        raw = local_values[-1]
        return {"scope": "local", "raw": raw}, {"present": True, "raw": raw}

    return _external_delegate(repo, entries), None


def _create_runner(repo, zipapp_path=None):
    path = runner_path(repo)
    if zipapp_path is not None:
        body = (
            "#!/bin/sh\n"
            "# qp local launcher (generated by qp init; local git dir only)\n"
            "exec %s %s \"$@\"\n"
            % (
                _sh_quote(gitops.forward_path(sys.executable)),
                _sh_quote(gitops.forward_path(zipapp_path)),
            )
        )
    else:
        root = Path(__file__).resolve().parent.parent
        body = (
            "#!/bin/sh\n"
            "# qp local launcher (generated by qp init; local git dir only)\n"
            "PYTHONPATH=%s\n"
            "export PYTHONPATH\n"
            "exec %s -m qp \"$@\"\n"
            % (
                _sh_quote(gitops.forward_path(root)),
                _sh_quote(gitops.forward_path(sys.executable)),
            )
        )
    data = body.encode("utf-8")
    try:
        unchanged = path.read_bytes() == data
    except OSError:
        unchanged = False
    if not unchanged:
        _write_text_lf(path, body)
    if os.name != "nt":
        try:
            os.chmod(str(path), 0o755)
        except OSError:
            pass
    return path


def detect_qp_launcher(repo):
    env_launcher = os.environ.get("QP_LAUNCHER", "")
    if env_launcher:
        candidate = Path(env_launcher)
        try:
            if candidate.is_file():
                return gitops.forward_path(candidate)
        except OSError:
            pass
    package_init = Path(__file__).resolve().parent / "__init__.py"
    in_zipapp = not package_init.is_file()
    if not in_zipapp:
        return gitops.forward_path(_create_runner(repo))
    argv0 = sys.argv[0] if sys.argv else ""
    if argv0:
        candidate = Path(argv0)
        try:
            if candidate.is_file():
                lowered = str(candidate).lower()
                if lowered.endswith(".pyz"):
                    runner = _create_runner(repo, zipapp_path=candidate)
                    return gitops.forward_path(runner)
                if candidate.name.lower() in ("qp", "qp.exe", "qp.cmd"):
                    return gitops.forward_path(candidate)
        except OSError:
            pass
    found = shutil.which("qp")
    if found and Path(found).is_file():
        return gitops.forward_path(found)
    if os.name == "nt":
        found = shutil.which("qp.cmd")
        if found and Path(found).is_file():
            return gitops.forward_path(found)
    return gitops.forward_path(_create_runner(repo))


def _read_qp_path(repo):
    path = qp_path_file(repo)
    try:
        raw = path.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return None
    for line in raw.splitlines():
        value = line.strip()
        if value:
            return value
    return None


def _write_qp_path(repo, launcher):
    path = qp_path_file(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = str(launcher).strip() + "\n"
    path.write_bytes(text.encode("utf-8"))


def _launcher_version(path):
    candidate = Path(path)
    try:
        if not candidate.is_file():
            return None
    except OSError:
        return None
    if os.name == "nt":
        argv = ["cmd", "/c", str(candidate), "--version"]
    else:
        argv = [str(candidate), "--version"]
    try:
        completed = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    raw = completed.stdout or b""
    raw += b"\n" + (completed.stderr or b"")
    text = raw.decode("utf-8", errors="replace")
    match = re.search(r"\bqp\s+([^\s]+)", text)
    return match.group(1) if match else None


def _launcher_problem(repo, family):
    recorded = _read_qp_path(repo)
    recorded_exists = False
    if recorded:
        try:
            recorded_exists = Path(recorded).is_file()
        except OSError:
            recorded_exists = False
    current = gitops.forward_path(detect_qp_launcher(repo))
    problem = None
    if not recorded:
        problem = (
            "recorded launcher is missing (qp-path absent or empty); "
            "current is %s (qp %s at %s); run: qp init %s"
            % (__version__, __version__, current, family)
        )
    elif not recorded_exists:
        problem = (
            "recorded launcher is %s (missing); current is %s (qp %s at %s); "
            "run: qp init %s"
            % (recorded, __version__, __version__, current, family)
        )
    elif not gitops.paths_equal(recorded, current):
        version = _launcher_version(recorded)
        shown = "(qp %s)" % version if version else "(version unknown)"
        problem = (
            "recorded launcher is %s %s; current is %s (qp %s at %s); "
            "run: qp init %s"
            % (recorded, shown, __version__, __version__, current, family)
        )
    else:
        same_runner = gitops.paths_equal(recorded, runner_path(repo))
        if not same_runner:
            version = _launcher_version(recorded)
            if version != __version__:
                shown = "qp %s" % version if version else "version unknown"
                problem = (
                    "recorded launcher is %s (%s); current is %s "
                    "(qp %s at %s); run: qp init %s"
                    % (
                        recorded,
                        shown,
                        __version__,
                        __version__,
                        current,
                        family,
                    )
                )
    if problem is not None:
        try:
            _write_qp_path(repo, current)
            problem += (
                "; qp-path self-healed to %s, re-run qp verify"
                % current
            )
        except OSError:
            pass
    return problem


def heal_qp_path(repo):
    """Point qp-path at the current launcher; return True when rewritten."""
    current = gitops.forward_path(detect_qp_launcher(repo))
    recorded = _read_qp_path(repo)
    if recorded:
        try:
            if Path(recorded).is_file() and gitops.paths_equal(recorded, current):
                return False
        except OSError:
            pass
    _write_qp_path(repo, current)
    return True


def chain_hooks(repo):
    existing_config = load_config(repo)
    delegate, previous_local = _hook_setup(repo, existing_config)
    config = {}
    if isinstance(existing_config, dict):
        config.update(existing_config)
    config["format"] = 1
    config["engine"] = "qp"
    hooks_cfg = {}
    if isinstance(config.get("hooks"), dict):
        hooks_cfg.update(config["hooks"])
    hooks_cfg["delegate"] = delegate
    hooks_cfg["previous_local"] = previous_local
    config["hooks"] = hooks_cfg
    save_config(repo, config)

    hdir = hooks_dir(repo)
    hdir.mkdir(parents=True, exist_ok=True)
    for hook in HOOK_NAMES:
        path = hdir / hook
        path.write_bytes(render_wrapper(hook, delegate["raw"]).encode("utf-8"))
        if os.name != "nt":
            try:
                os.chmod(str(path), 0o755)
            except OSError:
                pass

    launcher = detect_qp_launcher(repo)
    qp_path = qp_path_file(repo)
    qp_path.parent.mkdir(parents=True, exist_ok=True)
    qp_path.write_bytes((launcher + "\n").encode("utf-8"))
    if not gitops.paths_equal(Path(launcher), runner_path(repo)):
        runner = runner_path(repo)
        try:
            if runner.exists():
                runner.unlink()
        except OSError:
            pass

    ours = gitops.forward_path(hdir)
    ok, err = gitops.config_local_set(repo, "core.hooksPath", ours)
    if not ok:
        raise LayerError("cannot set local core.hooksPath: %s" % err, 2)
    return config


# ------------------------------------------------------------------------ mirror


def refresh_mirror(repo, mapping):
    paths = mapping_paths(mapping)
    family = mapping.get("family", "qdev")
    protocol = mapping.get("protocol", "")
    mdir = mirror_dir(repo)
    sources = []
    for logical, rel in paths.items():
        if logical in names.DIRECTORY_KEYS:
            continue
        source = repo.toplevel / rel
        try:
            if not source.is_file():
                continue
            if not names.is_owned(source, logical, family, protocol):
                continue
            sources.append((rel, source))
        except OSError:
            pass
    for logical, rel in paths.items():
        if logical not in names.DIRECTORY_KEYS:
            continue
        base = repo.toplevel / rel
        try:
            if not base.is_dir():
                continue
        except OSError:
            continue
        for root, dirnames, filenames in os.walk(str(base)):
            dirnames.sort()
            filenames.sort()
            for filename in filenames:
                source = Path(root) / filename
                try:
                    if source.is_symlink() or not source.is_file():
                        continue
                    relpath = source.relative_to(repo.toplevel).as_posix()
                except (OSError, ValueError):
                    continue
                sources.append((relpath, source))
    if not sources:
        return
    try:
        mdir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    for rel, source in sources:
        target = mdir / rel
        try:
            data = source.read_bytes()
        except OSError:
            continue
        try:
            if target.is_file() and target.read_bytes() == data:
                continue
        except OSError:
            pass
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError:
            pass


# ------------------------------------------------------------------------- init


def _check_legacy(repo):
    tracked = gitops.ls_files_set(repo)
    entries = gitops.config_show_scope(repo, "core.hooksPath")
    hooks_legacy = any(
        value.replace("\\", "/").strip().rstrip("/") == "tools/hooks"
        for _scope, value in entries
    )
    both = "PROJECT.json" in tracked and "tools/check_memory.py" in tracked
    partial = hooks_legacy and (
        "PROJECT.json" in tracked or "tools/check_memory.py" in tracked
    )
    if both or partial:
        raise LayerError(
            "refusing legacy repo-mode project (tracked PROJECT.json/tools/check_memory.py or core.hooksPath=tools/hooks); no automatic migration",
            2,
        )


def init_family(repo, family, name, dry_run=False, out=None):
    out = out if out is not None else sys.stdout
    if family not in names.FAMILY_PROTOCOLS:
        raise LayerError("unknown family %r" % family, 2)
    if not isinstance(name, str) or not name.strip():
        raise LayerError("project name must not be empty", 2)
    _check_legacy(repo)

    existing = load_mapping(repo, missing_ok=True)
    if existing is not None:
        old_family = existing.get("family")
        if old_family and old_family != family:
            raise LayerError(
                "layer already installed for family %s; one memory core per repository"
                % old_family,
                2,
            )
        old_protocol = existing.get("protocol")
        if old_protocol and old_protocol != names.FAMILY_PROTOCOLS[family]:
            raise LayerError(
                "mismatched protocol %s in layer mapping" % old_protocol, 2
            )

    mapping = resolve_mapping(repo, family, existing)
    paths = mapping_paths(mapping)
    info = _layer_state(repo, mapping, name)

    base_keys = _active_base_keys(mapping)
    planned_create = []
    planned_keep = []
    for logical in base_keys:
        rel = paths[logical]
        target = repo.toplevel / rel
        if target.exists() or target.is_symlink():
            planned_keep.append(rel)
        else:
            planned_create.append(rel)

    if dry_run:
        print("qp init %s --dry-run: project %s" % (family, info["project_name"]), file=out)
        print(
            "would create: %s" % (", ".join(planned_create) if planned_create else "(none)"),
            file=out,
        )
        print(
            "would keep: %s" % (", ".join(planned_keep) if planned_keep else "(none)"),
            file=out,
        )
        print(
            "would write: %s, exclude %s, mirror %s, hooks %s"
            % (
                gitops.forward_path(names_path(repo)),
                gitops.forward_path(exclude_path(repo)),
                gitops.forward_path(mirror_dir(repo)),
                gitops.forward_path(hooks_dir(repo)),
            ),
            file=out,
        )
        return 0

    created = []
    kept = []
    for logical in base_keys:
        rel = paths[logical]
        target = repo.toplevel / rel
        if target.exists() or target.is_symlink():
            kept.append(rel)
            continue
        mirror_source = mirror_dir(repo) / rel
        if mirror_source.is_file():
            try:
                data = mirror_source.read_bytes()
            except OSError:
                data = None
            if data is not None:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                created.append(rel)
                continue
        content = _render_base_file(logical, info, mapping)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))
        created.append(rel)

    save_mapping(repo, mapping)
    update_exclude_add(repo, layer_exclude_patterns(mapping))
    refresh_mirror(repo, mapping)
    chain_hooks(repo)

    print(
        "qp init %s: layer for %s (%s)"
        % (family, info["project_name"], mapping["protocol"]),
        file=out,
    )
    print(
        "created: %s" % (", ".join(created) if created else "(none)"), file=out
    )
    print("kept: %s" % (", ".join(kept) if kept else "(none)"), file=out)
    print("mapping: %s" % gitops.forward_path(names_path(repo)), file=out)
    print("exclude: %s" % gitops.forward_path(exclude_path(repo)), file=out)
    print("hooks: %s (local core.hooksPath)" % gitops.forward_path(hooks_dir(repo)), file=out)
    print("mirror: %s" % gitops.forward_path(mirror_dir(repo)), file=out)
    print("next: qp verify", file=out)
    return 0


# -------------------------------------------------------------------------- add


def _project_name(repo, mapping):
    paths = mapping_paths(mapping)
    project_rel = paths.get("project")
    if project_rel:
        text = gitops.read_worktree_file(repo.toplevel / project_rel)
        if text:
            try:
                data = json.loads(text)
            except ValueError:
                data = None
            if isinstance(data, dict) and isinstance(data.get("project"), str):
                value = data["project"].strip()
                if value:
                    return value
    return repo.toplevel.name


def _extension_content(repo, mapping, logical, project_name):
    if logical == "bugs":
        text = read_data_text("qdebug/bugs.template.md")
        return text.replace("{{PROJECT}}", project_name)
    if logical == "measure":
        return read_data_text("qmeasure/QMEASURE.json")
    if logical == "bench":
        return read_data_text("qbench/qbench.json")
    return ""


def _plan_extension(repo, mapping, extension):
    paths = mapping_paths(mapping)
    family = mapping.get("family")
    protocol = mapping.get("protocol")
    if family not in names.FAMILY_PROTOCOLS or protocol != names.FAMILY_PROTOCOLS[family]:
        raise LayerError(
            "unsupported core protocol/family (%r, %r); run `qp init qdev|qhpc|qmath` first"
            % (protocol, family),
            2,
        )
    allowed = names.EXTENSION_CORES[extension]
    if protocol not in allowed:
        if extension == "qmeasure" and protocol == names.PROTOCOL_QMATH:
            raise LayerError(
                "requires a QDev-1 or QHPC-1 core; QMath-1 is out of scope", 2
            )
        raise LayerError(
            "%s requires one of: %s (found %s)"
            % (extension, ", ".join(allowed), protocol),
            2,
        )
    targets = names.EXTENSION_TARGETS[extension]
    resolved = dict(paths)
    to_create = []
    kept = []
    for logical in targets:
        if logical in paths:
            rel = paths[logical]
            target = repo.toplevel / rel
            exists = target.exists() or target.is_symlink()
            if exists:
                if logical in names.DIRECTORY_KEYS:
                    if not target.is_dir():
                        raise LayerError(
                            "refusing foreign file at mapped destination %s" % rel, 2
                        )
                else:
                    if target.is_dir():
                        raise LayerError(
                            "refusing destination %s: directory where a file is expected"
                            % rel,
                            2,
                        )
                    if not names.is_owned(target, logical, family, protocol):
                        raise LayerError(
                            "refusing foreign file at mapped destination %s (missing %s marker); nothing written"
                            % (rel, names.EXTENSION_PROTOCOLS[extension]),
                            2,
                        )
                    kept.append(rel)
            else:
                to_create.append((logical, rel))
            continue
        if logical == "bench":
            base_dir = resolved.get("bench_dir") or names.NAME_TABLE["bench_dir"]
            default_path = names.NAME_TABLE["bench"]
            name = default_path.split("/", 1)[1] if "/" in default_path else default_path
            candidate = base_dir.rstrip("/") + "/" + name
        else:
            candidate = names.default_path(logical, "qdev")
        guard = 0
        while True:
            guard += 1
            if guard > 64:
                raise LayerError("cannot resolve a free name for %s" % logical, 2)
            target = repo.toplevel / candidate
            exists = target.exists() or target.is_symlink()
            if not exists:
                break
            if logical in names.DIRECTORY_KEYS:
                candidate = names.prepend_q(candidate)
                continue
            if target.is_file() and names.is_owned(target, logical, family, protocol):
                break
            candidate = names.prepend_q(candidate)
        resolved[logical] = candidate
        target = repo.toplevel / candidate
        if target.exists() or target.is_symlink():
            kept.append(candidate)
        else:
            to_create.append((logical, candidate))
    new_mapping = {}
    for key, value in mapping.items():
        new_mapping[key] = value
    new_paths = {}
    raw_paths = mapping.get("paths")
    if isinstance(raw_paths, dict):
        new_paths.update(raw_paths)
    for key in targets:
        new_paths[key] = resolved[key]
    new_mapping["paths"] = new_paths
    return new_mapping, to_create, kept


def add_extension(repo, extension, dry_run=False, out=None):
    out = out if out is not None else sys.stdout
    if extension not in names.EXTENSIONS:
        raise LayerError("unknown extension %r" % extension, 2)
    mapping = load_mapping(repo)
    new_mapping, to_create, kept = _plan_extension(repo, mapping, extension)
    mapping_changed = new_mapping.get("paths") != mapping.get("paths")
    created_dirs = [
        rel for logical, rel in to_create if logical in names.DIRECTORY_KEYS
    ]
    created_files = [
        (logical, rel)
        for logical, rel in to_create
        if logical not in names.DIRECTORY_KEYS
    ]
    project_name = _project_name(repo, mapping)

    if dry_run:
        print(
            "qp add %s --dry-run: extension for %s (%s)"
            % (extension, mapping.get("family"), mapping.get("protocol")),
            file=out,
        )
        planned = [rel + "/" for rel in created_dirs] + [
            rel for _logical, rel in created_files
        ]
        print(
            "would create: %s" % (", ".join(planned) if planned else "(none)"),
            file=out,
        )
        print(
            "would keep: %s" % (", ".join(kept) if kept else "(none)"),
            file=out,
        )
        print(
            "would write: %s, exclude %s, mirror %s"
            % (
                gitops.forward_path(names_path(repo)),
                gitops.forward_path(exclude_path(repo)),
                gitops.forward_path(mirror_dir(repo)),
            ),
            file=out,
        )
        return 0

    if not to_create and not mapping_changed:
        print(
            "qp add %s: already installed; skipped (%s)"
            % (extension, ", ".join(kept) if kept else "no changes"),
            file=out,
        )
        return 0

    created = []
    for rel in created_dirs:
        target = repo.toplevel / rel
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise LayerError("cannot create %s: %s" % (rel, exc), 2)
        created.append(rel + "/")
    for logical, rel in created_files:
        target = repo.toplevel / rel
        if target.exists() or target.is_symlink():
            if target.is_file() and names.is_owned(
                target, logical, mapping.get("family"), mapping.get("protocol")
            ):
                kept.append(rel)
                continue
            raise LayerError(
                "refusing foreign file at destination %s (missing marker); nothing written"
                % rel,
                2,
            )
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise LayerError("cannot create parent of %s: %s" % (rel, exc), 2)
        content = _extension_content(repo, new_mapping, logical, project_name)
        try:
            _write_text_lf(target, content)
        except OSError as exc:
            raise LayerError("cannot write %s: %s" % (rel, exc), 2)
        created.append(rel)

    save_mapping(repo, new_mapping)
    update_exclude_add(repo, layer_exclude_patterns(new_mapping))
    refresh_mirror(repo, new_mapping)

    print(
        "qp add %s: extension for %s (%s)"
        % (extension, mapping.get("family"), mapping.get("protocol")),
        file=out,
    )
    print("created: %s" % (", ".join(created) if created else "(none)"), file=out)
    print("skipped: %s" % (", ".join(kept) if kept else "(none)"), file=out)
    print("mapping: %s" % gitops.forward_path(names_path(repo)), file=out)
    print("next: qp verify", file=out)
    return 0


# ----------------------------------------------------------------------- status


def status(repo, out=None):
    out = out if out is not None else sys.stdout
    mapping = load_mapping(repo)
    paths = mapping_paths(mapping)
    family = mapping.get("family", "?")
    protocol = mapping.get("protocol", "?")
    project_name = "?"
    project_rel = paths.get("project")
    if project_rel:
        text = gitops.read_worktree_file(repo.toplevel / project_rel)
        if text:
            try:
                data = json.loads(text)
            except ValueError:
                data = None
            if isinstance(data, dict) and data.get("project"):
                project_name = str(data.get("project"))
    print("qp layer: present (%s, %s, project %s)" % (family, protocol, project_name), file=out)
    installed = names.installed_extensions(paths)
    print(
        "extensions: %s" % (", ".join(installed) if installed else "(none)"),
        file=out,
    )
    print("worktree: %s" % repo.toplevel, file=out)
    order = [key for key in names.ACTIVE_KEYS if key in paths]
    for key in sorted(paths):
        if key not in order:
            order.append(key)
    print("names: " + ", ".join("%s=%s" % (key, paths[key]) for key in order), file=out)
    contract_rel = paths.get("contract")
    if contract_rel:
        if (repo.toplevel / contract_rel).is_file():
            print("contract %s: present" % contract_rel, file=out)
        else:
            print(
                "contract %s: missing (optional; verify does not require it)"
                % contract_rel,
                file=out,
            )
    print("mirror: %s" % gitops.forward_path(mirror_dir(repo)), file=out)
    return 0


# ---------------------------------------------------------------------- restore


def restore(repo, out=None):
    out = out if out is not None else sys.stdout
    mapping = load_mapping(repo)
    paths = mapping_paths(mapping)
    file_paths = {
        rel for key, rel in paths.items() if key not in names.DIRECTORY_KEYS
    }
    dir_prefixes = [
        rel.rstrip("/") + "/"
        for key, rel in paths.items()
        if key in names.DIRECTORY_KEYS
    ]
    mdir = mirror_dir(repo)
    restored = []
    if mdir.is_dir():
        for root, dirnames, filenames in os.walk(str(mdir)):
            dirnames.sort()
            filenames.sort()
            for filename in filenames:
                source = Path(root) / filename
                rel = source.relative_to(mdir).as_posix()
                allowed = rel in file_paths or any(
                    rel.startswith(prefix) for prefix in dir_prefixes
                )
                if not allowed:
                    continue
                destination = repo.toplevel / rel
                if destination.exists() or destination.is_symlink():
                    continue
                try:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(source.read_bytes())
                    restored.append(rel)
                except OSError as exc:
                    print(
                        "qp restore: cannot restore %s: %s" % (rel, exc),
                        file=sys.stderr,
                    )
                    return 1
    if restored:
        for rel in restored:
            print("restored: %s" % rel, file=out)
        print(
            "qp restore: restored %d file(s) from %s" % (len(restored), mdir),
            file=out,
        )
    else:
        print("qp restore: nothing to restore (mirror: %s)" % mdir, file=out)
    return 0


# -------------------------------------------------------------------- uninstall


def _other_installed_worktrees(repo):
    results = []
    try:
        current_top = os.path.normcase(os.path.realpath(str(repo.toplevel)))
        current_gd = os.path.normcase(os.path.realpath(str(repo.gitdir)))
    except OSError:
        return results
    for worktree in gitops.worktree_list(repo):
        try:
            if not worktree.is_dir():
                continue
            real = os.path.normcase(os.path.realpath(str(worktree)))
        except OSError:
            continue
        if real == current_top:
            continue
        other = gitops.repo_at(worktree)
        if other is None:
            continue
        try:
            other_gd = os.path.normcase(os.path.realpath(str(other.gitdir)))
        except OSError:
            continue
        if other_gd == current_gd:
            continue
        if not names_path(other).is_file():
            continue
        try:
            mapping = load_mapping(other)
        except LayerError:
            continue
        results.append(mapping)
    return results


def _stdin_is_tty():
    try:
        if not sys.stdin.isatty():
            return False
    except (AttributeError, ValueError, OSError):
        return False
    if os.name == "nt":
        try:
            import ctypes
            import msvcrt

            handle = msvcrt.get_osfhandle(sys.stdin.fileno())
            mode = ctypes.c_uint32()
            if not ctypes.windll.kernel32.GetConsoleMode(
                ctypes.c_void_p(handle), ctypes.byref(mode)
            ):
                return False
        except (OSError, ValueError, AttributeError):
            return False
    return True


def _remove_owned_directory(directory, toplevel):
    """Remove QBench-owned artifacts under a mapped directory, then empty dirs."""
    removed = []
    try:
        if not directory.is_dir():
            return removed
    except OSError:
        return removed
    for root, dirnames, filenames in os.walk(str(directory), topdown=False):
        for filename in sorted(filenames):
            path = Path(root) / filename
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict) or data.get("protocol") != "QBench-1":
                continue
            try:
                path.unlink()
                removed.append(path.relative_to(toplevel).as_posix())
            except (OSError, ValueError):
                pass
        for dirname in sorted(dirnames):
            sub = Path(root) / dirname
            try:
                sub.rmdir()
            except OSError:
                pass
    try:
        directory.rmdir()
    except OSError:
        pass
    return removed


def uninstall(repo, force=False, out=None):
    out = out if out is not None else sys.stdout
    mapping = load_mapping(repo)
    paths = mapping_paths(mapping)
    family = mapping.get("family", "qdev")
    protocol = mapping.get("protocol", names.FAMILY_PROTOCOLS.get(family, ""))
    file_keys = [
        key for key in paths if key not in names.DIRECTORY_KEYS
    ]
    existing = [
        paths[key]
        for key in file_keys
        if (repo.toplevel / paths[key]).exists()
        or (repo.toplevel / paths[key]).is_symlink()
    ]

    if not force:
        is_tty = _stdin_is_tty()
        if not is_tty:
            print(
                "qp uninstall: refusing without a TTY; pass --force to remove this worktree's layer.",
                file=out,
            )
            for rel in existing:
                print("  file: %s" % rel, file=out)
            return 2
        print("qp uninstall: this worktree's layer files:", file=out)
        for rel in existing:
            print("  %s" % rel, file=out)
        try:
            answer = input("Remove the qp layer from %s? [y/N] " % repo.toplevel)
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("qp uninstall: cancelled", file=out)
            return 1

    removed = []
    kept_files = []
    for key in file_keys:
        rel = paths[key]
        destination = repo.toplevel / rel
        if not destination.exists() and not destination.is_symlink():
            continue
        if not destination.is_file():
            kept_files.append(rel)
            continue
        if key == "version_file":
            owned = True
        elif key == "contract":
            marker = names.marker_for("contract", protocol)
            try:
                text = destination.read_bytes().decode("utf-8", errors="replace")
            except OSError:
                text = ""
            owned = bool(marker) and marker in text
        else:
            owned = names.is_owned(destination, key, family, protocol)
        if not owned:
            kept_files.append(rel)
            continue
        try:
            destination.unlink()
        except OSError as exc:
            print(
                "qp uninstall: cannot remove %s: %s" % (rel, exc), file=sys.stderr
            )
            return 1
        removed.append(rel)

    for key in names.DIRECTORY_KEYS:
        if key in paths:
            directory = repo.toplevel / paths[key]
            removed.extend(_remove_owned_directory(directory, repo.toplevel))

    others = _other_installed_worktrees(repo)

    for local_file in (names_path(repo), proofs_path(repo)):
        try:
            if local_file.exists():
                local_file.unlink()
        except OSError:
            pass
    try:
        if mirror_dir(repo).exists():
            shutil.rmtree(str(mirror_dir(repo)))
    except OSError:
        pass
    try:
        (repo.gitdir / "qprotocol").rmdir()
    except OSError:
        pass

    if others:
        other_patterns = set()
        for other_mapping in others:
            other_patterns.update(layer_exclude_patterns(other_mapping))
        remove_patterns = set(layer_exclude_patterns(mapping)) - other_patterns
        update_exclude_remove(repo, remove_patterns, clear_block=False)
    else:
        update_exclude_remove(repo, set(), clear_block=True)
        config = load_config(repo)
        hooks_cfg = config.get("hooks") if isinstance(config, dict) else None
        previous_local = (
            hooks_cfg.get("previous_local") if isinstance(hooks_cfg, dict) else None
        )
        local_values = gitops.config_local_get_all(repo, "core.hooksPath")
        if local_values:
            effective = local_values[-1]
            resolved = gitops.resolve_delegate_path(effective, repo.toplevel)
            if gitops.paths_equal(resolved, hooks_dir(repo)):
                if (
                    isinstance(previous_local, dict)
                    and previous_local.get("present")
                    and isinstance(previous_local.get("raw"), str)
                ):
                    ok, err = gitops.config_local_set(
                        repo, "core.hooksPath", previous_local["raw"]
                    )
                    if not ok:
                        print(
                            "qp uninstall: cannot restore core.hooksPath: %s"
                            % err,
                            file=sys.stderr,
                        )
                        return 1
                else:
                    gitops.config_local_unset(repo, "core.hooksPath")
        try:
            if hooks_dir(repo).exists():
                shutil.rmtree(str(hooks_dir(repo)))
        except OSError:
            pass
        for extra in (config_path(repo), qp_path_file(repo), runner_path(repo)):
            try:
                if extra.exists():
                    extra.unlink()
            except OSError:
                pass
        try:
            shared_dir(repo).rmdir()
        except OSError:
            pass
    try:
        (repo.gitdir / "qprotocol").rmdir()
    except OSError:
        pass

    for rel in removed:
        print("removed: %s" % rel, file=out)
    for rel in kept_files:
        print("kept (not a qp layer file): %s" % rel, file=out)
    print(
        "qp uninstall: removed %d file(s) from %s" % (len(removed), repo.toplevel),
        file=out,
    )
    return 0


# ------------------------------------------------------------------------ verify


def verify(repo, out=None):
    out = out if out is not None else sys.stdout
    mapping = load_mapping(repo)
    paths = mapping_paths(mapping)
    family = mapping.get("family")
    protocol = mapping.get("protocol")
    if family not in names.FAMILY_PROTOCOLS:
        raise LayerError("unsupported family in layer mapping: %r" % family, 2)
    if protocol != names.FAMILY_PROTOCOLS[family]:
        raise LayerError(
            "mapping protocol %r does not match family %s" % (protocol, family), 2
        )

    layer_problems = []
    ignore_problems = []
    hook_problems = []
    state_problems = []

    launcher_problem = _launcher_problem(repo, family)
    if launcher_problem:
        hook_problems.append(launcher_problem)

    base_keys = names.base_keys(family)
    for key in base_keys:
        if key == "version_file" and mapping.get("external"):
            continue
        if key not in paths:
            layer_problems.append("mapping missing logical name %s" % key)
    if len(set(paths.values())) != len(paths):
        layer_problems.append("mapping maps two logical names to one path")
    installed_exts = names.installed_extensions(paths)
    for extension in names.incomplete_extensions(paths):
        layer_problems.append("incomplete extension mapping: %s" % extension)
    for extension in installed_exts:
        f = names.FAMILY_PROTOCOLS[family]
        if f not in names.EXTENSION_CORES[extension]:
            layer_problems.append(
                "extension %s is not supported on %s/%s"
                % (extension, family, f)
            )

    state_data = None
    project_rel = paths.get("project")
    if project_rel:
        text = gitops.read_worktree_file(repo.toplevel / project_rel)
        if text:
            try:
                data = json.loads(text)
            except ValueError:
                data = None
            if isinstance(data, dict):
                state_data = data
    if isinstance(state_data, dict):
        if state_data.get("protocol") != protocol:
            layer_problems.append(
                "%s declares protocol %r, expected %s"
                % (project_rel, state_data.get("protocol"), protocol)
            )
        if "agents" in paths and state_data.get("agents") != paths["agents"]:
            layer_problems.append(
                "%s agents=%r does not match mapping %s"
                % (project_rel, state_data.get("agents"), paths["agents"])
            )
        if "live_state" in paths and state_data.get("live_state") != paths["live_state"]:
            layer_problems.append(
                "%s live_state=%r does not match mapping %s"
                % (project_rel, state_data.get("live_state"), paths["live_state"])
            )
        if "version_file" in paths and state_data.get("version_file") != paths["version_file"]:
            layer_problems.append(
                "%s version_file=%r does not match mapping %s"
                % (
                    project_rel,
                    state_data.get("version_file"),
                    paths["version_file"],
                )
            )

    required_files = ["agents", "project", "live_state"]
    if "version_file" in paths:
        required_files.append("version_file")
    if family == "qmath":
        required_files.extend(("claims", "negatives", "probes"))
    for extension in installed_exts:
        for key in names.EXTENSION_TARGETS[extension]:
            if key not in names.DIRECTORY_KEYS:
                required_files.append(key)
    for key in required_files:
        rel = paths.get(key)
        if not rel:
            continue
        target = repo.toplevel / rel
        if not target.is_file():
            layer_problems.append("missing layer file %s" % rel)
    for key in names.DIRECTORY_KEYS:
        if key in paths:
            target = repo.toplevel / paths[key]
            if not target.is_dir():
                layer_problems.append("missing mapped directory %s" % paths[key])
    for key, rel in paths.items():
        if key in names.DIRECTORY_KEYS:
            target = repo.toplevel / rel
            if target.exists() and not target.is_dir():
                layer_problems.append("mapped directory %s is not a directory" % rel)
            continue
        if key == "contract":
            continue
        target = repo.toplevel / rel
        if not target.is_file():
            continue
        if key == "version_file":
            continue
        if not names.is_owned(target, key, family, protocol):
            layer_problems.append("%s is not a qp layer file (missing marker)" % rel)

    required_patterns = set(layer_exclude_patterns(mapping))
    try:
        block_patterns = read_exclude_patterns(repo)
    except LayerError as exc:
        block_patterns = None
        ignore_problems.append(str(exc))
    if block_patterns is None:
        if not ignore_problems:
            ignore_problems.append(
                "qp exclude block missing in %s" % gitops.forward_path(exclude_path(repo))
            )
    else:
        missing = sorted(required_patterns - set(block_patterns))
        if missing:
            ignore_problems.append(
                "exclude pattern(s) missing: " + ", ".join(missing)
            )
    for key, rel in paths.items():
        check_rel = rel.rstrip("/") + "/" if key in names.DIRECTORY_KEYS else rel
        if not gitops.check_ignore(repo, check_rel):
            ignore_problems.append("not ignored: %s" % rel)
    leaks = leaked_layer_paths(repo, mapping)
    if leaks:
        ignore_problems.append(
            "tracked or staged layer path(s): " + ", ".join(sorted(leaks))
        )

    ours = hooks_dir(repo)
    local_values = gitops.config_local_get_all(repo, "core.hooksPath")
    if not local_values:
        hook_problems.append(
            "local core.hooksPath is not set (expected %s); run `qp init %s`"
            % (gitops.forward_path(ours), family)
        )
    else:
        effective = local_values[-1]
        resolved = gitops.resolve_delegate_path(effective, repo.toplevel)
        if not gitops.paths_equal(resolved, ours):
            hook_problems.append(
                "local core.hooksPath is %s, expected %s; another tool may have overwritten it; re-run `qp init %s`"
                % (effective, gitops.forward_path(ours), family)
            )

    missing_wrappers = []
    bad_wrappers = []
    if not ours.is_dir():
        hook_problems.append("hooks directory missing: %s" % gitops.forward_path(ours))
    else:
        for hook in HOOK_NAMES:
            wrapper = ours / hook
            if not wrapper.is_file():
                missing_wrappers.append(hook)
                continue
            try:
                text = wrapper.read_bytes().decode("utf-8", errors="replace")
            except OSError:
                missing_wrappers.append(hook)
                continue
            if (HOOK_MARKER_PREFIX + hook) not in text:
                bad_wrappers.append(hook)
                continue
            if os.name != "nt":
                try:
                    mode = wrapper.stat().st_mode
                    if not (mode & 0o111):
                        bad_wrappers.append(hook + " (not executable)")
                except OSError:
                    bad_wrappers.append(hook)
        if missing_wrappers:
            hook_problems.append(
                "missing hook wrappers: " + ", ".join(missing_wrappers)
            )
        if bad_wrappers:
            hook_problems.append(
                "invalid hook wrappers: " + ", ".join(sorted(set(bad_wrappers)))
            )

    config = load_config(repo)
    hooks_cfg = config.get("hooks") if isinstance(config, dict) else None
    delegate = hooks_cfg.get("delegate") if isinstance(hooks_cfg, dict) else None
    delegate_desc = "recorded"
    if not _valid_delegate(delegate):
        hook_problems.append(
            "delegate setup not recorded in %s; re-run `qp init %s`"
            % (gitops.forward_path(config_path(repo)), family)
        )
    else:
        raw = delegate["raw"]
        scope = delegate["scope"]
        resolved = gitops.resolve_delegate_path(raw, repo.toplevel)
        try:
            desc_path = gitops.forward_path(resolved)
        except OSError:
            desc_path = raw
        delegate_desc = "%s:%s" % (scope, desc_path)
        try:
            if resolved.exists() and not resolved.is_dir():
                hook_problems.append(
                    "recorded delegate path is not a directory: %s" % resolved
                )
        except OSError:
            hook_problems.append(
                "recorded delegate path cannot be resolved: %s" % raw
            )
    if isinstance(hooks_cfg, dict) and "previous_local" in hooks_cfg:
        previous = hooks_cfg.get("previous_local")
        if previous is not None and not (
            isinstance(previous, dict)
            and isinstance(previous.get("present"), bool)
            and (
                (previous.get("present") and isinstance(previous.get("raw"), str))
                or (not previous.get("present"))
            )
        ):
            hook_problems.append("invalid previous_local record in config")

    from .checks import runner

    buffer = io.StringIO()
    state_check_code = runner.run_checks(
        repo, staged=False, out=buffer, refresh=False, heal_launcher=False
    )
    if state_check_code != 0:
        lines = [line.strip() for line in buffer.getvalue().splitlines() if line.strip()]
        detail = lines[-1] if lines else "exit %d" % state_check_code
        for line in reversed(lines):
            if (
                line.startswith("FAIL")
                or "checks failed" in line
                or "violation" in line
                or "configuration error" in line
                or "missing" in line
                or "unsupported" in line
            ):
                detail = line
                break
        state_problems.append(
            "qp check failed (exit %d): %s" % (state_check_code, detail)
        )

    try:
        refresh_mirror(repo, mapping)
    except LayerError:
        pass

    def line(label, problems, ok_text):
        if problems:
            return "%s: FAIL - %s" % (label, "; ".join(problems))
        return "%s: OK - %s" % (label, ok_text)

    lines = [
        line(
            "layer",
            layer_problems,
            "%s/%s, base files present" % (family, protocol),
        ),
        line(
            "ignore/leak",
            ignore_problems,
            "%d mapped path(s) ignored, none tracked/staged" % len(paths),
        ),
        line(
            "hook",
            hook_problems,
            "active (chained delegate %s; %d wrappers)" % (delegate_desc, len(HOOK_NAMES)),
        ),
        line("state", state_problems, "qp check passed"),
    ]
    all_problems = (
        layer_problems + ignore_problems + hook_problems + state_problems
    )
    if all_problems:
        lines.append(
            "qp verify: FAILED (%d problem(s)); fix or re-run `qp init %s`. "
            "Note: git clean removes the ignored layer; qp restore recovers it from the mirror."
            % (len(all_problems), family)
        )
        if (
            state_check_code == 2
            and not (layer_problems or ignore_problems or hook_problems)
        ):
            code = 2
        else:
            code = 1
    else:
        lines.append(
            "qp verify: OK (note: git clean -fdx/-fdX removes the ignored layer; use qp restore)"
        )
        code = 0
    for entry in lines:
        print(entry, file=out)
    return code
