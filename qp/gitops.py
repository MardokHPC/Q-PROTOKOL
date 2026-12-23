"""Git plumbing helpers for qp (read-mostly; only core.hooksPath is written)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

GIT_TIMEOUT = 120


class Repo:
    def __init__(self, toplevel, gitdir, common_dir):
        self.toplevel = Path(toplevel)
        self.gitdir = Path(gitdir)
        self.common_dir = Path(common_dir)


def _decode(data):
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return data or ""


def run_git(args, cwd, binary=False, timeout=GIT_TIMEOUT):
    env = os.environ.copy()
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    try:
        completed = subprocess.run(
            ("git",) + tuple(args),
            cwd=str(cwd),
            env=env,
            capture_output=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, b"", str(exc).encode("utf-8", errors="replace")
    if binary:
        return completed.returncode, completed.stdout, _decode(completed.stderr)
    return (
        completed.returncode,
        _decode(completed.stdout),
        _decode(completed.stderr),
    )


def _resolve_from(base, value):
    path = Path(value)
    if not path.is_absolute():
        path = Path(base) / path
    return path.resolve()


def find_repo(start=None):
    cwd = str(start if start is not None else os.getcwd())
    try:
        if start is not None and not os.path.isdir(cwd):
            return None
    except OSError:
        return None
    code, out, _err = run_git(("rev-parse", "--show-toplevel"), cwd=cwd)
    if code != 0:
        return None
    top_text = _decode(out).strip()
    if not top_text:
        return None
    toplevel = Path(top_text).resolve()
    gd_code, gd_out, _err = run_git(("rev-parse", "--git-dir"), cwd=str(toplevel))
    cd_code, cd_out, _err = run_git(("rev-parse", "--git-common-dir"), cwd=str(toplevel))
    if gd_code != 0 or cd_code != 0:
        return None
    gd_text = _decode(gd_out).strip()
    cd_text = _decode(cd_out).strip()
    if not gd_text or not cd_text:
        return None
    return Repo(
        toplevel,
        _resolve_from(toplevel, gd_text),
        _resolve_from(toplevel, cd_text),
    )


def git(repo, *args, **kwargs):
    return run_git(args, cwd=str(repo.toplevel), **kwargs)


def ls_files(repo):
    code, out, _err = git(repo, "ls-files", "-z", binary=True)
    if code != 0:
        return []
    result = []
    for entry in out.split(b"\x00"):
        if entry:
            result.append(entry.decode("utf-8", errors="surrogateescape"))
    return result


def ls_files_set(repo):
    return set(ls_files(repo))


def is_tracked(repo, relative):
    return relative in ls_files_set(repo)


def read_index_file(repo, relative, binary=False):
    code, out, _err = git(
        repo, "--literal-pathspecs", "ls-files", "-s", "--", relative
    )
    if code != 0:
        return None
    entry = _decode(out).strip()
    if not entry:
        return None
    if entry.split(" ", 1)[0] not in ("100644", "100755"):
        return None
    code, data, _err = git(repo, "show", ":" + relative, binary=True)
    if code != 0:
        return None
    if binary:
        return data
    return _decode(data).lstrip("\ufeff")


def read_worktree_file(path, binary=False):
    path = Path(path)
    try:
        if binary:
            return path.read_bytes()
        return path.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return None


def check_ignore(repo, relative):
    """Return True when git says the path is ignored (check-ignore --no-index)."""
    code, _out, _err = git(
        repo, "check-ignore", "--no-index", "-q", "--", relative
    )
    return code == 0


def config_show_scope(repo, key):
    code, out, _err = git(repo, "config", "--show-scope", "--get-all", key)
    if code != 0:
        return []
    entries = []
    for raw_line in _decode(out).splitlines():
        line = raw_line.rstrip("\r")
        if not line:
            continue
        if "\t" in line:
            scope, value = line.split("\t", 1)
        elif " " in line:
            scope, value = line.split(" ", 1)
        else:
            continue
        entries.append((scope.strip(), value))
    return entries


def config_local_get_all(repo, key):
    code, out, _err = git(repo, "config", "--local", "--get-all", key)
    if code != 0:
        return []
    return [line.rstrip("\r") for line in _decode(out).splitlines()]


def config_local_set(repo, key, value):
    code, _out, err = git(repo, "config", "--local", "--replace-all", key, value)
    return code == 0, err.strip()


def config_local_unset(repo, key):
    code, _out, _err = git(repo, "config", "--local", "--unset-all", key)
    return code in (0, 5)


def default_hooks_dir(repo):
    code, out, _err = git(repo, "rev-parse", "--git-path", "hooks")
    if code != 0:
        return (repo.common_dir / "hooks").resolve()
    text = _decode(out).strip()
    if not text:
        return (repo.common_dir / "hooks").resolve()
    return _resolve_from(repo.toplevel, text)


def worktree_list(repo):
    code, out, _err = git(repo, "worktree", "list", "--porcelain")
    if code != 0:
        return []
    paths = []
    for raw_line in _decode(out).splitlines():
        line = raw_line.rstrip("\r")
        if line.startswith("worktree "):
            value = line[len("worktree ") :]
            if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
                try:
                    value = value[1:-1].replace('\\"', '"').replace("\\\\", "\\")
                except ValueError:
                    pass
            paths.append(Path(value))
    return paths


def repo_at(path):
    try:
        if not Path(path).is_dir():
            return None
    except OSError:
        return None
    return find_repo(start=path)


def forward_path(path):
    return os.path.abspath(str(path)).replace("\\", "/")


def paths_equal(first, second):
    try:
        a = os.path.normcase(os.path.realpath(os.path.abspath(str(first))))
        b = os.path.normcase(os.path.realpath(os.path.abspath(str(second))))
    except OSError:
        return False
    return a == b


def resolve_delegate_path(raw, toplevel):
    if os.path.isabs(raw) or re.match(r"^[A-Za-z]:[\\/]", raw):
        return Path(raw)
    return Path(toplevel) / raw


def write_tree(repo):
    """Return (tree_sha, error) for the current index."""
    code, out, err = git(repo, "write-tree")
    if code != 0:
        message = err.strip() or out.strip() or "git write-tree failed"
        return None, message
    tree = out.strip()
    if not tree:
        return None, "git write-tree returned no tree"
    return tree, None


def _split_nul(data):
    return [item for item in data.split(b"\x00") if item != b""]


def diff_cached_entries(repo):
    """Return [(status, old_path_or_None, new_path)] for staged changes vs HEAD.

    Returns None when git cannot produce the diff. Works on an unborn branch
    (git compares the index against the empty tree).
    """
    code, out, _err = git(
        repo,
        "diff",
        "--cached",
        "--name-status",
        "-z",
        "-M",
        "-C",
        "--find-copies-harder",
        binary=True,
    )
    if code != 0:
        return None
    tokens = out.split(b"\x00")
    entries = []
    index = 0
    while index < len(tokens):
        raw = tokens[index]
        if not raw:
            index += 1
            continue
        status = raw.decode("utf-8", errors="replace")
        if status[:1] in ("R", "C"):
            if index + 2 >= len(tokens):
                return None
            old = tokens[index + 1].decode("utf-8", errors="surrogateescape")
            new = tokens[index + 2].decode("utf-8", errors="surrogateescape")
            entries.append((status, old, new))
            index += 3
        else:
            if index + 1 >= len(tokens):
                return None
            path = tokens[index + 1].decode("utf-8", errors="surrogateescape")
            entries.append((status, None, path))
            index += 2
    return entries


def status_entries(repo):
    """Return [(xy, path, old_path_or_None)] from git status porcelain v1 -z."""
    code, out, _err = git(
        repo,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        binary=True,
    )
    if code != 0:
        return None
    tokens = out.split(b"\x00")
    entries = []
    index = 0
    while index < len(tokens):
        raw = tokens[index]
        if not raw:
            index += 1
            continue
        text = raw.decode("utf-8", errors="surrogateescape")
        if len(text) < 3 or text[2] != " ":
            return None
        xy = text[:2]
        path = text[3:]
        old = None
        index += 1
        if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
            if index < len(tokens):
                old = tokens[index].decode("utf-8", errors="surrogateescape")
                index += 1
        entries.append((xy, path, old))
    return entries


def diff_cached_numstat(repo):
    """Return (files, added, deleted) for staged changes, or None on error."""
    code, out, _err = git(repo, "diff", "--cached", "--numstat", "-M")
    if code != 0:
        return None
    files = 0
    added = 0
    deleted = 0
    for raw_line in out.splitlines():
        line = raw_line.rstrip("\r")
        if not line:
            continue
        parts = line.split("\t", 2)
        if len(parts) < 3:
            continue
        files += 1
        if parts[0] != "-":
            try:
                added += int(parts[0])
            except ValueError:
                pass
        if parts[1] != "-":
            try:
                deleted += int(parts[1])
            except ValueError:
                pass
    return files, added, deleted
