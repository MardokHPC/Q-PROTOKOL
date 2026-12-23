#!/usr/bin/env python3
"""qp self-test - temporary repos only; exit 0 if every check passes, 1 otherwise.

Usage: python tests/qp_selftest.py [--keep]
The CLI is exercised as `python -m qp` with PYTHONPATH pointing at this checkout;
the zipapp and user-bin launchers are tested in a temporary folder as well.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PY = sys.executable
ENGINE_VERSION = (REPO / "VERSION").read_text(encoding="utf-8").strip()
HAS_GIT = shutil.which("git") is not None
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
EXCLUDE_BEGIN = "# --- qp layer (managed by qp; do not edit) ---"
EXCLUDE_END = "# --- end qp layer ---"

results = []
BASE = None
GLOBAL_CONFIG = None
SH = None


def find_sh():
    found = shutil.which("sh")
    if found:
        return found
    if os.name == "nt" and HAS_GIT:
        probe = subprocess.run(
            ("git", "--exec-path"), capture_output=True, text=True, timeout=60
        )
        exec_path = probe.stdout.strip()
        if exec_path:
            git_root = Path(exec_path).parents[2]
            for candidate in (
                git_root / "bin" / "sh.exe",
                git_root / "usr" / "bin" / "sh.exe",
            ):
                if candidate.is_file():
                    return str(candidate)
    return found


def check(name, condition, detail=""):
    results.append((name, bool(condition), str(detail)))


def write_file(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_bytes(text.encode("utf-8"))


def read_text(path):
    return Path(path).read_bytes().decode("utf-8", errors="replace")


def read_json(path):
    try:
        return json.loads(read_text(path))
    except (OSError, ValueError):
        return {}


def sh_quote(value):
    return "'" + str(value).replace("\\", "/").replace("'", "'\\''") + "'"


def same_path(first, second):
    try:
        a = os.path.normcase(os.path.realpath(os.path.abspath(str(first))))
        b = os.path.normcase(os.path.realpath(os.path.abspath(str(second))))
    except OSError:
        return False
    return a == b


def _strip_qp_path(env):
    entries = env.get("PATH", "").split(os.pathsep)
    kept = []
    names = ("qp", "qp.cmd", "qp.exe", "qp.bat") if os.name == "nt" else ("qp",)
    for entry in entries:
        if not entry:
            continue
        clean = entry.strip('"')
        if any((Path(clean) / name).is_file() for name in names):
            continue
        kept.append(entry)
    env["PATH"] = os.pathsep.join(kept)
    return env


def _env(global_config=None, extra=None, strip_qp=False):
    env = os.environ.copy()
    pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(REPO) + (
        os.pathsep + pythonpath if pythonpath else ""
    )
    env["GIT_CONFIG_GLOBAL"] = str(
        global_config if global_config is not None else GLOBAL_CONFIG
    )
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("QP_LAUNCHER", None)
    if strip_qp:
        env = _strip_qp_path(env)
    if extra:
        env.update(extra)
    return env


def qp(args, cwd, global_config=None, extra=None, input_text=None):
    if input_text is None:
        stdin_kwargs = {"stdin": subprocess.DEVNULL}
    else:
        stdin_kwargs = {"input": input_text}
    return subprocess.run(
        [PY, "-m", "qp"] + list(args),
        cwd=str(cwd),
        env=_env(global_config, extra),
        capture_output=True,
        text=True,
        timeout=180,
        **stdin_kwargs
    )


def git(args, cwd, global_config=None, extra=None, strip_qp=False):
    return subprocess.run(
        ["git", "-c", "user.name=qp self-test", "-c", "user.email=qp@example.invalid"]
        + list(args),
        cwd=str(cwd),
        env=_env(global_config, extra, strip_qp=strip_qp),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )


def run_sh(args, cwd, extra=None):
    if not SH:
        return None
    return subprocess.run(
        [SH] + list(args),
        cwd=str(cwd),
        env=_env(extra=extra),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )


def make_repo(name):
    repo = BASE / name
    repo.mkdir(parents=True, exist_ok=True)
    result = git(("init", "-q", "-b", "main"), repo)
    if result.returncode != 0:
        raise RuntimeError("git init failed: %s" % result.stderr)
    return repo


def init_qdev(repo, *extra_args, global_config=None):
    return qp(("init", "qdev") + tuple(extra_args), repo, global_config=global_config)


def commit_file(repo, rel, content, message, global_config=None, strip_qp=False):
    write_file(repo / rel, content)
    added = git(("add", rel), repo, global_config=global_config)
    if added.returncode != 0:
        return added
    return git(
        ("commit", "-q", "-m", message),
        repo,
        global_config=global_config,
        strip_qp=strip_qp,
    )


def head_count(repo, global_config=None):
    result = git(("rev-list", "--count", "HEAD"), repo, global_config=global_config)
    if result.returncode != 0:
        return 0
    try:
        return int(result.stdout.strip())
    except ValueError:
        return 0


def combined(result):
    return result.stdout + result.stderr


def write_criteria_contract(repo, block, rel="QDEVhandoff.md"):
    if isinstance(block, str):
        body = block
    else:
        body = json.dumps(block, indent=2)
    write_file(repo / rel, "# Contract\n\n```qp-criteria\n" + body + "\n```\n")


def make_delegate(path, body):
    header = "#!/bin/sh\n"
    write_file(path, header + body)
    if os.name != "nt":
        try:
            os.chmod(str(path), 0o755)
        except OSError:
            pass


def remove_tree(path):
    def force(func, target, _exc):
        try:
            os.chmod(target, 0o700)
            func(target)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=force)
    else:
        shutil.rmtree(path, onerror=force)


def parse_frontmatter(text):
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    fields = {}
    for line in text[4:end].splitlines():
        if not line.strip():
            continue
        if ":" not in line or line[0].isspace():
            return None
        key, value = line.split(":", 1)
        if not key or not value.strip() or key in fields:
            return None
        fields[key] = value.strip()
    return fields


# --------------------------------------------------------------------------- CLI


def test_cli_basics(outside):
    result = qp(("--version",), outside)
    check(
        "--version prints engine version",
        result.returncode == 0 and "qp " + ENGINE_VERSION in result.stdout,
        result.stdout + result.stderr,
    )
    result = qp(("--help",), outside)
    check(
        "--help lists commands and warns about git clean",
        result.returncode == 0
        and all(
            token in result.stdout
            for token in ("init", "add", "check", "verify", "status", "uninstall", "restore", "prompt")
        )
        and "git clean" in result.stdout,
        result.stdout[:200],
    )
    result = qp(("help",), outside)
    check("help subcommand", result.returncode == 0 and "usage: qp" in result.stdout)
    result = qp((), outside)
    check("no arguments is usage exit 2", result.returncode == 2, result.returncode)
    for family in ("qhpc", "qmath"):
        result = qp(("init", family), outside)
        check(
            "init %s outside repo exit 2" % family,
            result.returncode == 2 and "not inside a git work tree" in result.stderr,
            result.stdout + result.stderr,
        )
    for family, contract in (("qhpc", "QHPChandoff.md"), ("qmath", "QMATHhandoff.md")):
        result = qp(("prompt", family), outside)
        check(
            "prompt %s prints contract prompt" % family,
            result.returncode == 0
            and contract in result.stdout
            and "QAGENTS.md" in result.stdout
            and "contract.md" in result.stdout,
            result.stdout[:240],
        )
    for extension in ("qdebug", "qmeasure", "qbench"):
        result = qp(("add", extension), outside)
        check(
            "add %s outside repo exit 2" % extension,
            result.returncode == 2 and "not inside a git work tree" in result.stderr,
            result.stdout + result.stderr,
        )
    result = qp(("add", "bogus"), outside)
    check("add unknown extension exit 2", result.returncode == 2)
    result = qp(("init", "bogus"), outside)
    check("init unknown family exit 2", result.returncode == 2)
    result = qp(("prompt", "bogus"), outside)
    check("prompt unknown family exit 2", result.returncode == 2)
    result = qp(("hook", "bogus"), outside)
    check("unknown hook exit 2", result.returncode == 2)
    result = qp(("prompt", "qdev"), outside)
    check(
        "prompt qdev prints contract prompt",
        result.returncode == 0
        and "QDEVhandoff.md" in result.stdout
        and "QAGENTS.md" in result.stdout,
        result.stdout[:200],
    )
    for args in (
        ("status",),
        ("check",),
        ("check", "--staged"),
        ("verify",),
        ("restore",),
        ("uninstall", "--force"),
        ("init", "qdev"),
    ):
        result = qp(args, outside)
        check(
            "outside repo exit 2 for %s" % " ".join(args),
            result.returncode == 2,
            (result.stdout + result.stderr).strip()[:200],
        )
    check("outside folder untouched", not any(outside.iterdir()))


# ------------------------------------------------------------------- init basics


def test_interactive_init():
    outside_i = BASE / "outside-interactive"
    outside_i.mkdir()
    result = qp(("init", "--interactive"), outside_i, input_text="1\nq\n")
    check(
        "init --interactive outside repo exit 2",
        result.returncode == 2 and "not inside a git work tree" in result.stderr,
        result.stdout + result.stderr,
    )

    notty = make_repo("interactive-notty")
    result = qp(("init",), notty)
    check(
        "init without family and without TTY exits 2 with choices",
        result.returncode == 2
        and "choose a family" in result.stderr
        and "qp init qdev" in result.stderr
        and not (notty / "QAGENTS.md").exists()
        and not (notty / ".git" / "qprotocol").exists(),
        result.stdout + result.stderr,
    )

    dev = make_repo("interactive-dev-all")
    result = qp(("init", "--interactive"), dev, input_text="1\nq\n")
    dev_mapping = read_json(dev / ".git" / "qprotocol" / "names.json")
    dev_paths = dev_mapping.get("paths", {})
    check(
        "interactive init qdev all installs core and three extensions",
        result.returncode == 0
        and "Q-PROTOKOL — choose a family" in result.stdout
        and "q  install all compatible" in result.stdout
        and "sub-protocols: qdebug, qmeasure, qbench" in result.stdout
        and dev_mapping.get("family") == "qdev"
        and all(key in dev_paths for key in ("bugs", "measure", "bench_dir", "bench"))
        and (dev / "QAGENTS.md").is_file()
        and (dev / "QBUGS.md").is_file()
        and (dev / "QMEASURE.json").is_file()
        and (dev / "Qbench" / "qbench.json").is_file()
        and qp(("verify",), dev).returncode == 0,
        result.stdout + result.stderr,
    )

    hpc = make_repo("interactive-hpc-none")
    result = qp(("init", "--interactive"), hpc, input_text="2\n0\n")
    hpc_mapping = read_json(hpc / ".git" / "qprotocol" / "names.json")
    hpc_paths = hpc_mapping.get("paths", {})
    check(
        "interactive init qhpc none installs core only",
        result.returncode == 0
        and "no sub-protocols" in result.stdout
        and hpc_mapping.get("family") == "qhpc"
        and "bugs" not in hpc_paths
        and "measure" not in hpc_paths
        and (hpc / "QAGENTS.md").is_file()
        and not (hpc / "QBUGS.md").exists()
        and qp(("verify",), hpc).returncode == 0,
        result.stdout + result.stderr,
    )

    math_repo = make_repo("interactive-math-all")
    result = qp(("init", "--interactive"), math_repo, input_text="3\nq\n")
    math_mapping = read_json(math_repo / ".git" / "qprotocol" / "names.json")
    math_paths = math_mapping.get("paths", {})
    check(
        "interactive qmath offers qdebug and qbench only",
        result.returncode == 0
        and "QMeasure is not available for QMath" in result.stdout
        and "sub-protocols: qdebug, qbench" in result.stdout
        and math_mapping.get("family") == "qmath"
        and "bugs" in math_paths
        and "bench_dir" in math_paths
        and "measure" not in math_paths
        and (math_repo / "QBUGS.md").is_file()
        and (math_repo / "Qbench" / "qbench.json").is_file()
        and not (math_repo / "QMEASURE.json").exists()
        and qp(("verify",), math_repo).returncode == 0,
        result.stdout + result.stderr,
    )

    pick = make_repo("interactive-pick-list")
    result = qp(("init", "--interactive"), pick, input_text="1\n1,3\n")
    pick_mapping = read_json(pick / ".git" / "qprotocol" / "names.json")
    pick_paths = pick_mapping.get("paths", {})
    check(
        "interactive init accepts a number list and skips unselected",
        result.returncode == 0
        and "bugs" in pick_paths
        and "bench_dir" in pick_paths
        and "measure" not in pick_paths
        and (pick / "QBUGS.md").is_file()
        and not (pick / "QMEASURE.json").exists()
        and qp(("verify",), pick).returncode == 0,
        result.stdout + result.stderr,
    )

    invalid = make_repo("interactive-invalid")
    result = qp(("init", "--interactive"), invalid, input_text="4\n2\n5\n2\n")
    invalid_mapping = read_json(invalid / ".git" / "qprotocol" / "names.json")
    invalid_paths = invalid_mapping.get("paths", {})
    check(
        "interactive invalid entries reprompt and recover",
        result.returncode == 0
        and result.stdout.count("invalid choice") >= 2
        and invalid_mapping.get("family") == "qhpc"
        and "measure" in invalid_paths
        and "bugs" not in invalid_paths
        and "bench_dir" not in invalid_paths
        and qp(("verify",), invalid).returncode == 0,
        result.stdout + result.stderr,
    )

    cancel = make_repo("interactive-cancel-family")
    result = qp(("init", "--interactive"), cancel, input_text="x\n")
    check(
        "interactive x at family menu cancels without writing",
        result.returncode == 0
        and "cancelled; nothing written" in result.stdout
        and not (cancel / "QAGENTS.md").exists()
        and not (cancel / ".git" / "qprotocol").exists(),
        result.stdout + result.stderr,
    )

    cancel2 = make_repo("interactive-cancel-ext")
    result = qp(("init", "--interactive"), cancel2, input_text="1\nx\n")
    check(
        "interactive x at sub-protocol menu cancels without writing",
        result.returncode == 0
        and "cancelled; nothing written" in result.stdout
        and not (cancel2 / "QAGENTS.md").exists()
        and not (cancel2 / ".git" / "qprotocol").exists(),
        result.stdout + result.stderr,
    )

    existing = make_repo("interactive-existing")
    qp(("init", "qdev"), existing)
    result = qp(("init", "--interactive"), existing, input_text="q\n")
    existing_mapping = read_json(existing / ".git" / "qprotocol" / "names.json")
    existing_paths = existing_mapping.get("paths", {})
    check(
        "interactive init on existing layer skips family menu and adds extensions",
        result.returncode == 0
        and "layer already installed" in result.stdout
        and "choose a family" not in result.stdout
        and "bugs" in existing_paths
        and "measure" in existing_paths
        and "bench_dir" in existing_paths
        and qp(("verify",), existing).returncode == 0,
        result.stdout + result.stderr,
    )

    flagged = make_repo("interactive-family-flag")
    result = qp(("init", "qhpc", "--interactive"), flagged, input_text="1\n")
    flagged_mapping = read_json(flagged / ".git" / "qprotocol" / "names.json")
    flagged_paths = flagged_mapping.get("paths", {})
    check(
        "init with family and --interactive asks only sub-protocols",
        result.returncode == 0
        and "choose a family" not in result.stdout
        and flagged_mapping.get("family") == "qhpc"
        and "bugs" in flagged_paths
        and "measure" not in flagged_paths
        and qp(("verify",), flagged).returncode == 0,
        result.stdout + result.stderr,
    )

    dry = make_repo("interactive-dry-run")
    result = qp(("init", "--interactive", "--dry-run"), dry, input_text="1\nq\n")
    check(
        "interactive init --dry-run writes nothing",
        result.returncode == 0
        and "dry-run: would add after init: qdebug, qmeasure, qbench" in result.stdout
        and not (dry / "QAGENTS.md").exists()
        and not (dry / ".git" / "qprotocol").exists(),
        result.stdout + result.stderr,
    )


def test_init_basic():
    repo = make_repo("project-a")
    sub = repo / "sub"
    sub.mkdir()
    result = init_qdev(sub)
    expected = (
        "QAGENTS.md",
        "QPROJECT.json",
        "QHANDOFF.md",
        "QVERSION",
    )
    check(
        "init qdev from subfolder creates Q files at toplevel",
        result.returncode == 0
        and all((repo / name).is_file() for name in expected)
        and not (sub / "QAGENTS.md").exists(),
        result.stderr.strip(),
    )
    check(
        "init does not create contract or state",
        not (repo / "QDEVhandoff.md").exists()
        and not (repo / "QSTATE.md").exists(),
    )
    state = json.loads(read_text(repo / "QPROJECT.json"))
    check(
        "QPROJECT fields",
        state.get("protocol") == "QDev-1"
        and state.get("project") == "project-a"
        and state.get("version") == "0.1.0"
        and state.get("version_file") == "QVERSION"
        and state.get("branch") == "main"
        and state.get("live_state") == "QHANDOFF.md"
        and state.get("agents") == "QAGENTS.md",
        json.dumps(state)[:300],
    )
    agents_text = read_text(repo / "QAGENTS.md")
    handoff_text = read_text(repo / "QHANDOFF.md")
    check(
        "QAGENTS marker and project name",
        "<!-- QDev-1:agents -->" in agents_text and "project-a" in agents_text,
    )
    check(
        "QHANDOFF marker and version",
        "<!-- QDev-1:live_state -->" in handoff_text and "0.1.0" in handoff_text,
    )
    check("QVERSION content", read_text(repo / "QVERSION").strip() == "0.1.0")
    listed = git(("ls-files",), repo).stdout.strip()
    check("git index has no layer file", listed == "", listed[:200])

    mapping = json.loads(read_text(repo / ".git/qprotocol/names.json"))
    paths = mapping.get("paths", {})
    check(
        "names.json protocol and family",
        mapping.get("protocol") == "QDev-1" and mapping.get("family") == "qdev",
    )
    check(
        "names.json resolved base defaults",
        set(paths) == {"agents", "project", "version_file", "live_state", "contract", "state"}
        and paths.get("agents") == "QAGENTS.md"
        and paths.get("project") == "QPROJECT.json"
        and paths.get("version_file") == "QVERSION"
        and paths.get("live_state") == "QHANDOFF.md"
        and paths.get("contract") == "QDEVhandoff.md"
        and paths.get("state") == "QSTATE.md",
        json.dumps(paths)[:400],
    )

    exclude = read_text(repo / ".git/info/exclude")
    lines = set(line.strip() for line in exclude.splitlines())
    needed = (
        "/QAGENTS.md",
        "/QPROJECT.json",
        "/QVERSION",
        "/QHANDOFF.md",
        "/QDEVhandoff.md",
        "/QSTATE.md",
    )
    extension_patterns = ("/QBUGS.md", "/QMEASURE.json", "/Qbench/")
    check(
        "exclude block marker and anchored patterns",
        EXCLUDE_BEGIN in exclude
        and EXCLUDE_END in exclude
        and all(pattern in lines for pattern in needed)
        and all(pattern not in lines for pattern in extension_patterns)
        and "/VERSION" not in lines,
        ",".join(p for p in needed if p not in lines),
    )
    ignored = True
    for rel in (
        "QAGENTS.md",
        "QPROJECT.json",
        "QHANDOFF.md",
        "QVERSION",
        "QDEVhandoff.md",
        "QSTATE.md",
    ):
        probe = git(("check-ignore", "--no-index", "-q", "--", rel), repo)
        if probe.returncode != 0:
            ignored = False
    check("every mapped layer path is ignored", ignored)
    status = git(("status", "--short"), repo)
    check("working tree clean of ignored layer", status.stdout.strip() == "", status.stdout[:200])

    mirror_files = (
        "QAGENTS.md",
        "QPROJECT.json",
        "QHANDOFF.md",
        "QVERSION",
    )
    check(
        "mirror holds created layer files",
        all((repo / ".git/qprotocol/layer" / rel).is_file() for rel in mirror_files),
    )

    hooks = repo / ".git/qprotocol/hooks"
    wrappers_ok = True
    exec_ok = True
    lf_ok = True
    for hook in HOOK_NAMES:
        wrapper = hooks / hook
        if not wrapper.is_file():
            wrappers_ok = False
            continue
        raw = wrapper.read_bytes()
        if b"\r" in raw:
            lf_ok = False
        text = raw.decode("utf-8", errors="replace")
        if ("# qp chain wrapper: " + hook) not in text:
            wrappers_ok = False
        if os.name != "nt":
            try:
                if not (wrapper.stat().st_mode & 0o111):
                    exec_ok = False
            except OSError:
                exec_ok = False
    check("all 16 hook wrappers present with markers", wrappers_ok)
    check("hook wrappers use LF", lf_ok)
    check("hook wrappers executable on POSIX", exec_ok)
    precommit_text = read_text(hooks / "pre-commit")
    check(
        "pre-commit wrapper chains delegate then qp",
        "DELEGATE=" in precommit_text
        and '"$HOOK" "$@"' in precommit_text
        and '"$QP" hook pre-commit' in precommit_text,
    )

    config = json.loads(read_text(repo / ".git/qprotocol/config"))
    delegate = config["hooks"]["delegate"]
    check(
        "config records default delegate",
        delegate.get("scope") == "default"
        and same_path(delegate.get("raw", ""), repo / ".git/hooks")
        and config["hooks"].get("previous_local") is None,
        json.dumps(delegate),
    )
    qp_path = read_text(repo / ".git/qprotocol/qp-path").strip()
    check("qp-path points to an existing launcher", Path(qp_path).is_file(), qp_path)

    local_hooks = git(("config", "--local", "--get", "core.hooksPath"), repo)
    local_value = local_hooks.stdout.strip()
    check(
        "local core.hooksPath set to normalized absolute hooks dir",
        local_hooks.returncode == 0
        and same_path(local_value, hooks)
        and "\\" not in local_value,
        local_value,
    )

    verify = qp(("verify",), repo)
    verify_lines = [line for line in verify.stdout.splitlines() if line.strip()]
    check(
        "verify passes",
        verify.returncode == 0 and "qp verify: OK" in verify.stdout,
        verify.stdout + verify.stderr,
    )
    check(
        "verify prints 3-5 clear lines",
        3 <= len(verify_lines) <= 5 and "git clean" in verify.stdout,
        "%d lines: %s" % (len(verify_lines), verify.stdout[:200]),
    )
    status_result = qp(("status",), repo)
    check(
        "status reports layer and missing contract",
        status_result.returncode == 0
        and "QDev-1" in status_result.stdout
        and "project-a" in status_result.stdout
        and "QAGENTS.md" in status_result.stdout
        and "QDEVhandoff.md: missing" in status_result.stdout,
        status_result.stdout,
    )
    check_result = qp(("check",), repo)
    check(
        "check working tree passes",
        check_result.returncode == 0 and "state consistent" in check_result.stdout,
        check_result.stdout + check_result.stderr,
    )
    staged_result = qp(("check", "--staged"), sub)
    check(
        "check --staged works from subfolder",
        staged_result.returncode == 0,
        staged_result.stdout + staged_result.stderr,
    )

    # idempotence
    tracked_bytes = {}
    for rel in (
        "QAGENTS.md",
        "QPROJECT.json",
        "QHANDOFF.md",
        "QVERSION",
    ):
        tracked_bytes[rel] = (repo / rel).read_bytes()
    mapping_bytes = (repo / ".git/qprotocol/names.json").read_bytes()
    config_bytes = (repo / ".git/qprotocol/config").read_bytes()
    exclude_bytes = (repo / ".git/info/exclude").read_bytes()
    wrapper_bytes = (hooks / "pre-commit").read_bytes()
    again = init_qdev(repo, "--name", "other-name")
    check(
        "second init is idempotent",
        again.returncode == 0
        and all((repo / rel).read_bytes() == data for rel, data in tracked_bytes.items())
        and (repo / ".git/qprotocol/names.json").read_bytes() == mapping_bytes
        and (repo / ".git/qprotocol/config").read_bytes() == config_bytes
        and (repo / ".git/info/exclude").read_bytes() == exclude_bytes
        and (hooks / "pre-commit").read_bytes() == wrapper_bytes
        and read_text(repo / ".git/info/exclude").count(EXCLUDE_BEGIN) == 1
        and len(list(hooks.iterdir())) == len(HOOK_NAMES),
        again.stdout + again.stderr,
    )
    check("idempotent init still verifies", qp(("verify",), repo).returncode == 0)

    # contract file is optional and may be authored without a marker
    write_file(repo / "QDEVhandoff.md", "# contract\nNo marker here.\n")
    verify_contract = qp(("verify",), repo)
    status_contract = qp(("status",), repo)
    check(
        "missing marker on contract does not fail verify",
        verify_contract.returncode == 0,
        verify_contract.stdout + verify_contract.stderr,
    )
    check(
        "status reports present contract",
        status_contract.returncode == 0
        and "QDEVhandoff.md: present" in status_contract.stdout,
        status_contract.stdout,
    )
    check(
        "contract is ignored and mirrored",
        git(("check-ignore", "--no-index", "-q", "--", "QDEVhandoff.md"), repo).returncode == 0
        and (repo / ".git/qprotocol/layer/QDEVhandoff.md").is_file(),
    )
    again2 = init_qdev(repo)
    check(
        "init accepts an existing markerless contract",
        again2.returncode == 0
        and read_text(repo / "QDEVhandoff.md") == "# contract\nNo marker here.\n",
        again2.stderr,
    )


# ------------------------------------------------------------------- dry run


def test_dry_run():
    repo = make_repo("project-dry")
    exclude_before = read_text(repo / ".git/info/exclude")
    result = init_qdev(repo, "--dry-run")
    check(
        "init --dry-run plans and exits 0",
        result.returncode == 0
        and "would create" in result.stdout
        and "QAGENTS.md" in result.stdout,
        result.stdout + result.stderr,
    )
    check(
        "init --dry-run writes nothing",
        not (repo / "QAGENTS.md").exists()
        and not (repo / "QPROJECT.json").exists()
        and not (repo / ".git/qprotocol").exists()
        and read_text(repo / ".git/info/exclude") == exclude_before
        and git(("config", "--local", "--get", "core.hooksPath"), repo).returncode != 0,
    )
    real = init_qdev(repo)
    check("real init after dry-run works", real.returncode == 0 and qp(("verify",), repo).returncode == 0)


# -------------------------------------------------------------------- collisions


def test_collisions():
    repo = make_repo("project-collision")
    foreign = "# project AGENTS.md: do not touch\n"
    write_file(repo / "QAGENTS.md", foreign)
    result = init_qdev(repo)
    mapping = json.loads(read_text(repo / ".git/qprotocol/names.json"))
    state = json.loads(read_text(repo / "QPROJECT.json"))
    exclude_lines = set(
        line.strip() for line in read_text(repo / ".git/info/exclude").splitlines()
    )
    check(
        "collision prepends Q and keeps foreign file",
        result.returncode == 0
        and read_text(repo / "QAGENTS.md") == foreign
        and (repo / "QQAGENTS.md").is_file()
        and "<!-- QDev-1:agents -->" in read_text(repo / "QQAGENTS.md")
        and mapping["paths"]["agents"] == "QQAGENTS.md"
        and state["agents"] == "QQAGENTS.md",
        result.stdout + result.stderr,
    )
    check(
        "collision excludes only the resolved name",
        "/QQAGENTS.md" in exclude_lines
        and "/QAGENTS.md" not in exclude_lines
        and git(("check-ignore", "--no-index", "-q", "--", "QAGENTS.md"), repo).returncode != 0
        and git(("check-ignore", "--no-index", "-q", "--", "QQAGENTS.md"), repo).returncode == 0,
    )
    short = git(("status", "--short"), repo).stdout
    check(
        "foreign file stays untracked and layer hidden",
        "QAGENTS.md" in short and "QQAGENTS.md" not in short,
        short,
    )
    check(
        "collision layer verifies and checks",
        qp(("verify",), repo).returncode == 0 and qp(("check",), repo).returncode == 0,
    )

    mapped = make_repo("project-mapped-foreign")
    init_qdev(mapped)
    write_file(mapped / "QAGENTS.md", "foreign replacement without marker\n")
    refused = init_qdev(mapped)
    check(
        "foreign file at mapped destination refused exit 2",
        refused.returncode == 2
        and ("foreign" in refused.stderr or "refusing" in refused.stderr)
        and read_text(mapped / "QAGENTS.md") == "foreign replacement without marker\n",
        refused.stderr,
    )
    verify_bad = qp(("verify",), mapped)
    check(
        "verify flags foreign replacement",
        verify_bad.returncode == 1 and "marker" in verify_bad.stdout,
        verify_bad.stdout,
    )


# ----------------------------------------------------------------- tracked VERSION


def test_tracked_version():
    repo = make_repo("project-version")
    write_file(repo / "VERSION", "2.3.4\n")
    git(("add", "VERSION"), repo)
    git(("commit", "-q", "-m", "version"), repo)
    result = init_qdev(repo)
    mapping = json.loads(read_text(repo / ".git/qprotocol/names.json"))
    state = json.loads(read_text(repo / "QPROJECT.json"))
    check(
        "tracked VERSION is used instead of QVERSION",
        result.returncode == 0
        and not (repo / "QVERSION").exists()
        and state.get("version") == "2.3.4"
        and state.get("version_file") == "VERSION"
        and "2.3.4" in read_text(repo / "QHANDOFF.md")
        and mapping.get("external", {}).get("version_file") == "VERSION"
        and "version_file" not in mapping.get("paths", {}),
        result.stdout + result.stderr,
    )
    exclude_lines = set(
        line.strip() for line in read_text(repo / ".git/info/exclude").splitlines()
    )
    check(
        "tracked VERSION is never ignored",
        "/VERSION" not in exclude_lines
        and git(("check-ignore", "--no-index", "-q", "--", "VERSION"), repo).returncode != 0,
    )
    verify = qp(("verify",), repo)
    check(
        "tracked VERSION layer verifies",
        verify.returncode == 0,
        verify.stdout + verify.stderr,
    )
    change = git(("add", "VERSION"), repo)
    check("VERSION still tracked unchanged", change.returncode == 0 and "VERSION" in git(("ls-files",), repo).stdout)

    write_file(repo / "VERSION", "9.9.9\n")
    working = qp(("check",), repo)
    staged = qp(("check", "--staged"), repo)
    check(
        "working check fails on unstaged VERSION drift",
        working.returncode == 1 and "FAIL version (VERSION)" in working.stdout,
        working.stdout + working.stderr,
    )
    check(
        "staged check reads VERSION from the index",
        staged.returncode == 0,
        staged.stdout + staged.stderr,
    )
    git(("add", "VERSION"), repo)
    staged_bad = qp(("check", "--staged"), repo)
    check(
        "staged check fails after staging VERSION drift",
        staged_bad.returncode == 1 and "FAIL version (VERSION)" in staged_bad.stdout,
        staged_bad.stdout,
    )
    write_file(repo / "VERSION", "2.3.4\n")
    git(("add", "VERSION"), repo)
    check("staged check recovers", qp(("check", "--staged"), repo).returncode == 0)


# ---------------------------------------------------------------------- check


def test_check_drift_and_errors():
    repo = make_repo("project-check")
    init_qdev(repo)
    original_version = read_text(repo / "QVERSION")
    original_project = read_text(repo / "QPROJECT.json")

    write_file(repo / "QVERSION", "9.9.9\n")
    working = qp(("check",), repo)
    staged = qp(("check", "--staged"), repo)
    check(
        "check fails on QVERSION drift",
        working.returncode == 1 and "FAIL version (QVERSION)" in working.stdout,
        working.stdout + working.stderr,
    )
    check(
        "--staged still reads local QVERSION from working tree",
        staged.returncode == 1 and "FAIL version (QVERSION)" in staged.stdout,
        staged.stdout,
    )
    write_file(repo / "QVERSION", original_version)
    check("check passes after restoring QVERSION", qp(("check",), repo).returncode == 0)

    state = json.loads(original_project)
    state["version"] = "9.9.9"
    write_file(repo / "QPROJECT.json", json.dumps(state, indent=2) + "\n")
    mismatch = qp(("check",), repo)
    check(
        "check fails on QPROJECT version drift",
        mismatch.returncode == 1 and "FAIL version (QVERSION)" in mismatch.stdout,
        mismatch.stdout,
    )
    write_file(repo / "QPROJECT.json", original_project)
    check("check passes after restoring QPROJECT", qp(("check",), repo).returncode == 0)

    write_file(repo / "QPROJECT.json", "{ broken json\n")
    corrupt = qp(("check",), repo)
    check(
        "corrupt QPROJECT is configuration exit 2",
        corrupt.returncode == 2 and "valid JSON" in corrupt.stdout,
        corrupt.stdout,
    )
    (repo / "QPROJECT.json").unlink()
    missing = qp(("check",), repo)
    check(
        "missing QPROJECT is exit 2",
        missing.returncode == 2 and "missing" in missing.stdout,
        missing.stdout,
    )
    write_file(repo / "QPROJECT.json", original_project)
    (repo / ".git/qprotocol/names.json").unlink()
    check(
        "missing mapping: check/verify/status exit 2",
        qp(("check",), repo).returncode == 2
        and qp(("verify",), repo).returncode == 2
        and qp(("status",), repo).returncode == 2,
    )
    hook_result = qp(("hook", "pre-commit"), repo)
    check(
        "hook pre-commit without layer warns and exits 0",
        hook_result.returncode == 0
        and "no qp layer" in (hook_result.stdout + hook_result.stderr),
        hook_result.stdout + hook_result.stderr,
    )


# ---------------------------------------------------------- commit block and leak


def test_commit_and_leak():
    repo = make_repo("project-commit")
    init_qdev(repo)
    first = commit_file(repo, "README.md", "# demo\n", "first")
    check(
        "first commit passes through active hook",
        first.returncode == 0 and head_count(repo) == 1,
        first.stdout + first.stderr,
    )
    listed = git(("ls-files",), repo).stdout
    check("commit contains only project file", "README.md" in listed and "Q" not in listed.replace("README.md", ""), listed)

    write_file(repo / "QVERSION", "9.9.9\n")
    write_file(repo / "b.txt", "b\n")
    git(("add", "b.txt"), repo)
    blocked = git(("commit", "-q", "-m", "drift"), repo)
    combined = blocked.stdout + blocked.stderr
    check(
        "drift commit blocked by hook",
        blocked.returncode != 0
        and head_count(repo) == 1
        and "FAIL version (QVERSION)" in combined
        and "commit blocked" in combined,
        combined[-400:],
    )
    write_file(repo / "QVERSION", "0.1.0\n")
    allowed = git(("commit", "-q", "-m", "fixed"), repo)
    check(
        "commit allowed after fixing drift",
        allowed.returncode == 0 and head_count(repo) == 2,
        allowed.stdout + allowed.stderr,
    )

    forced = git(("add", "-f", "QHANDOFF.md"), repo)
    check("force-add layer file succeeds", forced.returncode == 0)
    leak_staged = qp(("check", "--staged"), repo)
    leak_working = qp(("check",), repo)
    check(
        "leak guard fails check on staged layer file",
        leak_staged.returncode == 1
        and "layer path tracked" in leak_staged.stdout
        and leak_working.returncode == 1,
        leak_staged.stdout + leak_staged.stderr,
    )
    write_file(repo / "c.txt", "c\n")
    git(("add", "c.txt"), repo)
    leak_commit = git(("commit", "-q", "-m", "leak"), repo)
    check(
        "commit blocked by leak guard",
        leak_commit.returncode != 0
        and head_count(repo) == 2
        and "layer path tracked" in (leak_commit.stdout + leak_commit.stderr),
        (leak_commit.stdout + leak_commit.stderr)[-400:],
    )
    git(("rm", "--cached", "-q", "QHANDOFF.md"), repo)
    check(
        "leak guard recovers after unstaging",
        qp(("check", "--staged"), repo).returncode == 0
        and qp(("verify",), repo).returncode == 0,
    )
    final = git(("commit", "-q", "-m", "clean"), repo)
    check("commit succeeds after unstaging leak", final.returncode == 0 and head_count(repo) == 3)


# ------------------------------------------------------------------ verify negative


def test_verify_negative():
    repo = make_repo("project-verify")
    init_qdev(repo)
    check("verify baseline", qp(("verify",), repo).returncode == 0)
    hooks = repo / ".git/qprotocol/hooks"
    (hooks / "pre-commit").unlink()
    missing_wrapper = qp(("verify",), repo)
    check(
        "verify fails on missing wrapper",
        missing_wrapper.returncode == 1
        and "missing hook wrappers" in missing_wrapper.stdout
        and "pre-commit" in missing_wrapper.stdout,
        missing_wrapper.stdout,
    )
    repaired = init_qdev(repo)
    check(
        "re-init restores missing wrapper",
        repaired.returncode == 0 and qp(("verify",), repo).returncode == 0,
        repaired.stdout + repaired.stderr,
    )
    exclude_file = repo / ".git/info/exclude"
    exclude_file.unlink()
    missing_exclude = qp(("verify",), repo)
    check(
        "verify fails without exclude file",
        missing_exclude.returncode == 1 and "exclude" in missing_exclude.stdout,
        missing_exclude.stdout,
    )
    init_qdev(repo)
    check("re-init recreates exclude block", qp(("verify",), repo).returncode == 0)
    exclude_text = read_text(exclude_file).replace("/QHANDOFF.md\n", "")
    write_file(exclude_file, exclude_text)
    pattern_missing = qp(("verify",), repo)
    check(
        "verify fails when a pattern is removed",
        pattern_missing.returncode == 1
        and "/QHANDOFF.md" in pattern_missing.stdout,
        pattern_missing.stdout,
    )
    init_qdev(repo)
    check("re-init repairs missing pattern", qp(("verify",), repo).returncode == 0)

    agents_path = repo / "QAGENTS.md"
    original_agents = agents_path.read_bytes()
    write_file(agents_path, "# foreign replacement\n")
    foreign_verify = qp(("verify",), repo)
    check(
        "verify fails on foreign QAGENTS content",
        foreign_verify.returncode == 1 and "marker" in foreign_verify.stdout,
        foreign_verify.stdout,
    )
    agents_path.write_bytes(original_agents)
    check("verify recovers after restoring QAGENTS", qp(("verify",), repo).returncode == 0)

    no_layer = make_repo("project-no-layer")
    check(
        "fresh repo: verify/status/check/restore/uninstall absent exit 2",
        qp(("verify",), no_layer).returncode == 2
        and qp(("status",), no_layer).returncode == 2
        and qp(("check",), no_layer).returncode == 2
        and qp(("restore",), no_layer).returncode == 2
        and qp(("uninstall", "--force"), no_layer).returncode == 2,
    )
    hook_no_layer = qp(("hook", "pre-commit"), no_layer)
    check(
        "fresh repo direct hook warns exit 0",
        hook_no_layer.returncode == 0
        and "no qp layer" in (hook_no_layer.stdout + hook_no_layer.stderr),
    )


# ------------------------------------------------------ launcher mismatch/heal


def test_launcher_mismatch_self_heal():
    repo = make_repo("project-launcher")
    init_result = init_qdev(repo)
    qp_path = repo / ".git/qprotocol/qp-path"
    baseline = qp(("verify",), repo)
    check(
        "launcher baseline verifies",
        init_result.returncode == 0
        and baseline.returncode == 0
        and qp_path.is_file(),
        baseline.stdout + baseline.stderr,
    )
    old_launcher = BASE / ("old-qp.cmd" if os.name == "nt" else "old-qp")
    if os.name == "nt":
        write_file(old_launcher, "@echo off\r\necho qp 0.0.1\r\n")
    else:
        write_file(old_launcher, "#!/bin/sh\necho qp 0.0.1\n")
        try:
            os.chmod(str(old_launcher), 0o755)
        except OSError:
            pass
    write_file(qp_path, str(old_launcher).replace("\\", "/") + "\n")
    mismatch = qp(("verify",), repo)
    healed = read_text(qp_path).strip() if qp_path.is_file() else ""
    check(
        "verify fails on foreign recorded launcher with recorded/current message",
        mismatch.returncode == 1
        and "recorded launcher is" in mismatch.stdout
        and "old-qp" in mismatch.stdout
        and "(qp 0.0.1)" in mismatch.stdout
        and "current is " + ENGINE_VERSION in mismatch.stdout
        and "run: qp init qdev" in mismatch.stdout
        and "qp-path self-healed" in mismatch.stdout,
        mismatch.stdout + mismatch.stderr,
    )
    check(
        "verify self-heals qp-path to the current launcher",
        healed != ""
        and not same_path(healed, old_launcher)
        and Path(healed).is_file(),
        healed,
    )
    after = qp(("verify",), repo)
    check(
        "verify passes after launcher self-heal",
        after.returncode == 0 and "qp verify: OK" in after.stdout,
        after.stdout + after.stderr,
    )
    qp_path.unlink()
    checked = qp(("check",), repo)
    healed_check = read_text(qp_path).strip() if qp_path.is_file() else ""
    check(
        "check recreates missing qp-path with the current launcher",
        checked.returncode == 0
        and healed_check != ""
        and same_path(healed_check, healed)
        and Path(healed_check).is_file(),
        checked.stdout + checked.stderr,
    )


# --------------------------------------------------------------------- worktrees


def test_worktrees():
    repo = make_repo("project-wt")
    init_qdev(repo)
    base_commit = commit_file(repo, "base.txt", "base\n", "base")
    if base_commit.returncode != 0:
        check("worktree base commit", False, base_commit.stdout + base_commit.stderr)
        return
    linked = BASE / "project-wt-linked"
    added = git(("worktree", "add", "-q", "-b", "wt-branch", str(linked)), repo)
    check("worktree add", added.returncode == 0 and linked.is_dir(), added.stderr)
    if added.returncode != 0:
        return
    linked_gitdirs = list((repo / ".git/worktrees").glob("*/"))
    check("linked worktree has its own gitdir", len(linked_gitdirs) == 1)
    linked_gd = linked_gitdirs[0] if linked_gitdirs else None
    check(
        "linked worktree has no layer at first",
        not (linked / "QAGENTS.md").exists()
        and (linked_gd is None or not (linked_gd / "qprotocol/names.json").exists())
        and qp(("verify",), linked).returncode == 2
        and qp(("check",), linked).returncode == 2
        and qp(("status",), linked).returncode == 2,
    )
    write_file(linked / "wt.txt", "wt\n")
    git(("add", "wt.txt"), linked)
    wt_commit = git(("commit", "-q", "-m", "wt no layer"), linked)
    check(
        "linked worktree commit allowed with no-layer notice",
        wt_commit.returncode == 0
        and "no qp layer" in (wt_commit.stdout + wt_commit.stderr)
        and head_count(linked) == 2,
        (wt_commit.stdout + wt_commit.stderr)[-300:],
    )
    linked_init = init_qdev(linked)
    check(
        "init in linked worktree creates its own layer",
        linked_init.returncode == 0
        and (linked / "QAGENTS.md").is_file()
        and (repo / "QAGENTS.md").is_file()
        and linked_gd is not None
        and (linked_gd / "qprotocol/names.json").is_file(),
        linked_init.stdout + linked_init.stderr,
    )
    check(
        "both worktrees verify independently",
        qp(("verify",), linked).returncode == 0 and qp(("verify",), repo).returncode == 0,
    )
    write_file(linked / "QVERSION", "8.8.8\n")
    write_file(linked / "g.txt", "g\n")
    git(("add", "g.txt"), linked)
    wt_blocked = git(("commit", "-q", "-m", "drift"), linked)
    check(
        "linked worktree commit blocked by its own layer drift",
        wt_blocked.returncode != 0
        and head_count(linked) == 2
        and "FAIL version (QVERSION)" in (wt_blocked.stdout + wt_blocked.stderr),
        (wt_blocked.stdout + wt_blocked.stderr)[-300:],
    )
    write_file(linked / "QVERSION", "0.1.0\n")
    wt_ok = git(("commit", "-q", "-m", "fixed"), linked)
    check("linked commit succeeds after fix", wt_ok.returncode == 0 and head_count(linked) == 3)

    shared_hooks = repo / ".git/qprotocol/hooks"
    un_linked = qp(("uninstall", "--force"), linked)
    local_after_linked = git(("config", "--local", "--get", "core.hooksPath"), repo)
    exclude_after_linked = read_text(repo / ".git/info/exclude")
    check(
        "uninstall in linked worktree keeps shared hook/exclude and main layer",
        un_linked.returncode == 0
        and not (linked / "QAGENTS.md").exists()
        and (repo / "QAGENTS.md").is_file()
        and shared_hooks.is_dir()
        and same_path(local_after_linked.stdout.strip(), shared_hooks)
        and EXCLUDE_BEGIN in exclude_after_linked
        and "/QAGENTS.md" in exclude_after_linked
        and qp(("verify",), repo).returncode == 0
        and qp(("verify",), linked).returncode == 2,
        un_linked.stdout + un_linked.stderr,
    )
    un_main = qp(("uninstall", "--force"), repo)
    local_after_main = git(("config", "--local", "--get", "core.hooksPath"), repo)
    exclude_after_main = read_text(repo / ".git/info/exclude")
    check(
        "uninstall last worktree restores hook and removes shared state",
        un_main.returncode == 0
        and not (repo / "QAGENTS.md").exists()
        and (repo / "base.txt").is_file()
        and not shared_hooks.exists()
        and not (repo / ".git/qprotocol").exists()
        and local_after_main.returncode != 0
        and EXCLUDE_BEGIN not in exclude_after_main
        and EXCLUDE_END not in exclude_after_main,
        un_main.stdout + un_main.stderr,
    )


# --------------------------------------------------------------- restore/uninstall


def test_restore_uninstall():
    repo = make_repo("project-restore")
    exclude_path = repo / ".git/info/exclude"
    write_file(exclude_path, read_text(exclude_path) + "# user custom\ncustom-dir/\n")
    init_qdev(repo)
    write_file(repo / "QHANDOFF.md", read_text(repo / "QHANDOFF.md") + "edited-marker\n")
    check("verify refreshes mirror", qp(("verify",), repo).returncode == 0)
    mirror_handoff = repo / ".git/qprotocol/layer/QHANDOFF.md"
    check(
        "mirror contains edited local file",
        mirror_handoff.is_file() and "edited-marker" in read_text(mirror_handoff),
    )
    commit = commit_file(repo, "README.md", "# restored\n", "readme")
    check("project commit before clean", commit.returncode == 0)
    clean = git(("clean", "-fdx"), repo)
    check(
        "git clean removes ignored layer",
        clean.returncode == 0
        and not (repo / "QAGENTS.md").exists()
        and not (repo / "QHANDOFF.md").exists()
        and mirror_handoff.is_file(),
        clean.stdout + clean.stderr,
    )
    restore = qp(("restore",), repo)
    check(
        "restore recovers missing layer from mirror",
        restore.returncode == 0
        and "restored:" in restore.stdout
        and (repo / "QAGENTS.md").is_file()
        and (repo / "QPROJECT.json").is_file()
        and (repo / "QVERSION").is_file()
        and "edited-marker" in read_text(repo / "QHANDOFF.md"),
        restore.stdout + restore.stderr,
    )
    check("restored layer verifies and checks", qp(("verify",), repo).returncode == 0 and qp(("check",), repo).returncode == 0)
    restore_again = qp(("restore",), repo)
    check(
        "restore idempotent when nothing missing",
        restore_again.returncode == 0 and "nothing to restore" in restore_again.stdout,
        restore_again.stdout,
    )
    write_file(repo / "QHANDOFF.md", read_text(repo / "QHANDOFF.md") + "local-change\n")
    (repo / "QAGENTS.md").unlink()
    restore_one = qp(("restore",), repo)
    check(
        "restore only fills missing files and never overwrites",
        restore_one.returncode == 0
        and (repo / "QAGENTS.md").is_file()
        and "local-change" in read_text(repo / "QHANDOFF.md"),
        restore_one.stdout,
    )
    refuse = qp(("uninstall",), repo)
    check(
        "uninstall without TTY requires --force and lists files",
        refuse.returncode == 2
        and "QAGENTS.md" in refuse.stdout
        and "QHANDOFF.md" in refuse.stdout
        and (repo / "QAGENTS.md").is_file()
        and "refusing without a TTY" in refuse.stdout,
        refuse.stdout + refuse.stderr,
    )
    forced = qp(("uninstall", "--force"), repo)
    exclude_after = read_text(exclude_path)
    local_after = git(("config", "--local", "--get", "core.hooksPath"), repo)
    check(
        "uninstall --force removes layer, keeps project files and custom exclude",
        forced.returncode == 0
        and not (repo / "QAGENTS.md").exists()
        and not (repo / "QPROJECT.json").exists()
        and not (repo / "QHANDOFF.md").exists()
        and not (repo / "QVERSION").exists()
        and (repo / "README.md").is_file()
        and not (repo / ".git/qprotocol/names.json").exists()
        and not (repo / ".git/qprotocol/layer").exists()
        and not (repo / ".git/qprotocol/hooks").exists()
        and not (repo / ".git/qprotocol/config").exists()
        and not (repo / ".git/qprotocol/qp-path").exists()
        and local_after.returncode != 0
        and "custom-dir/" in exclude_after
        and EXCLUDE_BEGIN not in exclude_after
        and qp(("verify",), repo).returncode == 2,
        forced.stdout + forced.stderr,
    )
    again = qp(("uninstall", "--force"), repo)
    check("second uninstall exit 2", again.returncode == 2)


# --------------------------------------------------------------- hook chaining


def test_chain_default_delegate():
    repo = make_repo("project-delegate")
    log = BASE / "delegate-default.log"
    default_hooks = repo / ".git/hooks"
    make_delegate(
        default_hooks / "pre-commit",
        "printf 'pre-commit\\n' >> %s\nexit 0\n" % sh_quote(log),
    )
    make_delegate(
        default_hooks / "commit-msg",
        "printf 'commit-msg:%%s\\n' \"$1\" >> %s\nexit 0\n" % sh_quote(log),
    )
    result = init_qdev(repo)
    config = json.loads(read_text(repo / ".git/qprotocol/config"))
    delegate = config["hooks"]["delegate"]
    check(
        "init chains default .git/hooks delegate",
        result.returncode == 0
        and delegate.get("scope") == "default"
        and same_path(delegate.get("raw", ""), default_hooks)
        and config["hooks"].get("previous_local") is None,
        result.stdout + result.stderr,
    )
    check("verify with chained default delegate", qp(("verify",), repo).returncode == 0)
    first = commit_file(repo, "p1.txt", "p1\n", "first chained")
    log_text = read_text(log) if log.is_file() else ""
    check(
        "default delegate runs before qp and commit succeeds",
        first.returncode == 0
        and "pre-commit" in log_text
        and head_count(repo) == 1,
        first.stdout + first.stderr,
    )
    check(
        "commit-msg wrapper invokes delegate through git",
        "commit-msg:.git/COMMIT_EDITMSG" in log_text
        or "commit-msg:" in log_text,
        log_text,
    )

    # failing delegate: exit status preserved, qp skipped
    make_delegate(
        default_hooks / "pre-commit",
        "printf 'fail-delegate\\n' >> %s\nexit 7\n" % sh_quote(log),
    )
    write_file(repo / "QVERSION", "9.9.9\n")
    wrapper = repo / ".git/qprotocol/hooks/pre-commit"
    if SH:
        direct = run_sh((str(wrapper),), repo)
        direct_text = direct.stdout + direct.stderr
        check(
            "failing delegate status preserved and qp skipped",
            direct.returncode == 7
            and "fail-delegate" in (read_text(log) if log.is_file() else "")
            and "FAIL version" not in direct_text,
            "rc=%s out=%s" % (direct.returncode, direct_text[-200:]),
        )
    else:
        check("failing delegate status preserved and qp skipped", True, "skipped: no sh")

    # delegate succeeds then qp fails
    make_delegate(
        default_hooks / "pre-commit",
        "printf 'ok-delegate\\n' >> %s\nexit 0\n" % sh_quote(log),
    )
    if SH:
        direct2 = run_sh((str(wrapper),), repo)
        text2 = direct2.stdout + direct2.stderr
        check(
            "delegate success then qp check failure returned",
            direct2.returncode == 1
            and "FAIL version (QVERSION)" in text2
            and "ok-delegate" in (read_text(log) if log.is_file() else ""),
            "rc=%s out=%s" % (direct2.returncode, text2[-240:]),
        )
    else:
        check("delegate success then qp check failure returned", True, "skipped: no sh")
    write_file(repo / "QVERSION", "0.1.0\n")

    # delegate failure blocks real git commit
    make_delegate(
        default_hooks / "pre-commit",
        "printf 'fail-delegate\\n' >> %s\nexit 7\n" % sh_quote(log),
    )
    write_file(repo / "p2.txt", "p2\n")
    git(("add", "p2.txt"), repo)
    blocked = git(("commit", "-q", "-m", "delegate fail"), repo)
    check(
        "delegate failure blocks git commit",
        blocked.returncode != 0 and head_count(repo) == 1,
        (blocked.stdout + blocked.stderr)[-300:],
    )
    make_delegate(
        default_hooks / "pre-commit",
        "printf 'ok-delegate\\n' >> %s\nexit 0\n" % sh_quote(log),
    )
    unblocked = git(("commit", "-q", "-m", "delegate ok"), repo)
    check("commit allowed when delegate returns 0 and qp passes", unblocked.returncode == 0 and head_count(repo) == 2)

    # other hook wrappers: missing delegate exits 0, failing delegate status preserved
    (default_hooks / "commit-msg").unlink()
    if SH:
        no_delegate = run_sh(
            (str(repo / ".git/qprotocol/hooks/commit-msg"), "msg"), repo
        )
        no_pre_push = run_sh(
            (str(repo / ".git/qprotocol/hooks/pre-push"),), repo
        )
        check(
            "other wrapper without delegate exits 0",
            no_delegate.returncode == 0 and no_pre_push.returncode == 0,
            "commit-msg=%s pre-push=%s" % (no_delegate.returncode, no_pre_push.returncode),
        )
        make_delegate(default_hooks / "commit-msg", "exit 4\n")
        failing_other = run_sh(
            (str(repo / ".git/qprotocol/hooks/commit-msg"), "msg"), repo
        )
        check(
            "other wrapper preserves delegate exit status",
            failing_other.returncode == 4,
            "rc=%s" % failing_other.returncode,
        )
    else:
        check("other wrapper without delegate exits 0", True, "skipped: no sh")
        check("other wrapper preserves delegate exit status", True, "skipped: no sh")

    # qp missing / broken in hook
    qp_path = repo / ".git/qprotocol/qp-path"
    qp_path.unlink()
    write_file(repo / "p3.txt", "p3\n")
    git(("add", "p3.txt"), repo)
    missing_hook = git(("commit", "-q", "-m", "missing qp"), repo, strip_qp=True)
    missing_text = missing_hook.stdout + missing_hook.stderr
    check(
        "hook blocks when qp-path is missing and qp is not on PATH",
        missing_hook.returncode != 0
        and head_count(repo) == 2
        and "qp not found" in missing_text
        and "commit blocked" in missing_text,
        missing_text[-300:],
    )
    write_file(qp_path, "/nonexistent/qp-launcher\n")
    broken_hook = git(("commit", "-q", "-m", "broken qp"), repo, strip_qp=True)
    broken_text = broken_hook.stdout + broken_hook.stderr
    check(
        "hook blocks when recorded qp path does not exist",
        broken_hook.returncode != 0
        and head_count(repo) == 2
        and "qp not found" in broken_text,
        broken_text[-300:],
    )


def test_chain_previous_local():
    repo = make_repo("project-local-chain")
    log = BASE / "delegate-local.log"
    default_log = BASE / "delegate-default-wrong.log"
    make_delegate(
        repo / "myhooks" / "pre-commit",
        "printf 'local-delegate\\n' >> %s\nexit 0\n" % sh_quote(log),
    )
    make_delegate(
        repo / ".git/hooks/pre-commit",
        "printf 'default-wrong\\n' >> %s\nexit 0\n" % sh_quote(default_log),
    )
    git(("config", "--local", "core.hooksPath", "myhooks"), repo)
    result = init_qdev(repo)
    config = json.loads(read_text(repo / ".git/qprotocol/config"))
    delegate = config["hooks"]["delegate"]
    previous = config["hooks"].get("previous_local")
    local_after = git(("config", "--local", "--get", "core.hooksPath"), repo)
    check(
        "init records previous local relative hooksPath",
        result.returncode == 0
        and delegate.get("scope") == "local"
        and delegate.get("raw") == "myhooks"
        and previous == {"present": True, "raw": "myhooks"}
        and same_path(local_after.stdout.strip(), repo / ".git/qprotocol/hooks"),
        json.dumps(config["hooks"]),
    )
    check("verify with local delegate", qp(("verify",), repo).returncode == 0)
    commit = commit_file(repo, "pl.txt", "pl\n", "local chain")
    check(
        "previous local delegate runs, default hook does not",
        commit.returncode == 0
        and log.is_file()
        and "local-delegate" in read_text(log)
        and not default_log.exists(),
        commit.stdout + commit.stderr,
    )
    sub = repo / "subdir"
    sub.mkdir()
    if SH:
        from_sub = run_sh((str(repo / ".git/qprotocol/hooks/pre-commit"),), sub)
        check(
            "relative delegate resolves against toplevel from subfolder",
            from_sub.returncode == 0
            and read_text(log).count("local-delegate") >= 2,
            "rc=%s" % from_sub.returncode,
        )
    else:
        check("relative delegate resolves against toplevel from subfolder", True, "skipped: no sh")
    un = qp(("uninstall", "--force"), repo)
    restored = git(("config", "--local", "--get", "core.hooksPath"), repo)
    check(
        "uninstall restores previous local hooksPath raw value",
        un.returncode == 0 and restored.stdout.strip() == "myhooks",
        un.stdout + un.stderr + restored.stdout,
    )
    after = commit_file(repo, "pl2.txt", "pl2\n", "after uninstall")
    check(
        "restored local delegate still works after uninstall",
        after.returncode == 0 and read_text(log).count("local-delegate") >= 3,
        after.stdout + after.stderr,
    )


def test_chain_global():
    repo = make_repo("project-global-chain")
    log = BASE / "delegate-global.log"
    global_config = BASE / "global-chain.gitconfig"
    global_hooks = BASE / "global-hooks"
    make_delegate(
        global_hooks / "pre-commit",
        "printf 'global-delegate\\n' >> %s\nexit 0\n" % sh_quote(log),
    )
    write_file(
        global_config,
        "[core]\n\thooksPath = %s\n" % str(global_hooks).replace("\\", "/"),
    )
    result = init_qdev(repo, global_config=global_config)
    config = json.loads(read_text(repo / ".git/qprotocol/config"))
    delegate = config["hooks"]["delegate"]
    check(
        "init records global delegate",
        result.returncode == 0
        and delegate.get("scope") == "global"
        and same_path(delegate.get("raw", ""), global_hooks)
        and config["hooks"].get("previous_local") is None,
        result.stdout + result.stderr + json.dumps(config.get("hooks", {})),
    )
    local = git(("config", "--local", "--get", "core.hooksPath"), repo, global_config=global_config)
    check(
        "local core.hooksPath overrides global while chained",
        same_path(local.stdout.strip(), repo / ".git/qprotocol/hooks")
        and qp(("verify",), repo, global_config=global_config).returncode == 0,
    )
    commit = commit_file(repo, "pg.txt", "pg\n", "global chain", global_config=global_config)
    check(
        "global delegate runs through chain",
        commit.returncode == 0 and log.is_file() and "global-delegate" in read_text(log),
        commit.stdout + commit.stderr,
    )
    un = qp(("uninstall", "--force"), repo, global_config=global_config)
    local_after = git(("config", "--local", "--get", "core.hooksPath"), repo, global_config=global_config)
    effective = git(("config", "--get", "core.hooksPath"), repo, global_config=global_config)
    check(
        "uninstall unsets local and global becomes effective again",
        un.returncode == 0
        and local_after.returncode != 0
        and effective.returncode == 0
        and same_path(effective.stdout.strip(), global_hooks),
        un.stdout + un.stderr + "effective=" + effective.stdout,
    )
    after = commit_file(repo, "pg2.txt", "pg2\n", "global after", global_config=global_config)
    check(
        "global delegate works after uninstall",
        after.returncode == 0 and read_text(log).count("global-delegate") >= 2,
        after.stdout + after.stderr,
    )


def test_chain_overwrite_rechain():
    repo = make_repo("project-overwrite-chain")
    log = BASE / "delegate-other.log"
    check("baseline init for rechain", init_qdev(repo).returncode == 0)
    check("baseline verify for rechain", qp(("verify",), repo).returncode == 0)
    other_hooks = repo / "other_hooks"
    make_delegate(
        other_hooks / "pre-commit",
        "printf 'other-delegate\\n' >> %s\nexit 0\n" % sh_quote(log),
    )
    git(("config", "--local", "core.hooksPath", "other_hooks"), repo)
    overwritten = qp(("verify",), repo)
    check(
        "verify fails when another tool overwrites core.hooksPath",
        overwritten.returncode == 1
        and "core.hooksPath" in overwritten.stdout
        and "qp init qdev" in overwritten.stdout,
        overwritten.stdout,
    )
    rechain = init_qdev(repo)
    config = json.loads(read_text(repo / ".git/qprotocol/config"))
    delegate = config["hooks"]["delegate"]
    previous = config["hooks"].get("previous_local")
    local = git(("config", "--local", "--get", "core.hooksPath"), repo)
    check(
        "re-init re-chains over the external local value",
        rechain.returncode == 0
        and delegate.get("scope") == "local"
        and delegate.get("raw") == "other_hooks"
        and previous == {"present": True, "raw": "other_hooks"}
        and same_path(local.stdout.strip(), repo / ".git/qprotocol/hooks")
        and qp(("verify",), repo).returncode == 0,
        rechain.stdout + rechain.stderr + json.dumps(config.get("hooks", {})),
    )
    commit = commit_file(repo, "po.txt", "po\n", "rechain")
    check(
        "re-chained delegate runs",
        commit.returncode == 0 and log.is_file() and "other-delegate" in read_text(log),
        commit.stdout + commit.stderr,
    )
    un = qp(("uninstall", "--force"), repo)
    restored = git(("config", "--local", "--get", "core.hooksPath"), repo)
    check(
        "uninstall restores the external local value",
        un.returncode == 0 and restored.stdout.strip() == "other_hooks",
        un.stdout + un.stderr + restored.stdout,
    )


# ------------------------------------------------------------- legacy refusal


def test_legacy_refusal():
    repo = make_repo("project-legacy")
    write_file(repo / "PROJECT.json", "{}\n")
    write_file(repo / "tools/check_memory.py", "# old checker\n")
    git(("add", "PROJECT.json", "tools/check_memory.py"), repo)
    git(("commit", "-q", "-m", "legacy"), repo)
    git(("config", "--local", "core.hooksPath", "tools/hooks"), repo)
    result = init_qdev(repo)
    check(
        "legacy repo-mode project refused exit 2",
        result.returncode == 2
        and ("legacy" in result.stderr or "refus" in result.stderr)
        and not (repo / "QAGENTS.md").exists()
        and not (repo / "QPROJECT.json").exists()
        and not (repo / ".git/qprotocol/names.json").exists(),
        result.stdout + result.stderr,
    )


# ------------------------------------------------------- install/zipapp/launchers


def test_install_and_launchers():
    for rel in ("bin/qp", "bin/qp.cmd", "bin/build_zipapp.py", "install_qp.py"):
        check("source launcher exists: %s" % rel, (REPO / rel).is_file())
    result = subprocess.run(
        [PY, str(REPO / "install_qp.py"), "--help"],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "install_qp --help",
        result.returncode == 0
        and "--bin-dir" in result.stdout
        and "--data-dir" in result.stdout
        and "--no-agent-rules" in result.stdout
        and "--no-agent-commands" in result.stdout
        and "--rules-only" in result.stdout,
        result.stdout[:200],
    )
    bin_dir = BASE / "inst-bin"
    data_dir = BASE / "inst-data"
    fake_home = BASE / "fake-home"
    opencode_agents = fake_home / ".config" / "opencode" / "AGENTS.md"
    opencode_agents.parent.mkdir(parents=True, exist_ok=True)
    opencode_agents.write_bytes(b"# Existing OpenCode rule\nkeep this line\n")
    first = subprocess.run(
        [
            PY,
            str(REPO / "install_qp.py"),
            "--bin-dir",
            str(bin_dir),
            "--data-dir",
            str(data_dir),
            "--home",
            str(fake_home),
        ],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    pyz = data_dir / "qp.pyz"
    posix_launcher = bin_dir / "qp"
    cmd_launcher = bin_dir / "qp.cmd"
    check(
        "install_qp builds zipapp and launchers",
        first.returncode == 0
        and pyz.is_file()
        and posix_launcher.is_file()
        and (os.name != "nt" or cmd_launcher.is_file())
        and "PATH" in first.stdout,
        first.stdout + first.stderr,
    )
    claude_memory = fake_home / ".claude" / "CLAUDE.md"
    cursor_rule = fake_home / ".cursor" / "rules" / "q-protocol-auto-discovery.mdc"
    antigravity_rule = fake_home / ".gemini" / "config" / "rules" / "q-protocol.md"
    grok_rule = fake_home / ".grok" / "rules" / "q-protocol.md"
    oc_text = opencode_agents.read_text(encoding="utf-8")
    antigravity_fields = parse_frontmatter(read_text(antigravity_rule))
    check(
        "install_qp writes Q-PROTOKOL auto-discovery rules",
        first.returncode == 0
        and "keep this line" in oc_text
        and oc_text.count("Q-PROTOKOL (auto-discovery)") == 1
        and "If `QAGENTS.md` exists at the repository root" in oc_text
        and "session protocol, routing, and verification rules" in oc_text
        and claude_memory.is_file()
        and "Q-PROTOKOL (auto-discovery)" in claude_memory.read_text(encoding="utf-8")
        and "QAGENTS.md" in claude_memory.read_text(encoding="utf-8")
        and cursor_rule.is_file()
        and "alwaysApply: true" in cursor_rule.read_text(encoding="utf-8")
        and "Q-PROTOKOL (auto-discovery)" in cursor_rule.read_text(encoding="utf-8")
        and antigravity_rule.is_file()
        and antigravity_fields is not None
        and antigravity_fields.get("trigger") == "always_on"
        and antigravity_fields.get("description") == "Q-PROTOKOL local layer auto-discovery"
        and read_text(antigravity_rule).count("Q-PROTOKOL (auto-discovery)") == 1
        and grok_rule.is_file()
        and read_text(grok_rule).startswith("<!-- qp:auto-discovery:begin -->")
        and read_text(grok_rule).count("Q-PROTOKOL (auto-discovery)") == 1,
        first.stdout + first.stderr,
    )
    check(
        "installed POSIX launcher executable on POSIX",
        os.name == "nt" or bool(posix_launcher.stat().st_mode & 0o111),
    )
    version = subprocess.run(
        [PY, str(pyz), "--version"],
        cwd=str(BASE),
        env=_env(),
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "zipapp runs --version",
        version.returncode == 0 and "qp " + ENGINE_VERSION in version.stdout,
        version.stdout + version.stderr,
    )
    if os.name == "nt":
        launched = subprocess.run(
            ["cmd", "/c", str(cmd_launcher), "--version"],
            cwd=str(BASE),
            env=_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check(
            "Windows qp.cmd runs --version",
            launched.returncode == 0 and "qp " + ENGINE_VERSION in launched.stdout,
            launched.stdout + launched.stderr,
        )
        bogus = subprocess.run(
            ["cmd", "/c", str(cmd_launcher), "bogus-command"],
            cwd=str(BASE),
            env=_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check(
            "Windows qp.cmd propagates unknown command exit 2",
            bogus.returncode == 2,
            "exit %d: %s" % (bogus.returncode, (bogus.stdout + bogus.stderr)[-200:]),
        )
        outside = subprocess.run(
            ["cmd", "/c", str(cmd_launcher), "status"],
            cwd=str(BASE),
            env=_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check(
            "Windows qp.cmd propagates status outside repo exit 2",
            outside.returncode == 2,
            "exit %d: %s" % (outside.returncode, (outside.stdout + outside.stderr)[-200:]),
        )
        source_cmd = REPO / "bin" / "qp.cmd"
        source_version = subprocess.run(
            ["cmd", "/c", str(source_cmd), "--version"],
            cwd=str(BASE),
            env=_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check(
            "source bin/qp.cmd runs --version",
            source_version.returncode == 0
            and "qp " + ENGINE_VERSION in source_version.stdout,
            source_version.stdout + source_version.stderr,
        )
        source_bogus = subprocess.run(
            ["cmd", "/c", str(source_cmd), "bogus-command"],
            cwd=str(BASE),
            env=_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check(
            "source bin/qp.cmd propagates unknown command exit 2",
            source_bogus.returncode == 2,
            "exit %d: %s"
            % (source_bogus.returncode, (source_bogus.stdout + source_bogus.stderr)[-200:]),
        )
        source_outside = subprocess.run(
            ["cmd", "/c", str(source_cmd), "status"],
            cwd=str(BASE),
            env=_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check(
            "source bin/qp.cmd propagates status outside repo exit 2",
            source_outside.returncode == 2,
            "exit %d: %s"
            % (source_outside.returncode, (source_outside.stdout + source_outside.stderr)[-200:]),
        )
    if SH:
        launched = subprocess.run(
            [SH, str(posix_launcher), "--version"],
            cwd=str(BASE),
            env=_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check(
            "POSIX qp launcher runs --version",
            launched.returncode == 0 and "qp " + ENGINE_VERSION in launched.stdout,
            launched.stdout + launched.stderr,
        )
    else:
        check("POSIX qp launcher runs --version", True, "skipped: no sh")

    pyz_bytes = pyz.read_bytes()
    launcher_bytes = posix_launcher.read_bytes()
    cmd_bytes = cmd_launcher.read_bytes() if cmd_launcher.is_file() else None
    oc_bytes = opencode_agents.read_bytes()
    claude_bytes = claude_memory.read_bytes()
    cursor_bytes = cursor_rule.read_bytes()
    antigravity_bytes = antigravity_rule.read_bytes()
    grok_bytes = grok_rule.read_bytes()
    second = subprocess.run(
        [
            PY,
            str(REPO / "install_qp.py"),
            "--bin-dir",
            str(bin_dir),
            "--data-dir",
            str(data_dir),
            "--home",
            str(fake_home),
        ],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "install_qp is idempotent (same bytes)",
        second.returncode == 0
        and pyz.read_bytes() == pyz_bytes
        and posix_launcher.read_bytes() == launcher_bytes
        and (cmd_bytes is None or cmd_launcher.read_bytes() == cmd_bytes)
        and opencode_agents.read_bytes() == oc_bytes
        and claude_memory.read_bytes() == claude_bytes
        and cursor_rule.read_bytes() == cursor_bytes
        and antigravity_rule.read_bytes() == antigravity_bytes
        and grok_rule.read_bytes() == grok_bytes
        and opencode_agents.read_text(encoding="utf-8").count("Q-PROTOKOL (auto-discovery)") == 1
        and "up to date" in second.stdout,
        second.stdout + second.stderr,
    )
    det_root = BASE / "det-install"
    det_a = BASE / "det-a.pyz"
    det_b = BASE / "det-b.pyz"
    shutil.copytree(
        str(REPO / "qp"),
        str(det_root / "qp"),
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    shutil.copy2(str(REPO / "install_qp.py"), str(det_root / "install_qp.py"))
    det_code = (
        "import os, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import install_qp\n"
        "install_qp.build_zipapp(sys.argv[2])\n"
        "for root, dirs, files in os.walk(os.path.join(sys.argv[1], 'qp')):\n"
        "    os.utime(root, (1000000000, 1000000000))\n"
        "    for name in dirs + files:\n"
        "        os.utime(os.path.join(root, name), (1000000000, 1000000000))\n"
        "install_qp.build_zipapp(sys.argv[3])\n"
    )
    det_run = subprocess.run(
        [PY, "-c", det_code, str(det_root), str(det_a), str(det_b)],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    det_same = (
        det_run.returncode == 0
        and det_a.is_file()
        and det_b.is_file()
        and det_a.read_bytes() == det_b.read_bytes() == pyz_bytes
    )
    check(
        "consecutive zipapp builds ignore mtimes and are byte-identical",
        det_same,
        det_run.stdout + det_run.stderr,
    )
    if det_same:
        with zipfile.ZipFile(str(det_a)) as archive:
            infos = archive.infolist()
        det_zip = (
            len(infos) > 0
            and all(not info.filename.endswith("/") for info in infos)
            and all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in infos)
            and [info.filename for info in infos]
            == sorted(info.filename for info in infos)
        )
    else:
        det_zip = False
    check(
        "zipapp has no directory entries and fixed sorted metadata",
        det_zip,
        "entries=%d" % (len(infos) if det_same else 0),
    )
    rules_home = BASE / "rules-only-home"
    rules_only = subprocess.run(
        [
            PY,
            str(REPO / "install_qp.py"),
            "--rules-only",
            "--home",
            str(rules_home),
        ],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "install_qp --rules-only writes only agent rules",
        rules_only.returncode == 0
        and (rules_home / ".config" / "opencode" / "AGENTS.md").is_file()
        and (rules_home / ".claude" / "CLAUDE.md").is_file()
        and (rules_home / ".cursor" / "rules" / "q-protocol-auto-discovery.mdc").is_file()
        and (rules_home / ".gemini" / "config" / "rules" / "q-protocol.md").is_file()
        and (rules_home / ".grok" / "rules" / "q-protocol.md").is_file()
        and not (rules_home / ".config" / "opencode" / "commands").exists()
        and not (rules_home / ".claude" / "commands").exists()
        and not (rules_home / ".cursor" / "skills").exists()
        and not (rules_home / ".gemini" / "config" / "skills").exists()
        and not (rules_home / ".grok" / "skills").exists()
        and not (BASE / "inst-rules-only").exists(),
        rules_only.stdout + rules_only.stderr,
    )
    old_header_home = BASE / "cursor-old-header-home"
    old_header_rule = old_header_home / ".cursor" / "rules" / "q-protocol-auto-discovery.mdc"
    current_rule_text = read_text(cursor_rule)
    old_rule_text = current_rule_text.replace(
        "description: Q-PROTOKOL local layer auto-discovery",
        "description: Q-PROTOCOL local layer auto-discovery",
        1,
    )
    write_file(old_header_rule, old_rule_text)
    header_cmd = [
        PY,
        str(REPO / "install_qp.py"),
        "--rules-only",
        "--home",
        str(old_header_home),
    ]
    header_fix = subprocess.run(
        header_cmd,
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "install_qp rewrites a Cursor rule with an old header",
        header_fix.returncode == 0
        and old_rule_text != current_rule_text
        and old_header_rule.read_bytes() == cursor_bytes
        and "Q-PROTOCOL" not in read_text(old_header_rule)
        and "auto-discovery wrote:" in header_fix.stdout,
        header_fix.stdout + header_fix.stderr,
    )
    header_again = subprocess.run(
        header_cmd,
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "Cursor rule header rewrite is idempotent",
        header_again.returncode == 0
        and old_header_rule.read_bytes() == cursor_bytes
        and "up to date" in header_again.stdout,
        header_again.stdout + header_again.stderr,
    )
    foreign_rules_home = BASE / "dedicated-foreign-rules-home"
    foreign_antigravity_rule = (
        foreign_rules_home / ".gemini" / "config" / "rules" / "q-protocol.md"
    )
    foreign_grok_rule = foreign_rules_home / ".grok" / "rules" / "q-protocol.md"
    foreign_rule_text = "# hand written rule\nkeep me\n"
    write_file(foreign_antigravity_rule, foreign_rule_text)
    write_file(foreign_grok_rule, foreign_rule_text)
    foreign_rules = subprocess.run(
        [
            PY,
            str(REPO / "install_qp.py"),
            "--rules-only",
            "--home",
            str(foreign_rules_home),
        ],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "foreign dedicated rules without marker are skipped",
        foreign_rules.returncode == 0
        and read_text(foreign_antigravity_rule) == foreign_rule_text
        and read_text(foreign_grok_rule) == foreign_rule_text
        and foreign_rules.stdout.count("skipped (foreign file, missing qp marker)") >= 2
        and (foreign_rules_home / ".config" / "opencode" / "AGENTS.md").is_file()
        and (foreign_rules_home / ".claude" / "CLAUDE.md").is_file()
        and (
            foreign_rules_home / ".cursor" / "rules" / "q-protocol-auto-discovery.mdc"
        ).is_file(),
        foreign_rules.stdout + foreign_rules.stderr,
    )
    rewrite_home = BASE / "dedicated-rewrite-rules-home"
    rewrite_cmd = [
        PY,
        str(REPO / "install_qp.py"),
        "--rules-only",
        "--home",
        str(rewrite_home),
    ]
    rewrite_first = subprocess.run(
        rewrite_cmd,
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    rewrite_antigravity_rule = rewrite_home / ".gemini" / "config" / "rules" / "q-protocol.md"
    rewrite_grok_rule = rewrite_home / ".grok" / "rules" / "q-protocol.md"
    write_file(rewrite_antigravity_rule, read_text(rewrite_antigravity_rule) + "stale edit\n")
    write_file(rewrite_grok_rule, read_text(rewrite_grok_rule) + "stale edit\n")
    rewrite_second = subprocess.run(
        rewrite_cmd,
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "marked Antigravity and Grok rules with stale content are rewritten",
        rewrite_first.returncode == 0
        and rewrite_second.returncode == 0
        and rewrite_antigravity_rule.read_bytes() == antigravity_bytes
        and rewrite_grok_rule.read_bytes() == grok_bytes
        and "auto-discovery wrote:" in rewrite_second.stdout,
        rewrite_first.stdout + rewrite_second.stdout + rewrite_second.stderr,
    )

    repo_zip = make_repo("project-zipapp")
    zip_init = subprocess.run(
        [PY, str(pyz), "init", "qdev"],
        cwd=str(repo_zip),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    zip_verify = subprocess.run(
        [PY, str(pyz), "verify"],
        cwd=str(repo_zip),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    check(
        "zipapp init and verify in a temporary repo",
        zip_init.returncode == 0
        and zip_verify.returncode == 0
        and (repo_zip / "QAGENTS.md").is_file(),
        zip_init.stdout + zip_init.stderr + zip_verify.stdout + zip_verify.stderr,
    )
    zip_commit = commit_file(repo_zip, "z.txt", "z\n", "zip commit")
    check(
        "zipapp hook chain works after init",
        zip_commit.returncode == 0 and head_count(repo_zip) == 1,
        zip_commit.stdout + zip_commit.stderr,
    )
    if os.name == "nt":
        repo_launch = make_repo("project-installed-cmd")
        installed_init = subprocess.run(
            ["cmd", "/c", str(cmd_launcher), "init", "qdev"],
            cwd=str(repo_launch),
            env=_env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=180,
        )
        recorded = (
            read_text(repo_launch / ".git/qprotocol/qp-path").strip()
            if (repo_launch / ".git/qprotocol/qp-path").is_file()
            else ""
        )
        installed_commit = commit_file(repo_launch, "li.txt", "li\n", "installed cmd")
        check(
            "installed Windows launcher init records qp-path and commits",
            installed_init.returncode == 0
            and same_path(recorded, cmd_launcher)
            and installed_commit.returncode == 0
            and head_count(repo_launch) == 1,
            installed_init.stderr + installed_commit.stdout + installed_commit.stderr,
        )
        write_file(repo_launch / "leak.txt", "l\n")
        git(("add", "leak.txt"), repo_launch)
        git(("add", "-f", "QHANDOFF.md"), repo_launch)
        blocked_launch = git(("commit", "-q", "-m", "leaked layer"), repo_launch)
        blocked_launch_text = blocked_launch.stdout + blocked_launch.stderr
        check(
            "installed Windows launcher blocks violation commit",
            blocked_launch.returncode != 0
            and head_count(repo_launch) == 1
            and "layer path tracked" in blocked_launch_text
            and "commit blocked" in blocked_launch_text,
            "exit %d: %s" % (blocked_launch.returncode, blocked_launch_text[-400:]),
        )
        git(("rm", "--cached", "-q", "QHANDOFF.md"), repo_launch)
        fixed_launch = commit_file(repo_launch, "ok.txt", "ok\n", "after leak fix")
        check(
            "installed Windows launcher allows commit after fix",
            fixed_launch.returncode == 0 and head_count(repo_launch) == 2,
            fixed_launch.stdout + fixed_launch.stderr,
        )
    if SH:
        repo_sh = make_repo("project-installed-sh")
        sh_init = subprocess.run(
            [SH, str(posix_launcher), "init", "qdev"],
            cwd=str(repo_sh),
            env=_env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=180,
        )
        sh_recorded = (
            read_text(repo_sh / ".git/qprotocol/qp-path").strip()
            if (repo_sh / ".git/qprotocol/qp-path").is_file()
            else ""
        )
        sh_commit = commit_file(repo_sh, "ls.txt", "ls\n", "installed sh")
        check(
            "installed POSIX launcher init records qp-path and commits",
            sh_init.returncode == 0
            and same_path(sh_recorded, posix_launcher)
            and sh_commit.returncode == 0
            and head_count(repo_sh) == 1,
            sh_init.stderr + sh_commit.stdout + sh_commit.stderr,
        )
    built = BASE / "built" / "qp.pyz"
    build = subprocess.run(
        [PY, str(REPO / "bin" / "build_zipapp.py"), str(built)],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    built_version = subprocess.run(
        [PY, str(built), "--version"],
        cwd=str(BASE),
        env=_env(),
        capture_output=True,
        text=True,
        timeout=120,
    ) if built.is_file() else None
    check(
        "bin/build_zipapp.py builds a runnable archive",
        build.returncode == 0
        and built.is_file()
        and built_version is not None
        and built_version.returncode == 0
        and "qp " + ENGINE_VERSION in built_version.stdout,
        build.stdout + build.stderr,
    )


# ------------------------------------------------------- agent command files


def test_install_agent_commands():
    home = BASE / "commands-home"
    bin_dir = BASE / "commands-bin"
    data_dir = BASE / "commands-data"
    install_cmd = [
        PY,
        str(REPO / "install_qp.py"),
        "--bin-dir",
        str(bin_dir),
        "--data-dir",
        str(data_dir),
        "--home",
        str(home),
    ]
    first = subprocess.run(
        install_cmd,
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    families = (
        ("qdev", "QDev/contract/contract.md", "QDev contract prompt"),
        ("qhpc", "QHPC/contract/contract.md", "QHPC contract prompt"),
        ("qmath", "QMath/contract/contract.md", "QMath contract prompt"),
    )
    paths = {}
    for family, _spec, _description in families:
        paths[family] = {
            "opencode": home / ".config" / "opencode" / "commands" / (family + ".md"),
            "claude": home / ".claude" / "commands" / (family + ".md"),
            "cursor": home / ".cursor" / "skills" / family / "SKILL.md",
            "antigravity": home / ".gemini" / "config" / "skills" / family / "SKILL.md",
            "grok": home / ".grok" / "skills" / family / "SKILL.md",
        }
    all_files = [p for group in paths.values() for p in group.values()]
    check(
        "install_qp writes fifteen agent command files",
        first.returncode == 0
        and len(all_files) == 15
        and all(p.is_file() for p in all_files)
        and "agent command wrote:" in first.stdout,
        first.stdout + first.stderr,
    )
    checkout = REPO.resolve().as_posix()
    frontmatter_problems = []
    marker_problems = []
    placeholder_problems = []
    spec_problems = []
    guard_problems = []
    shell_problems = []
    args_problems = []
    cursor_problems = []
    description_problems = []
    for family, spec_rel, description in families:
        spec_path = REPO.resolve() / spec_rel
        if not spec_path.is_file():
            spec_problems.append("missing spec %s" % spec_path)
        expected_path = checkout + "/" + spec_rel
        for tool, path in paths[family].items():
            if not path.is_file():
                continue
            text = read_text(path)
            fields = parse_frontmatter(text)
            if fields is None:
                frontmatter_problems.append("%s %s" % (family, tool))
            else:
                if fields.get("description") != description:
                    description_problems.append("%s %s" % (family, tool))
                if tool == "opencode":
                    if "disable-model-invocation" in fields or "name" in fields or "paths" in fields:
                        frontmatter_problems.append("%s %s extra fields" % (family, tool))
                elif tool == "claude":
                    if fields.get("disable-model-invocation") != "true":
                        frontmatter_problems.append("%s %s disable" % (family, tool))
                    if "name" in fields or "paths" in fields:
                        frontmatter_problems.append("%s %s fields" % (family, tool))
                elif tool == "antigravity":
                    if (
                        fields.get("name") != family
                        or "disable-model-invocation" in fields
                        or "disable-slash-command" in fields
                        or "paths" in fields
                    ):
                        frontmatter_problems.append("%s %s fields" % (family, tool))
                elif tool == "grok":
                    if (
                        fields.get("name") != family
                        or fields.get("disable-model-invocation") != "true"
                        or "paths" in fields
                    ):
                        frontmatter_problems.append("%s %s fields" % (family, tool))
                else:
                    if fields.get("name") != family or fields.get("disable-model-invocation") != "true":
                        frontmatter_problems.append("%s %s fields" % (family, tool))
            if "qp agent commands - generated by install_qp.py" not in text:
                marker_problems.append("%s %s" % (family, tool))
            for token in ("<Q-PROTOKOL>", "<folder>", "<2-3 sentences"):
                if token in text:
                    placeholder_problems.append("%s %s %s" % (family, tool, token))
            if expected_path not in text or not spec_path.is_file():
                spec_problems.append("%s %s" % (family, tool))
            if "ask me for 2-3 sentences and stop" not in text:
                guard_problems.append("%s %s" % (family, tool))
            if "!`" in text or "```!" in text:
                shell_problems.append("%s %s" % (family, tool))
            if tool in ("opencode", "claude", "grok"):
                if "$ARGUMENTS" not in text:
                    args_problems.append("%s %s missing" % (family, tool))
            else:
                if "$ARGUMENTS" in text:
                    args_problems.append("%s %s present" % (family, tool))
                if (
                    "I wrote in my message after /%s" % family not in text
                    or "after `/%s`" % family not in text
                ):
                    cursor_problems.append("%s %s" % (family, tool))
    check("agent command frontmatter is first line and valid", not frontmatter_problems, frontmatter_problems)
    check("agent command descriptions set", not description_problems, description_problems)
    check("agent command generated marker present", not marker_problems, marker_problems)
    check("agent commands resolve placeholders", not placeholder_problems, placeholder_problems)
    check("agent command spec path resolves to a real file", not spec_problems, spec_problems)
    check("agent command empty-idea guard present", not guard_problems, guard_problems)
    check("agent commands have no shell blocks", not shell_problems, shell_problems)
    check("$ARGUMENTS only in OpenCode, Claude Code and Grok Build commands", not args_problems, args_problems)
    check(
        "Cursor and Antigravity commands cite the user message after the command",
        not cursor_problems,
        cursor_problems,
    )

    before = {str(p): p.read_bytes() for p in all_files}
    second = subprocess.run(
        install_cmd,
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    check(
        "second install_qp keeps agent commands up to date",
        second.returncode == 0
        and all(p.read_bytes() == before[str(p)] for p in all_files if p.is_file())
        and "agent command up to date:" in second.stdout,
        second.stdout + second.stderr,
    )

    stale = paths["qdev"]["claude"]
    write_file(stale, read_text(stale) + "\nstale edit\n")
    stale_grok = paths["qdev"]["grok"]
    write_file(stale_grok, read_text(stale_grok) + "\nstale edit\n")
    stale_antigravity = paths["qdev"]["antigravity"]
    write_file(stale_antigravity, read_text(stale_antigravity) + "\nstale edit\n")
    repaired = subprocess.run(
        install_cmd,
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    check(
        "marked agent command with stale content is rewritten",
        repaired.returncode == 0
        and stale.read_bytes() == before[str(stale)]
        and stale_grok.read_bytes() == before[str(stale_grok)]
        and stale_antigravity.read_bytes() == before[str(stale_antigravity)]
        and "agent command wrote:" in repaired.stdout,
        repaired.stdout + repaired.stderr,
    )

    foreign_home = BASE / "commands-foreign-home"
    foreign_path = foreign_home / ".config" / "opencode" / "commands" / "qdev.md"
    write_file(foreign_path, "# hand written command\nkeep me\n")
    foreign_antigravity_path = (
        foreign_home / ".gemini" / "config" / "skills" / "qdev" / "SKILL.md"
    )
    foreign_grok_path = foreign_home / ".grok" / "skills" / "qdev" / "SKILL.md"
    write_file(foreign_antigravity_path, "# hand written skill\nkeep me\n")
    write_file(foreign_grok_path, "# hand written skill\nkeep me\n")
    foreign = subprocess.run(
        [
            PY,
            str(REPO / "install_qp.py"),
            "--bin-dir",
            str(BASE / "commands-foreign-bin"),
            "--data-dir",
            str(BASE / "commands-foreign-data"),
            "--home",
            str(foreign_home),
        ],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    check(
        "foreign agent command without marker is skipped",
        foreign.returncode == 0
        and read_text(foreign_path) == "# hand written command\nkeep me\n"
        and read_text(foreign_antigravity_path) == "# hand written skill\nkeep me\n"
        and read_text(foreign_grok_path) == "# hand written skill\nkeep me\n"
        and foreign.stdout.count("skipped (foreign file, missing qp marker)") >= 3
        and "skipped" in foreign.stdout
        and (foreign_home / ".claude" / "commands" / "qdev.md").is_file()
        and (foreign_home / ".cursor" / "skills" / "qdev" / "SKILL.md").is_file()
        and (
            foreign_home / ".gemini" / "config" / "skills" / "qhpc" / "SKILL.md"
        ).is_file()
        and (foreign_home / ".grok" / "skills" / "qhpc" / "SKILL.md").is_file(),
        foreign.stdout + foreign.stderr,
    )

    no_commands_home = BASE / "commands-off-home"
    off = subprocess.run(
        [
            PY,
            str(REPO / "install_qp.py"),
            "--bin-dir",
            str(BASE / "commands-off-bin"),
            "--data-dir",
            str(BASE / "commands-off-data"),
            "--home",
            str(no_commands_home),
            "--no-agent-commands",
        ],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    check(
        "install_qp --no-agent-commands skips commands and keeps rules",
        off.returncode == 0
        and (no_commands_home / ".config" / "opencode" / "AGENTS.md").is_file()
        and (no_commands_home / ".claude" / "CLAUDE.md").is_file()
        and (no_commands_home / ".cursor" / "rules" / "q-protocol-auto-discovery.mdc").is_file()
        and (no_commands_home / ".gemini" / "config" / "rules" / "q-protocol.md").is_file()
        and (no_commands_home / ".grok" / "rules" / "q-protocol.md").is_file()
        and not (no_commands_home / ".config" / "opencode" / "commands").exists()
        and not (no_commands_home / ".claude" / "commands").exists()
        and not (no_commands_home / ".cursor" / "skills").exists()
        and not (no_commands_home / ".gemini" / "config" / "skills").exists()
        and not (no_commands_home / ".grok" / "skills").exists()
        and "agent command" not in off.stdout,
        off.stdout + off.stderr,
    )

    no_rules_home = BASE / "rules-off-home"
    rules_off = subprocess.run(
        [
            PY,
            str(REPO / "install_qp.py"),
            "--bin-dir",
            str(BASE / "rules-off-bin"),
            "--data-dir",
            str(BASE / "rules-off-data"),
            "--home",
            str(no_rules_home),
            "--no-agent-rules",
        ],
        cwd=str(BASE),
        env=_env(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )
    check(
        "install_qp --no-agent-rules skips rules and keeps commands",
        rules_off.returncode == 0
        and not (no_rules_home / ".config" / "opencode" / "AGENTS.md").exists()
        and not (no_rules_home / ".claude" / "CLAUDE.md").exists()
        and not (
            no_rules_home / ".cursor" / "rules" / "q-protocol-auto-discovery.mdc"
        ).exists()
        and not (no_rules_home / ".gemini" / "config" / "rules" / "q-protocol.md").exists()
        and not (no_rules_home / ".grok" / "rules" / "q-protocol.md").exists()
        and (no_rules_home / ".config" / "opencode" / "commands" / "qdev.md").is_file()
        and (no_rules_home / ".claude" / "commands" / "qdev.md").is_file()
        and (no_rules_home / ".cursor" / "skills" / "qdev" / "SKILL.md").is_file()
        and (no_rules_home / ".gemini" / "config" / "skills" / "qdev" / "SKILL.md").is_file()
        and (no_rules_home / ".grok" / "skills" / "qdev" / "SKILL.md").is_file()
        and "auto-discovery" not in rules_off.stdout,
        rules_off.stdout + rules_off.stderr,
    )


# ------------------------------------------------------------------ QHPC / QMath


def test_init_qhpc():
    repo = make_repo("project-hpc")
    exclude_path = repo / ".git/info/exclude"
    exclude_before = read_text(exclude_path)
    dry = qp(("init", "qhpc", "--dry-run"), repo)
    check(
        "init qhpc --dry-run plans and writes nothing",
        dry.returncode == 0
        and "would create" in dry.stdout
        and "QAGENTS.md" in dry.stdout
        and not (repo / "QAGENTS.md").exists()
        and not (repo / ".git/qprotocol").exists()
        and read_text(exclude_path) == exclude_before
        and git(("config", "--local", "--get", "core.hooksPath"), repo).returncode != 0,
        dry.stdout + dry.stderr,
    )
    result = qp(("init", "qhpc"), repo)
    expected = ("QAGENTS.md", "QPROJECT.json", "QHANDOFF.md", "QVERSION")
    check(
        "init qhpc creates Q files and no state/contract",
        result.returncode == 0
        and all((repo / name).is_file() for name in expected)
        and not (repo / "QSTATE.md").exists()
        and not (repo / "QHPChandoff.md").exists()
        and not (repo / "QBUGS.md").exists()
        and not (repo / "QCLAIMS.md").exists(),
        result.stdout + result.stderr,
    )
    state = read_json(repo / "QPROJECT.json")
    mapping = read_json(repo / ".git/qprotocol/names.json")
    paths = mapping.get("paths", {})
    check(
        "qhpc QPROJECT fields",
        state.get("protocol") == "QHPC-1"
        and state.get("project") == "project-hpc"
        and state.get("version") == "0.1.0"
        and state.get("version_file") == "QVERSION"
        and state.get("branch") == "main"
        and state.get("live_state") == "QHANDOFF.md"
        and state.get("agents") == "QAGENTS.md",
        json.dumps(state)[:300],
    )
    check(
        "qhpc mapping has base keys only",
        mapping.get("family") == "qhpc"
        and mapping.get("protocol") == "QHPC-1"
        and set(paths) == {"agents", "project", "version_file", "live_state", "contract", "state"}
        and paths.get("contract") == "QHPChandoff.md"
        and paths.get("agents") == "QAGENTS.md"
        and paths.get("state") == "QSTATE.md",
        json.dumps(paths)[:400],
    )
    agents_text = read_text(repo / "QAGENTS.md")
    handoff_text = read_text(repo / "QHANDOFF.md")
    check(
        "qhpc markers and contract pointer",
        "<!-- QHPC-1:agents -->" in agents_text
        and "QHPChandoff.md" in agents_text
        and "project-hpc" in agents_text
        and "<!-- QHPC-1:live_state -->" in handoff_text
        and "0.1.0" in handoff_text,
    )
    exclude = read_text(exclude_path)
    lines = set(line.strip() for line in exclude.splitlines())
    check(
        "qhpc exclude block has base patterns only",
        all(
            pattern in lines
            for pattern in (
                "/QAGENTS.md",
                "/QPROJECT.json",
                "/QVERSION",
                "/QHANDOFF.md",
                "/QHPChandoff.md",
                "/QSTATE.md",
            )
        )
        and "/QBUGS.md" not in lines
        and "/QMEASURE.json" not in lines,
    )
    status = qp(("status",), repo)
    check(
        "qhpc status reports family, protocol and no extensions",
        status.returncode == 0
        and "qhpc" in status.stdout
        and "QHPC-1" in status.stdout
        and "extensions: (none)" in status.stdout
        and "QHPChandoff.md: missing" in status.stdout,
        status.stdout,
    )
    check(
        "qhpc check and verify pass",
        qp(("check",), repo).returncode == 0 and qp(("verify",), repo).returncode == 0,
    )
    before = {
        name: (repo / name).read_bytes() for name in expected
    }
    mapping_bytes = (repo / ".git/qprotocol/names.json").read_bytes()
    exclude_bytes = exclude_path.read_bytes()
    again = qp(("init", "qhpc", "--name", "other-name"), repo)
    check(
        "second init qhpc is idempotent",
        again.returncode == 0
        and all((repo / name).read_bytes() == data for name, data in before.items())
        and (repo / ".git/qprotocol/names.json").read_bytes() == mapping_bytes
        and exclude_path.read_bytes() == exclude_bytes,
        again.stdout + again.stderr,
    )

    collision = make_repo("project-hpc-collision")
    write_file(collision / "QAGENTS.md", "# project agents\n")
    col = qp(("init", "qhpc"), collision)
    col_mapping = read_json(collision / ".git/qprotocol/names.json")
    check(
        "qhpc collision prepends Q and keeps foreign file",
        col.returncode == 0
        and read_text(collision / "QAGENTS.md") == "# project agents\n"
        and col_mapping.get("paths", {}).get("agents") == "QQAGENTS.md"
        and "<!-- QHPC-1:agents -->" in read_text(collision / "QQAGENTS.md")
        and qp(("verify",), collision).returncode == 0,
        col.stdout + col.stderr,
    )


def test_init_qmath():
    repo = make_repo("project-math")
    exclude_path = repo / ".git/info/exclude"
    exclude_before = read_text(exclude_path)
    dry = qp(("init", "qmath", "--dry-run"), repo)
    check(
        "init qmath --dry-run plans and writes nothing",
        dry.returncode == 0
        and "QAGENTS.md" in dry.stdout
        and "QCLAIMS.md" in dry.stdout
        and not (repo / "QAGENTS.md").exists()
        and not (repo / "QCLAIMS.md").exists()
        and not (repo / ".git/qprotocol").exists()
        and read_text(exclude_path) == exclude_before
        and git(("config", "--local", "--get", "core.hooksPath"), repo).returncode != 0,
        dry.stdout + dry.stderr,
    )
    result = qp(("init", "qmath"), repo)
    expected = (
        "QAGENTS.md",
        "QPROJECT.json",
        "QHANDOFF.md",
        "QVERSION",
        "QCLAIMS.md",
        "QNEGATIVES.md",
        "QPROBES.md",
    )
    check(
        "init qmath creates base, registries and no state/contract",
        result.returncode == 0
        and all((repo / name).is_file() for name in expected)
        and not (repo / "QSTATE.md").exists()
        and not (repo / "QMATHhandoff.md").exists()
        and not (repo / "QBUGS.md").exists()
        and not (repo / "QMEASURE.json").exists()
        and not (repo / "Qbench").exists(),
        result.stdout + result.stderr,
    )
    state = read_json(repo / "QPROJECT.json")
    mapping = read_json(repo / ".git/qprotocol/names.json")
    paths = mapping.get("paths", {})
    check(
        "qmath QPROJECT fields",
        state.get("protocol") == "QMath-1"
        and state.get("project") == "project-math"
        and state.get("version") == "0.1.0"
        and state.get("version_file") == "QVERSION"
        and state.get("live_state") == "QHANDOFF.md"
        and state.get("agents") == "QAGENTS.md",
        json.dumps(state)[:300],
    )
    check(
        "qmath mapping has base and registry keys",
        mapping.get("family") == "qmath"
        and mapping.get("protocol") == "QMath-1"
        and set(paths)
        == {
            "agents",
            "project",
            "version_file",
            "live_state",
            "contract",
            "state",
            "claims",
            "negatives",
            "probes",
        }
        and paths.get("contract") == "QMATHhandoff.md"
        and paths.get("claims") == "QCLAIMS.md"
        and paths.get("negatives") == "QNEGATIVES.md"
        and paths.get("probes") == "QPROBES.md",
        json.dumps(paths)[:400],
    )
    agents_text = read_text(repo / "QAGENTS.md")
    handoff_text = read_text(repo / "QHANDOFF.md")
    claims_text = read_text(repo / "QCLAIMS.md")
    negatives_text = read_text(repo / "QNEGATIVES.md")
    probes_text = read_text(repo / "QPROBES.md")
    check(
        "qmath markers and Q table headers",
        "<!-- QMath-1:agents -->" in agents_text
        and "QMATHhandoff.md" in agents_text
        and "<!-- QMath-1:live_state -->" in handoff_text
        and "0.1.0" in handoff_text
        and "<!-- QMath-1:claims -->" in claims_text
        and "| id | claim | status | date | source | notes |" in claims_text
        and "<!-- QMath-1:negatives -->" in negatives_text
        and "| id | what died | evidence | why it died | date |" in negatives_text
        and "<!-- QMath-1:probes -->" in probes_text
        and "| id | question | claim | gate | kill | budget | status | outcome |" in probes_text,
    )
    exclude = read_text(exclude_path)
    lines = set(line.strip() for line in exclude.splitlines())
    check(
        "qmath exclude block has registry patterns and no extension patterns",
        all(
            pattern in lines
            for pattern in (
                "/QAGENTS.md",
                "/QPROJECT.json",
                "/QVERSION",
                "/QHANDOFF.md",
                "/QMATHhandoff.md",
                "/QSTATE.md",
                "/QCLAIMS.md",
                "/QNEGATIVES.md",
                "/QPROBES.md",
            )
        )
        and "/QMEASURE.json" not in lines
        and "/QBUGS.md" not in lines
        and "/Qbench/" not in lines,
    )
    status = qp(("status",), repo)
    check(
        "qmath status reports family, protocol and no extensions",
        status.returncode == 0
        and "qmath" in status.stdout
        and "QMath-1" in status.stdout
        and "extensions: (none)" in status.stdout
        and "QMATHhandoff.md: missing" in status.stdout,
        status.stdout,
    )
    check(
        "qmath check and verify pass",
        qp(("check",), repo).returncode == 0 and qp(("verify",), repo).returncode == 0,
    )
    before = {name: (repo / name).read_bytes() for name in expected}
    mapping_bytes = (repo / ".git/qprotocol/names.json").read_bytes()
    again = qp(("init", "qmath"), repo)
    check(
        "second init qmath is idempotent",
        again.returncode == 0
        and all((repo / name).read_bytes() == data for name, data in before.items())
        and (repo / ".git/qprotocol/names.json").read_bytes() == mapping_bytes,
        again.stdout + again.stderr,
    )

    today = datetime.date.today().isoformat()
    write_file(
        repo / "QCLAIMS.md",
        "# QCLAIMS — project-math\n<!-- QMath-1:claims -->\n\n"
        "| id | claim | status | date | source | notes |\n"
        "|---|---|---|---|---|---|\n"
        "| C-01 | baseline claim | open | %s | — | |\n" % today,
    )
    write_file(
        repo / "QPROBES.md",
        "# QPROBES — project-math\n<!-- QMath-1:probes -->\n\n"
        "| id | question | claim | gate | kill | budget | status | outcome |\n"
        "|---|---|---|---|---|---|---|---|\n"
        "| P-01 | does it hold? | C-01 | gate: x | kill: y | budget: 1 run | planned | — |\n",
    )
    valid = qp(("check",), repo)
    check(
        "qmath passes valid open claim and planned probe fixture",
        valid.returncode == 0 and "memory consistent" in valid.stdout,
        valid.stdout + valid.stderr,
    )
    write_file(
        repo / "QCLAIMS.md",
        "# QCLAIMS — project-math\n<!-- QMath-1:claims -->\n\n"
        "| id | claim | status | date | source | notes |\n"
        "|---|---|---|---|---|---|\n"
        "| C-01 | baseline claim | invented | %s | — | |\n" % today,
    )
    invalid = qp(("check",), repo)
    check(
        "qmath fails invalid registry with exit 1",
        invalid.returncode == 1
        and "FAIL" in invalid.stdout
        and "QCLAIMS.md" in invalid.stdout,
        invalid.stdout + invalid.stderr,
    )
    write_file(
        repo / "QSTATE.md",
        "# QSTATE — project-math\n<!-- QMath-1:state -->\n\n"
        "| what | value | date | source | configuration |\n"
        "|---|---|---|---|---|\n"
        "| throughput | 42 ms | %s | cmd:run | cfg |\n" % today,
    )
    write_file(
        repo / "QCLAIMS.md",
        "# QCLAIMS — project-math\n<!-- QMath-1:claims -->\n\n"
        "| id | claim | status | date | source | notes |\n"
        "|---|---|---|---|---|---|\n"
        "| C-01 | measured claim | numerical-evidence | %s | P-01; QSTATE.md:6 | |\n"
        % today,
    )
    write_file(
        repo / "QPROBES.md",
        "# QPROBES — project-math\n<!-- QMath-1:probes -->\n\n"
        "| id | question | claim | gate | kill | budget | status | outcome |\n"
        "|---|---|---|---|---|---|---|---|\n"
        "| P-01 | does it hold? | C-01 | gate: x | kill: y | budget: 1 run | passed | QSTATE.md:6 |\n",
    )
    numeric = qp(("check",), repo)
    staged_numeric = qp(("check", "--staged"), repo)
    check(
        "qmath passes numerical-evidence and state pointer fixture",
        numeric.returncode == 0
        and staged_numeric.returncode == 0
        and "memory consistent" in numeric.stdout
        and "memory consistent" in staged_numeric.stdout,
        numeric.stdout + numeric.stderr + staged_numeric.stdout + staged_numeric.stderr,
    )
    write_file(
        repo / "QSTATE.md",
        "# QSTATE — project-math\n<!-- QMath-1:state -->\n\n"
        "| what | value | date | source | configuration |\n"
        "|---|---|---|---|---|\n"
        "| throughput | 42 ms | not-a-date | cmd:run | cfg |\n",
    )
    bad_state = qp(("check",), repo)
    check(
        "qmath fails invalid state pointer row with exit 1",
        bad_state.returncode == 1 and "FAIL" in bad_state.stdout,
        bad_state.stdout + bad_state.stderr,
    )


def test_init_tracked_version_families():
    for family, version, contract in (
        ("qhpc", "3.1.0", "QHPChandoff.md"),
        ("qmath", "3.2.0", "QMATHhandoff.md"),
    ):
        repo = make_repo("project-version-" + family)
        write_file(repo / "VERSION", version + "\n")
        git(("add", "VERSION"), repo)
        git(("commit", "-q", "-m", "version"), repo)
        result = qp(("init", family), repo)
        mapping = read_json(repo / ".git/qprotocol/names.json")
        state = read_json(repo / "QPROJECT.json")
        check(
            "tracked VERSION used by init %s" % family,
            result.returncode == 0
            and not (repo / "QVERSION").exists()
            and "version_file" not in mapping.get("paths", {})
            and mapping.get("external", {}).get("version_file") == "VERSION"
            and state.get("version") == version
            and state.get("version_file") == "VERSION"
            and version in read_text(repo / "QHANDOFF.md")
            and mapping.get("paths", {}).get("contract") == contract
            and qp(("verify",), repo).returncode == 0,
            result.stdout + result.stderr,
        )


# -------------------------------------------------------------------- extensions


def test_add_extensions():
    repo = make_repo("project-add")
    init_qdev(repo)
    exclude_path = repo / ".git/info/exclude"
    mapping_path = repo / ".git/qprotocol/names.json"
    exclude_before = read_text(exclude_path)
    mapping_before = read_text(mapping_path)
    dry = qp(("add", "qdebug", "--dry-run"), repo)
    check(
        "add qdebug --dry-run plans and writes nothing",
        dry.returncode == 0
        and "would create" in dry.stdout
        and "QBUGS.md" in dry.stdout
        and not (repo / "QBUGS.md").exists()
        and read_text(exclude_path) == exclude_before
        and read_text(mapping_path) == mapping_before
        and not (repo / ".git/qprotocol/layer/QBUGS.md").exists(),
        dry.stdout + dry.stderr,
    )
    added = qp(("add", "qdebug"), repo)
    bugs_text = read_text(repo / "QBUGS.md") if (repo / "QBUGS.md").is_file() else ""
    mapping = read_json(mapping_path)
    lines = set(line.strip() for line in read_text(exclude_path).splitlines())
    check(
        "add qdebug creates registry, mapping, exclude and mirror",
        added.returncode == 0
        and "<!-- QDebug-1 -->" in bugs_text
        and "| id | symptom | status | reproduction | evidence | regression | date |" in bugs_text
        and "project-add" in bugs_text
        and mapping.get("paths", {}).get("bugs") == "QBUGS.md"
        and "/QBUGS.md" in lines
        and (repo / ".git/qprotocol/layer/QBUGS.md").is_file()
        and not (repo / "QMEASURE.json").exists()
        and not (repo / "Qbench").exists(),
        added.stdout + added.stderr,
    )
    status = qp(("status",), repo)
    check(
        "status shows qdebug extension",
        status.returncode == 0
        and "extensions: qdebug" in status.stdout
        and "bugs=QBUGS.md" in status.stdout,
        status.stdout,
    )
    snapshot = {
        rel: (repo / rel).read_bytes()
        for rel in (
            "QBUGS.md",
            ".git/qprotocol/names.json",
            ".git/info/exclude",
            ".git/qprotocol/layer/QBUGS.md",
        )
    }
    again = qp(("add", "qdebug"), repo)
    check(
        "re-add qdebug is skipped and changes nothing",
        again.returncode == 0
        and "skipped" in again.stdout
        and all((repo / rel).read_bytes() == data for rel, data in snapshot.items()),
        again.stdout + again.stderr,
    )

    measure = qp(("add", "qmeasure"), repo)
    config = read_json(repo / "QMEASURE.json")
    mapping = read_json(mapping_path)
    lines = set(line.strip() for line in read_text(exclude_path).splitlines())
    check(
        "add qmeasure creates QMEASURE.json and no QSTATE.md",
        measure.returncode == 0
        and config.get("protocol") == "QMeasure-1"
        and config.get("configurations") == {}
        and config.get("commands") == {}
        and not (repo / "QSTATE.md").exists()
        and mapping.get("paths", {}).get("measure") == "QMEASURE.json"
        and "/QMEASURE.json" in lines
        and (repo / ".git/qprotocol/layer/QMEASURE.json").is_file(),
        measure.stdout + measure.stderr,
    )

    bench = qp(("add", "qbench"), repo)
    bench_decl = read_json(repo / "Qbench/qbench.json")
    mapping = read_json(mapping_path)
    lines = set(line.strip() for line in read_text(exclude_path).splitlines())
    check(
        "add qbench creates local Qbench dir and declaration, no docs/bench",
        bench.returncode == 0
        and (repo / "Qbench").is_dir()
        and bench_decl.get("protocol") == "QBench-1"
        and bench_decl.get("benchmarks") == []
        and not (repo / "docs/bench").exists()
        and mapping.get("paths", {}).get("bench_dir") == "Qbench"
        and mapping.get("paths", {}).get("bench") == "Qbench/qbench.json"
        and "/Qbench/" in lines
        and "/Qbench/qbench.json" in lines
        and (repo / ".git/qprotocol/layer/Qbench/qbench.json").is_file(),
        bench.stdout + bench.stderr,
    )
    status = qp(("status",), repo)
    check(
        "status shows all extensions and resolved names",
        status.returncode == 0
        and "extensions: qdebug, qmeasure, qbench" in status.stdout
        and "measure=QMEASURE.json" in status.stdout
        and "bench_dir=Qbench" in status.stdout
        and "bench=Qbench/qbench.json" in status.stdout,
        status.stdout,
    )
    checked = qp(("check",), repo)
    ordered = ["state consistent", "qdebug consistent", "qmeasure consistent", "qbench consistent"]
    positions = [checked.stdout.find(token) for token in ordered]
    check(
        "check runs core and extensions in stable order",
        checked.returncode == 0
        and all(position >= 0 for position in positions)
        and positions == sorted(positions),
        checked.stdout + checked.stderr,
    )
    check(
        "verify passes with all extensions",
        qp(("verify",), repo).returncode == 0,
    )
    init_again = init_qdev(repo)
    mapping_after = read_json(mapping_path)
    check(
        "init again keeps extension mapping and files",
        init_again.returncode == 0
        and all(key in mapping_after.get("paths", {}) for key in ("bugs", "measure", "bench_dir", "bench"))
        and read_text(repo / "QBUGS.md") == bugs_text
        and qp(("verify",), repo).returncode == 0,
        init_again.stdout + init_again.stderr,
    )

    foreign = make_repo("project-add-foreign")
    init_qdev(foreign)
    write_file(foreign / "QBUGS.md", "# project BUGS, not ours\n")
    refused = qp(("add", "qdebug"), foreign)
    foreign_mapping = read_json(foreign / ".git/qprotocol/names.json")
    foreign_exclude = read_text(foreign / ".git/info/exclude")
    check(
        "add qdebug prepends Q when destination is foreign",
        refused.returncode == 0
        and read_text(foreign / "QBUGS.md") == "# project BUGS, not ours\n"
        and read_text(foreign / "QQBUGS.md").startswith("# QBUGS")
        and foreign_mapping.get("paths", {}).get("bugs") == "QQBUGS.md"
        and "/QQBUGS.md" in foreign_exclude
        and "/QBUGS.md" not in foreign_exclude
        and (foreign / ".git/qprotocol/layer/QQBUGS.md").is_file()
        and qp(("verify",), foreign).returncode == 0,
        refused.stdout + refused.stderr,
    )

    mapped = make_repo("project-add-mapped-foreign")
    init_qdev(mapped)
    qp(("add", "qmeasure"), mapped)
    write_file(mapped / "QMEASURE.json", '{"protocol": "Other-1"}\n')
    mapped_refused = qp(("add", "qmeasure"), mapped)
    check(
        "add qmeasure refuses foreign replacement at mapped destination",
        mapped_refused.returncode == 2
        and read_text(mapped / "QMEASURE.json") == '{"protocol": "Other-1"}\n'
        and qp(("verify",), mapped).returncode == 1,
        mapped_refused.stdout + mapped_refused.stderr,
    )

    for extension in ("qdebug", "qmeasure", "qbench"):
        empty = make_repo("project-add-nocore-" + extension)
        no_core = qp(("add", extension), empty)
        check(
            "add %s without core exit 2 and writes nothing" % extension,
            no_core.returncode == 2
            and "no qp layer" in (no_core.stdout + no_core.stderr)
            and not (empty / "QBUGS.md").exists()
            and not (empty / "QMEASURE.json").exists()
            and not (empty / "Qbench").exists()
            and not (empty / ".git/qprotocol").exists(),
            no_core.stdout + no_core.stderr,
        )

    math_repo = make_repo("project-add-math")
    qp(("init", "qmath"), math_repo)
    refused_measure = qp(("add", "qmeasure"), math_repo)
    math_mapping = read_json(math_repo / ".git/qprotocol/names.json")
    check(
        "add qmeasure refused on qmath with out-of-scope message",
        refused_measure.returncode == 2
        and "requires a QDev-1 or QHPC-1 core; QMath-1 is out of scope"
        in (refused_measure.stdout + refused_measure.stderr)
        and not (math_repo / "QMEASURE.json").exists()
        and "measure" not in math_mapping.get("paths", {})
        and qp(("verify",), math_repo).returncode == 0,
        refused_measure.stdout + refused_measure.stderr,
    )
    for extension in ("qdebug", "qbench"):
        res = qp(("add", extension), math_repo)
        check(
            "add %s works on qmath" % extension,
            res.returncode == 0 and qp(("verify",), math_repo).returncode == 0,
            res.stdout + res.stderr,
        )
    math_status = qp(("status",), math_repo)
    check(
        "qmath status shows qdebug and qbench",
        math_status.returncode == 0
        and "extensions: qdebug, qbench" in math_status.stdout,
        math_status.stdout,
    )

    hpc_repo = make_repo("project-add-hpc")
    qp(("init", "qhpc"), hpc_repo)
    for extension in ("qdebug", "qmeasure", "qbench"):
        res = qp(("add", extension), hpc_repo)
        check(
            "add %s works on qhpc" % extension,
            res.returncode == 0 and qp(("verify",), hpc_repo).returncode == 0,
            res.stdout + res.stderr,
        )
    hpc_check = qp(("check",), hpc_repo)
    check(
        "qhpc check passes with all extensions",
        hpc_check.returncode == 0
        and "state consistent" in hpc_check.stdout
        and "qdebug consistent" in hpc_check.stdout
        and "qmeasure consistent" in hpc_check.stdout
        and "qbench consistent" in hpc_check.stdout,
        hpc_check.stdout + hpc_check.stderr,
    )


def test_qdebug_check():
    repo = make_repo("project-qdebug")
    init_qdev(repo)
    qp(("add", "qdebug"), repo)
    commit = commit_file(repo, "test_bug.py", "line one\nline two\n", "add bug fixture")
    if commit.returncode != 0:
        check("qdebug fixture commit", False, commit.stdout + commit.stderr)
        return
    today = datetime.date.today().isoformat()
    head = (
        "# QBUGS — project-qdebug\n<!-- QDebug-1 -->\n\n"
        "| id | symptom | status | reproduction | evidence | regression | date |\n"
        "|---|---|---|---|---|---|---|\n"
    )
    write_file(repo / "QBUGS.md", head + "| B-01 | crash | open | — | — | — | %s |\n" % today)
    opened = qp(("check",), repo)
    check(
        "qdebug accepts open row without pointers",
        opened.returncode == 0 and "qdebug consistent" in opened.stdout,
        opened.stdout + opened.stderr,
    )
    write_file(
        repo / "QBUGS.md",
        head + "| B-01 | crash | closed | cmd:run | test_bug.py:1 | — | %s |\n" % today,
    )
    closed = qp(("check",), repo)
    check(
        "qdebug closed without regression exits 1",
        closed.returncode == 1
        and "FAIL" in closed.stdout
        and "regression" in closed.stdout,
        closed.stdout + closed.stderr,
    )
    write_file(
        repo / "QBUGS.md",
        head + "| B-01 | crash | closed | cmd:run | test_bug.py:1 | test_bug.py:2 | %s |\n" % today,
    )
    fixed = qp(("check",), repo)
    staged_fixed = qp(("check", "--staged"), repo)
    check(
        "qdebug closed with resolving pointers passes",
        fixed.returncode == 0
        and staged_fixed.returncode == 0
        and "qdebug consistent" in staged_fixed.stdout,
        fixed.stdout + staged_fixed.stdout + staged_fixed.stderr,
    )
    write_file(
        repo / "QBUGS.md",
        head + "| B-01 | crash | closed | cmd:run | test_bug.py:1 | missing.py:1 | %s |\n" % today,
    )
    unresolved = qp(("check",), repo)
    check(
        "qdebug unresolved regression pointer exits 1",
        unresolved.returncode == 1 and "missing" in unresolved.stdout,
        unresolved.stdout + unresolved.stderr,
    )
    write_file(
        repo / "QBUGS.md",
        head.replace("<!-- QDebug-1 -->\n", "")
        + "| B-01 | crash | open | — | — | — | %s |\n" % today,
    )
    no_marker = qp(("check",), repo)
    check(
        "qdebug missing marker exits 2",
        no_marker.returncode == 2
        and "configuration error" in no_marker.stdout
        and "marker" in no_marker.stdout,
        no_marker.stdout + no_marker.stderr,
    )


def test_qmeasure_check():
    repo = make_repo("project-qmeasure")
    init_qdev(repo)
    qp(("add", "qmeasure"), repo)
    today = datetime.date.today().isoformat()
    write_file(
        repo / "QMEASURE.json",
        json.dumps(
            {
                "protocol": "QMeasure-1",
                "configurations": {"cfg": "Linux x64, Python 3.12, CPU only"},
                "commands": {"run": "python app.py"},
            },
            indent=2,
        )
        + "\n",
    )
    absent = qp(("check",), repo)
    check(
        "qmeasure passes with QSTATE.md absent",
        absent.returncode == 0
        and "QSTATE.md is absent" in absent.stdout,
        absent.stdout + absent.stderr,
    )
    head = (
        "# QSTATE — project-qmeasure\n<!-- QDev-1:state -->\n\n"
        "| what | value | date | source | configuration |\n"
        "|---|---|---|---|---|\n"
    )
    write_file(
        repo / "QSTATE.md",
        head + "| latency | 12 ms | not-a-date | cmd:run | cfg |\n",
    )
    bad_row = qp(("check",), repo)
    check(
        "qmeasure invalid row/date exits 1",
        bad_row.returncode == 1
        and "FAIL" in bad_row.stdout
        and "date" in bad_row.stdout,
        bad_row.stdout + bad_row.stderr,
    )
    write_file(
        repo / "QSTATE.md",
        head + "| latency | 12 ms | %s | cmd:run | unknown-cfg |\n" % today,
    )
    unknown_cfg = qp(("check",), repo)
    check(
        "qmeasure unknown configuration exits 2",
        unknown_cfg.returncode == 2 and "configuration" in unknown_cfg.stdout,
        unknown_cfg.stdout + unknown_cfg.stderr,
    )
    write_file(
        repo / "QSTATE.md",
        head + "| latency | 12 ms | %s | cmd:nope | cfg |\n" % today,
    )
    unknown_cmd = qp(("check",), repo)
    check(
        "qmeasure undeclared command exits 2",
        unknown_cmd.returncode == 2 and "command" in unknown_cmd.stdout,
        unknown_cmd.stdout + unknown_cmd.stderr,
    )
    write_file(
        repo / "QSTATE.md",
        head + "| latency | 12 ms | %s | reports/none.txt | cfg |\n" % today,
    )
    malformed = qp(("check",), repo)
    check(
        "qmeasure malformed source exits 1",
        malformed.returncode == 1 and "FAIL" in malformed.stdout,
        malformed.stdout + malformed.stderr,
    )
    write_file(
        repo / "QSTATE.md",
        head + "| latency | 12 ms | %s | cmd:run | cfg |\n" % today,
    )
    valid_cmd = qp(("check",), repo)
    check(
        "qmeasure valid command row passes",
        valid_cmd.returncode == 0 and "qmeasure consistent" in valid_cmd.stdout,
        valid_cmd.stdout + valid_cmd.stderr,
    )
    artifact_bytes = b"x=1\n"
    write_file(repo / "artifact.txt", artifact_bytes)
    digest = hashlib.sha256(artifact_bytes).hexdigest()
    write_file(
        repo / "QSTATE.md",
        head
        + "| throughput | 42 ops | %s | artifact.txt#sha256=%s | cfg |\n"
        % (today, digest),
    )
    working = qp(("check",), repo)
    staged_missing = qp(("check", "--staged"), repo)
    check(
        "qmeasure working tree validates artifact hash",
        working.returncode == 0 and "qmeasure consistent" in working.stdout,
        working.stdout + working.stderr,
    )
    check(
        "qmeasure --staged reads artifact from index and fails when unstaged",
        staged_missing.returncode == 1
        and "index" in staged_missing.stdout,
        staged_missing.stdout + staged_missing.stderr,
    )
    git(("add", "artifact.txt"), repo)
    staged_ok = qp(("check", "--staged"), repo)
    check(
        "qmeasure --staged passes once artifact is staged",
        staged_ok.returncode == 0 and "qmeasure consistent" in staged_ok.stdout,
        staged_ok.stdout + staged_ok.stderr,
    )
    write_file(repo / "artifact.txt", "x=2\n")
    drift_working = qp(("check",), repo)
    drift_staged = qp(("check", "--staged"), repo)
    check(
        "qmeasure detects unstaged artifact hash drift only on working tree",
        drift_working.returncode == 1
        and drift_staged.returncode == 0
        and "sha256 differs" in drift_working.stdout,
        drift_working.stdout + drift_staged.stdout,
    )
    git(("add", "artifact.txt"), repo)
    drift_staged_bad = qp(("check", "--staged"), repo)
    check(
        "qmeasure detects staged artifact hash drift",
        drift_staged_bad.returncode == 1
        and "sha256 differs" in drift_staged_bad.stdout,
        drift_staged_bad.stdout + drift_staged_bad.stderr,
    )


def test_qbench_check():
    repo = make_repo("project-qbench")
    init_qdev(repo)
    qp(("add", "qbench"), repo)
    sha = "a" * 64
    env = "linux/py312"

    def write_bench(
        baseline_value=10.5,
        candidate_value=11.5,
        delta=1.0,
        verdict="pass",
        comparison_env=None,
    ):
        declaration = {
            "protocol": "QBench-1",
            "benchmarks": [
                {
                    "id": "bench1",
                    "input_sha256": sha,
                    "schema": "1",
                    "units": "ms",
                    "environment": env,
                    "metric": "p50",
                    "direction": "lower",
                    "threshold": 12.0,
                    "baseline": "Qbench/bench1/baseline.json",
                    "candidate": "Qbench/bench1/candidate.json",
                    "comparison": "Qbench/bench1/comparison.json",
                }
            ],
        }
        baseline = {
            "protocol": "QBench-1",
            "benchmark": "bench1",
            "input_sha256": sha,
            "schema": "1",
            "units": "ms",
            "environment": env,
            "metric": "p50",
            "value": baseline_value,
        }
        candidate = dict(baseline)
        candidate["value"] = candidate_value
        comparison = {
            "protocol": "QBench-1",
            "benchmark": "bench1",
            "baseline": "Qbench/bench1/baseline.json",
            "candidate": "Qbench/bench1/candidate.json",
            "input_sha256": sha,
            "schema": "1",
            "units": "ms",
            "environment": comparison_env or env,
            "metric": "p50",
            "baseline_value": baseline_value,
            "candidate_value": candidate_value,
            "delta": delta,
            "threshold": 12.0,
            "direction": "lower",
            "verdict": verdict,
        }
        write_file(repo / "Qbench/qbench.json", json.dumps(declaration, indent=2) + "\n")
        write_file(repo / "Qbench/bench1/baseline.json", json.dumps(baseline, indent=2) + "\n")
        write_file(repo / "Qbench/bench1/candidate.json", json.dumps(candidate, indent=2) + "\n")
        write_file(repo / "Qbench/bench1/comparison.json", json.dumps(comparison, indent=2) + "\n")

    write_bench()
    valid = qp(("check",), repo)
    staged_valid = qp(("check", "--staged"), repo)
    check(
        "qbench accepts coherent local declaration and reports",
        valid.returncode == 0
        and staged_valid.returncode == 0
        and "qbench consistent" in valid.stdout,
        valid.stdout + valid.stderr,
    )
    write_bench(verdict="regression")
    stale = qp(("check",), repo)
    check(
        "qbench stale comparison verdict exits 1",
        stale.returncode == 1 and "FAIL" in stale.stdout and "verdict" in stale.stdout,
        stale.stdout + stale.stderr,
    )
    write_bench(baseline_value=10.5, candidate_value=13.0, delta=2.5, verdict="regression")
    regression = qp(("check",), repo)
    check(
        "qbench threshold regression exits 1",
        regression.returncode == 1
        and "FAIL" in regression.stdout
        and "regression" in regression.stdout,
        regression.stdout + regression.stderr,
    )
    write_bench(comparison_env="other-env")
    mismatch = qp(("check",), repo)
    check(
        "qbench identity mismatch exits 2",
        mismatch.returncode == 2
        and "unsupported" in mismatch.stdout
        and "environment" in mismatch.stdout,
        mismatch.stdout + mismatch.stderr,
    )
    write_bench()
    (repo / "Qbench/bench1/baseline.json").unlink()
    missing = qp(("check",), repo)
    check(
        "qbench missing local report exits 2",
        missing.returncode == 2 and "missing" in missing.stdout,
        missing.stdout + missing.stderr,
    )


def test_extension_lifecycle():
    repo = make_repo("project-ext-life")
    init_qdev(repo)
    for extension in ("qdebug", "qmeasure", "qbench"):
        qp(("add", extension), repo)
    base = commit_file(repo, "README.md", "# demo\n", "base")
    if base.returncode != 0:
        check("extension lifecycle base commit", False, base.stdout + base.stderr)
        return
    check("extension lifecycle verify baseline", qp(("verify",), repo).returncode == 0)
    bugs_before = (repo / "QBUGS.md").read_bytes()
    (repo / "QBUGS.md").unlink()
    missing_file = qp(("verify",), repo)
    check(
        "verify fails when extension file is missing",
        missing_file.returncode == 1
        and "missing layer file" in missing_file.stdout
        and "QBUGS.md" in missing_file.stdout,
        missing_file.stdout + missing_file.stderr,
    )
    restored = qp(("restore",), repo)
    check(
        "restore brings back missing extension file",
        restored.returncode == 0
        and (repo / "QBUGS.md").is_file()
        and (repo / "QBUGS.md").read_bytes() == bugs_before
        and qp(("verify",), repo).returncode == 0,
        restored.stdout + restored.stderr,
    )
    git(("add", "-f", "QBUGS.md"), repo)
    leak_file = qp(("check", "--staged"), repo)
    check(
        "leak guard covers extension file",
        leak_file.returncode == 1
        and "layer path tracked" in leak_file.stdout
        and "QBUGS.md" in leak_file.stdout,
        leak_file.stdout + leak_file.stderr,
    )
    write_file(repo / "Qbench/bench1/baseline.json", '{"protocol": "QBench-1"}\n')
    git(("add", "-f", "Qbench/bench1/baseline.json"), repo)
    leak_dir = qp(("check", "--staged"), repo)
    check(
        "leak guard covers files under Qbench directory",
        leak_dir.returncode == 1
        and "Qbench/bench1/baseline.json" in leak_dir.stdout,
        leak_dir.stdout + leak_dir.stderr,
    )
    git(("rm", "--cached", "-q", "QBUGS.md", "Qbench/bench1/baseline.json"), repo)
    clean_check = qp(("check", "--staged"), repo)
    clean_verify = qp(("verify",), repo)
    check(
        "extension leak guard recovers after unstaging",
        clean_check.returncode == 0 and clean_verify.returncode == 0,
        clean_check.stdout + clean_verify.stdout,
    )
    write_file(repo / "Qbench/bench1/candidate.json", '{"protocol": "QBench-1"}\n')
    write_file(repo / "Qbench/bench1/comparison.json", '{"protocol": "QBench-1"}\n')
    check("verify mirrors extension files", qp(("verify",), repo).returncode == 0)
    cleaned = git(("clean", "-fdx"), repo)
    check(
        "git clean removes extension layer files",
        cleaned.returncode == 0
        and not (repo / "QBUGS.md").exists()
        and not (repo / "QMEASURE.json").exists()
        and not (repo / "Qbench").exists(),
        cleaned.stdout + cleaned.stderr,
    )
    restored_all = qp(("restore",), repo)
    expected_restored = (
        "QBUGS.md",
        "QMEASURE.json",
        "Qbench/qbench.json",
        "Qbench/bench1/baseline.json",
        "Qbench/bench1/candidate.json",
        "Qbench/bench1/comparison.json",
    )
    check(
        "restore recovers all extension files and Qbench reports",
        restored_all.returncode == 0
        and all((repo / rel).is_file() for rel in expected_restored)
        and qp(("verify",), repo).returncode == 0
        and qp(("check",), repo).returncode == 0,
        restored_all.stdout + restored_all.stderr,
    )
    status = qp(("status",), repo)
    check(
        "status lists installed extensions",
        status.returncode == 0
        and "extensions: qdebug, qmeasure, qbench" in status.stdout
        and "bugs=QBUGS.md" in status.stdout
        and "measure=QMEASURE.json" in status.stdout
        and "bench_dir=Qbench" in status.stdout,
        status.stdout,
    )
    uninstalled = qp(("uninstall", "--force"), repo)
    exclude_after = read_text(repo / ".git/info/exclude")
    check(
        "uninstall removes extension files, reports, dir and exclude patterns",
        uninstalled.returncode == 0
        and not (repo / "QBUGS.md").exists()
        and not (repo / "QMEASURE.json").exists()
        and not (repo / "Qbench").exists()
        and all(
            pattern not in exclude_after
            for pattern in (
                "/QBUGS.md",
                "/QMEASURE.json",
                "/Qbench/",
                "/Qbench/qbench.json",
            )
        )
        and not (repo / ".git/qprotocol").exists()
        and (repo / "README.md").is_file()
        and qp(("verify",), repo).returncode == 2,
        uninstalled.stdout + uninstalled.stderr,
    )

    partial = make_repo("project-qbench-partial")
    init_qdev(partial)
    qp(("add", "qbench"), partial)
    write_file(partial / "Qbench/notes.txt", "project note\n")
    write_file(partial / "Qbench/bench1/baseline.json", '{"protocol": "QBench-1"}\n')
    partial_un = qp(("uninstall", "--force"), partial)
    check(
        "uninstall removes only QBench-owned files inside Qbench",
        partial_un.returncode == 0
        and not (partial / "Qbench/qbench.json").exists()
        and not (partial / "Qbench/bench1/baseline.json").exists()
        and not (partial / "Qbench/bench1").exists()
        and (partial / "Qbench/notes.txt").is_file()
        and read_text(partial / "Qbench/notes.txt") == "project note\n",
        partial_un.stdout + partial_un.stderr,
    )


def test_worktree_extensions():
    repo = make_repo("project-wt-ext")
    init_qdev(repo)
    qp(("add", "qdebug"), repo)
    qp(("add", "qbench"), repo)
    base = commit_file(repo, "base.txt", "base\n", "base")
    if base.returncode != 0:
        check("worktree extensions base commit", False, base.stdout + base.stderr)
        return
    linked = BASE / "project-wt-ext-linked"
    added = git(("worktree", "add", "-q", "-b", "wt-ext-branch", str(linked)), repo)
    check("worktree extensions add worktree", added.returncode == 0, added.stderr)
    if added.returncode != 0:
        return
    check("linked worktree starts absent", qp(("verify",), linked).returncode == 2)
    linked_init = qp(("init", "qdev"), linked)
    linked_debug = qp(("add", "qdebug"), linked)
    linked_measure = qp(("add", "qmeasure"), linked)
    check(
        "linked worktree initializes its own extensions",
        linked_init.returncode == 0
        and linked_debug.returncode == 0
        and linked_measure.returncode == 0
        and (linked / "QBUGS.md").is_file()
        and (linked / "QMEASURE.json").is_file()
        and not (linked / "Qbench").exists(),
        linked_init.stdout + linked_debug.stdout + linked_measure.stderr,
    )
    linked_status = qp(("status",), linked)
    check(
        "linked status shows only its extensions",
        linked_status.returncode == 0
        and "extensions: qdebug, qmeasure" in linked_status.stdout,
        linked_status.stdout,
    )
    check(
        "both worktrees verify with different extensions",
        qp(("verify",), linked).returncode == 0
        and qp(("verify",), repo).returncode == 0,
    )
    un_linked = qp(("uninstall", "--force"), linked)
    exclude_after = read_text(repo / ".git/info/exclude")
    main_status = qp(("status",), repo)
    check(
        "uninstall linked extensions keeps shared patterns used by main",
        un_linked.returncode == 0
        and not (linked / "QBUGS.md").exists()
        and not (linked / "QMEASURE.json").exists()
        and (repo / "QBUGS.md").is_file()
        and (repo / "Qbench").is_dir()
        and "/QBUGS.md" in exclude_after
        and "/Qbench/" in exclude_after
        and "/QMEASURE.json" not in exclude_after
        and qp(("verify",), repo).returncode == 0
        and qp(("verify",), linked).returncode == 2
        and "extensions: qdebug, qbench" in main_status.stdout,
        un_linked.stdout + un_linked.stderr + main_status.stdout,
    )
    un_main = qp(("uninstall", "--force"), repo)
    exclude_end = read_text(repo / ".git/info/exclude")
    check(
        "uninstall last worktree removes shared extension exclude and hooks",
        un_main.returncode == 0
        and not (repo / "QBUGS.md").exists()
        and not (repo / "Qbench").exists()
        and not (repo / ".git/qprotocol").exists()
        and EXCLUDE_BEGIN not in exclude_end
        and qp(("verify",), repo).returncode == 2,
        un_main.stdout + un_main.stderr,
    )


# ------------------------------------------------------------------ criteria/prove


def test_criteria_and_prove():
    repo = make_repo("project-prove")
    init_qdev(repo)
    base = commit_file(repo, "base.txt", "base\n", "base")
    if base.returncode != 0:
        check("prove base commit", False, combined(base))
        return
    write_file(repo / "src/app.py", "x=1\n")
    git(("add", "src/app.py"), repo)
    proofs_path = repo / ".git/qprotocol/proofs.json"

    no_layer = make_repo("project-prove-nolayer")
    check(
        "prove without layer exits 2",
        qp(("prove",), no_layer).returncode == 2
        and qp(("prove", "--", PY, "-c", "pass"), no_layer).returncode == 2,
    )

    no_block = qp(("prove",), repo)
    warn = qp(("check", "--staged"), repo)
    check(
        "prove without criteria block exits 2 and writes nothing",
        no_block.returncode == 2 and not proofs_path.exists(),
        combined(no_block),
    )
    check(
        "check --staged without block keeps v0.1 behavior and warns",
        warn.returncode == 0
        and "WARN no criteria declared" in warn.stdout
        and "state consistent" in warn.stdout,
        combined(warn),
    )

    write_file(repo / "QDEVhandoff.md", "# Contract\nNo block here.\n")
    write_file(repo / "dirty.txt", "one\n")
    git(("add", "dirty.txt"), repo)
    write_file(repo / "dirty.txt", "two\n")
    dirty_no_block = qp(("prove",), repo)
    check(
        "prove without block exits 2 before the dirty-worktree refusal",
        dirty_no_block.returncode == 2
        and "no qp-criteria block" in combined(dirty_no_block)
        and "refused" not in combined(dirty_no_block)
        and not proofs_path.exists(),
        combined(dirty_no_block),
    )
    git(("rm", "-q", "-f", "dirty.txt"), repo)

    write_criteria_contract(
        repo,
        {"version": 1, "criteria": [{"id": "unit", "cmd": [PY, "-c", "pass"]}]},
    )
    bad_cases = [
        ("broken JSON", "{ broken"),
        ("id trailing newline", {"version": 1, "criteria": [{"id": "unit\n", "cmd": [PY]}]}),
        ("cmd NUL", {"version": 1, "criteria": [{"id": "unit", "cmd": [PY, "a\x00b"]}]}),
        ("wrong version", {"version": 2, "criteria": [{"id": "unit", "cmd": [PY]}]}),
        ("missing version", {"criteria": [{"id": "unit", "cmd": [PY]}]}),
        ("missing criteria", {"version": 1}),
        ("criteria not list", {"version": 1, "criteria": {"id": "unit"}}),
        ("empty criteria list", {"version": 1, "criteria": []}),
        ("cmd not list", {"version": 1, "criteria": [{"id": "unit", "cmd": "true"}]}),
        ("cmd entry not string", {"version": 1, "criteria": [{"id": "unit", "cmd": [1]}]}),
        ("empty cmd", {"version": 1, "criteria": [{"id": "unit", "cmd": []}]}),
        ("empty cmd0", {"version": 1, "criteria": [{"id": "unit", "cmd": ["", "x"]}]}),
        (
            "duplicate id",
            {
                "version": 1,
                "criteria": [
                    {"id": "unit", "cmd": [PY]},
                    {"id": "unit", "cmd": [PY]},
                ],
            },
        ),
        ("bad id", {"version": 1, "criteria": [{"id": "Unit", "cmd": [PY]}]}),
        ("timeout zero", {"version": 1, "criteria": [{"id": "unit", "cmd": [PY], "timeout_s": 0}]}),
        ("timeout big", {"version": 1, "criteria": [{"id": "unit", "cmd": [PY], "timeout_s": 3601}]}),
        ("timeout bool", {"version": 1, "criteria": [{"id": "unit", "cmd": [PY], "timeout_s": True}]}),
        (
            "unknown root key",
            {"version": 1, "extra": 1, "criteria": [{"id": "unit", "cmd": [PY]}]},
        ),
        (
            "unknown criterion key",
            {
                "version": 1,
                "criteria": [{"id": "unit", "cmd": [PY], "shell": True}],
            },
        ),
        (
            "root not object",
            "[]",
        ),
        (
            "scope wrong type",
            {"version": 1, "scope": "src/", "criteria": [{"id": "unit", "cmd": [PY]}]},
        ),
        (
            "scope class",
            {"version": 1, "scope": ["src/[ab].py"], "criteria": [{"id": "unit", "cmd": [PY]}]},
        ),
        (
            "scope negation",
            {"version": 1, "scope": ["!src/"], "criteria": [{"id": "unit", "cmd": [PY]}]},
        ),
        (
            "scope parent dir",
            {"version": 1, "scope": ["src/../x"], "criteria": [{"id": "unit", "cmd": [PY]}]},
        ),
        (
            "scope absolute",
            {"version": 1, "scope": ["/src/"], "criteria": [{"id": "unit", "cmd": [PY]}]},
        ),
    ]
    bad_ok = True
    bad_detail = []
    for label, block in bad_cases:
        write_criteria_contract(repo, block)
        proved = qp(("prove",), repo)
        gated = qp(("check", "--staged"), repo)
        combined_out = combined(proved) + combined(gated)
        if (
            proved.returncode != 2
            or gated.returncode != 2
            or "Traceback" in combined_out
        ):
            bad_ok = False
            bad_detail.append(
                "%s: prove=%s check=%s" % (label, proved.returncode, gated.returncode)
            )
    check(
        "invalid criteria blocks exit 2 in prove and check --staged",
        bad_ok and not proofs_path.exists(),
        "; ".join(bad_detail),
    )

    write_criteria_contract(repo, {"version": 1, "criteria": []})
    empty_criteria = qp(("prove",), repo)
    check(
        "empty criteria list exits 2 with a configuration message",
        empty_criteria.returncode == 2
        and "criteria" in combined(empty_criteria).lower()
        and "at least one" in combined(empty_criteria)
        and not proofs_path.exists(),
        combined(empty_criteria),
    )

    write_file(
        repo / "QDEVhandoff.md",
        "# Contract\n\n```qp-criteria\n"
        '{"version":1,"criteria":[{"id":"a","cmd":["x"]}]}\n'
        "```\n\n```qp-criteria\n"
        '{"version":1,"criteria":[{"id":"b","cmd":["y"]}]}\n'
        "```\n",
    )
    duplicate = qp(("prove",), repo)
    check(
        "duplicate qp-criteria blocks exit 2",
        duplicate.returncode == 2 and "duplicate" in combined(duplicate),
        combined(duplicate),
    )
    write_file(
        repo / "QDEVhandoff.md",
        "# Contract\n\n```qp-criteria\n{\"version\": 1, \"criteria\": []\n",
    )
    unterminated = qp(("prove",), repo)
    check(
        "unterminated qp-criteria fence exits 2",
        unterminated.returncode == 2 and "unterminated" in combined(unterminated),
        combined(unterminated),
    )

    red_block = {
        "version": 1,
        "scope": ["src/"],
        "criteria": [
            {"id": "good", "cmd": [PY, "-c", "print('good')"]},
            {"id": "bad", "cmd": [PY, "-c", "import sys; sys.exit(3)"]},
            {
                "id": "slow",
                "cmd": [PY, "-c", "import time; time.sleep(5)"],
                "timeout_s": 1,
            },
            {"id": "missing", "cmd": ["qp-no-such-cmd-xyz"]},
        ],
    }
    write_criteria_contract(repo, red_block)
    red = qp(("prove",), repo)
    data = read_json(proofs_path)
    records = data.get("records", []) if isinstance(data, dict) else []
    record = records[-1] if records else {}
    runs = {}
    for run in record.get("runs", []):
        if isinstance(run, dict):
            runs[run.get("id")] = run
    expected_hash = hashlib.sha256(
        json.dumps(red_block, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    tree = git(("write-tree",), repo).stdout.strip()
    expected_state = hashlib.sha256(
        (expected_hash + "\n" + tree).encode("utf-8")
    ).hexdigest()
    check(
        "qp prove records red, timeout and missing runs and exits 1",
        red.returncode == 1
        and len(records) == 1
        and record.get("state") == expected_state
        and record.get("criteria_hash") == expected_hash
        and record.get("index_tree") == tree
        and record.get("satisfies") is True
        and [r.get("id") for r in record.get("runs", [])] == [
            "good",
            "bad",
            "slow",
            "missing",
        ]
        and runs.get("good", {}).get("exit") == 0
        and runs.get("bad", {}).get("exit") == 3
        and runs.get("slow", {}).get("exit") is None
        and runs.get("slow", {}).get("timeout") is True
        and runs.get("missing", {}).get("exit") == 127
        and "qp-no-such-cmd-xyz" in combined(red)
        and all(
            len(r.get("output_sha256", "")) == 64
            for r in record.get("runs", [])
        )
        and all(isinstance(r.get("argv"), list) for r in record.get("runs", [])),
        combined(red)[:600],
    )
    red_gate = qp(("check", "--staged"), repo)
    check(
        "gate reports recorded red and timeout criteria",
        red_gate.returncode == 1
        and "FAIL criterion bad: recorded exit 3" in red_gate.stdout
        and "FAIL criterion slow: timed out" in red_gate.stdout
        and "FAIL criterion missing: recorded exit 127" in red_gate.stdout
        and "OK criterion good: exit 0" in red_gate.stdout,
        red_gate.stdout + red_gate.stderr,
    )

    green_block = {
        "version": 1,
        "scope": ["src/"],
        "criteria": [
            {"id": "unit", "cmd": [PY, "-c", "print('unit ok')"]},
            {"id": "lint", "cmd": [PY, "-c", "print('lint ok')"], "timeout_s": 30},
        ],
    }
    write_criteria_contract(repo, green_block)
    index_before = git(("ls-files", "-s"), repo).stdout
    status_before = git(
        ("status", "--porcelain=v1", "-z", "--untracked-files=all"), repo
    ).stdout
    head_before = git(("rev-parse", "HEAD"), repo).stdout
    tracked_before = {
        rel: read_text(repo / rel) for rel in ("base.txt", "src/app.py")
    }
    green = qp(("prove",), repo)
    data = read_json(proofs_path)
    record = data.get("records", [{}])[-1]
    check(
        "qp prove all green exits 0 and records both runs",
        green.returncode == 0
        and len(data.get("records", [])) == 2
        and len(record.get("runs", [])) == 2
        and all(r.get("exit") == 0 for r in record.get("runs", [])),
        combined(green),
    )
    tracked_after = {
        rel: read_text(repo / rel) for rel in ("base.txt", "src/app.py")
    }
    check(
        "qp prove leaves the index and tracked files untouched",
        git(("ls-files", "-s"), repo).stdout == index_before
        and git(
            ("status", "--porcelain=v1", "-z", "--untracked-files=all"), repo
        ).stdout
        == status_before
        and git(("rev-parse", "HEAD"), repo).stdout == head_before
        and tracked_after == tracked_before,
        combined(green),
    )
    check(
        "proofs.json write is atomic and leaves no temp files",
        not list((repo / ".git/qprotocol").glob("*.tmp*")),
    )

    adhoc = qp(("prove", "--", PY, "-c", "print('adhoc')"), repo)
    data = read_json(proofs_path)
    arecord = data.get("records", [{}])[-1]
    check(
        "qp prove -- records an informative ad-hoc run",
        adhoc.returncode == 0
        and arecord.get("id") == "adhoc"
        and arecord.get("satisfies") is False
        and arecord.get("runs", [{}])[0].get("exit") == 0
        and arecord.get("runs", [{}])[0].get("argv") == [PY, "-c", "print('adhoc')"],
        combined(adhoc),
    )
    write_file(repo / "src/app.py", "x=2\n")
    git(("add", "src/app.py"), repo)
    adhoc2 = qp(("prove", "--", PY, "-c", "print('adhoc2')"), repo)
    after_adhoc = qp(("check", "--staged"), repo)
    check(
        "ad-hoc proof never satisfies a declared criterion",
        adhoc2.returncode == 0
        and after_adhoc.returncode == 1
        and "FAIL no fresh proof for criterion unit" in after_adhoc.stdout
        and "stale proof: index tree changed" in after_adhoc.stdout,
        after_adhoc.stdout + after_adhoc.stderr,
    )
    adhoc_fail = qp(("prove", "--", PY, "-c", "import sys; sys.exit(4)"), repo)
    adhoc_missing = qp(("prove", "--", "qp-no-such-cmd-xyz"), repo)
    empty_adhoc = qp(("prove", "--"), repo)
    missing_dash = qp(("prove", "echo", "hi"), repo)
    data = read_json(proofs_path)
    tail_records = data.get("records", [])[-2:]
    tail_runs = [r["runs"][0] for r in tail_records]
    check(
        "ad-hoc failures exit 1, missing command records 127, empty cmd exits 2",
        adhoc_fail.returncode == 1
        and adhoc_missing.returncode == 1
        and tail_records[0].get("id") == "adhoc"
        and tail_runs[0].get("exit") == 4
        and tail_runs[1].get("exit") == 127
        and empty_adhoc.returncode == 2
        and missing_dash.returncode == 2,
        combined(adhoc_fail) + combined(empty_adhoc) + combined(missing_dash),
    )

    data = read_json(proofs_path)
    data["records"] = [
        {"id": "old%d" % number, "satisfies": False} for number in range(25)
    ]
    write_file(proofs_path, json.dumps(data, indent=2) + "\n")
    capped = qp(("prove", "--", PY, "-c", "pass"), repo)
    data = read_json(proofs_path)
    kept = data.get("records", [])
    check(
        "proofs.json keeps the last 20 records",
        capped.returncode == 0
        and len(kept) == 20
        and kept[-1].get("id") == "adhoc"
        and kept[-2].get("id") == "old24"
        and kept[0].get("id") == "old6",
        combined(capped),
    )


# ----------------------------------------------------------------------- scope


def test_prove_parser_edges():
    added_path = False
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
        added_path = True
    try:
        from qp import prove as qp_prove
    except Exception as exc:
        check("parser edge probes import qp.prove", False, str(exc))
        return
    finally:
        if added_path:
            try:
                sys.path.remove(str(REPO))
            except ValueError:
                pass

    def parse_code(text):
        try:
            qp_prove.parse_criteria_text(text)
            return 0
        except qp_prove.ProveError as exc:
            return exc.code

    def argv_code(argv):
        try:
            qp_prove.validate_argv(argv, "probe")
            return 0
        except qp_prove.ProveError as exc:
            return exc.code

    exact = qp_prove.compile_scope_pattern("src/a.py")
    prefix = qp_prove.compile_scope_pattern("src/")
    newline_block = "```qp-criteria\n{\"version\":1,\"criteria\":[{\"id\":\"unit\\n\",\"cmd\":[\"x\"]}]}\n```\n"
    nul_block = "```qp-criteria\n{\"version\":1,\"criteria\":[{\"id\":\"unit\",\"cmd\":[\"x\",\"a\\u0000b\"]}]}\n```\n"
    check(
        "criteria id rejects a trailing newline",
        qp_prove.ID_RE.fullmatch("unit") is not None
        and qp_prove.ID_RE.fullmatch("unit\n") is None
        and parse_code(newline_block) == 2,
        "fullmatch=%r" % (qp_prove.ID_RE.fullmatch("unit\n"),),
    )
    check(
        "scope anchors reject a trailing newline on exact paths",
        exact.match("src/a.py") is not None
        and exact.match("src/a.py\n") is None
        and prefix.match("src/a\n") is not None,
    )
    check(
        "cmd with a NUL byte is a configuration error without execution",
        parse_code(nul_block) == 2
        and argv_code([PY, "a\x00b"]) == 2
        and argv_code([]) == 2
        and argv_code([""]) == 2,
    )


def test_scope_rules_and_gate():
    repo = make_repo("project-scope")
    init_qdev(repo)
    write_file(repo / "src/old.py", "old\n")
    write_file(repo / "tests/test_a.py", "t\n")
    write_file(repo / "keep.txt", "k\n")
    git(("add", "src/old.py", "tests/test_a.py", "keep.txt"), repo)
    base = git(("commit", "-q", "-m", "base"), repo)
    if base.returncode != 0:
        check("scope base commit", False, combined(base))
        return

    def reset():
        git(("reset", "-q", "--hard", "HEAD"), repo)
        git(("clean", "-q", "-fd"), repo)

    def contract(scope):
        block = {
            "version": 1,
            "criteria": [{"id": "unit", "cmd": [PY, "-c", "pass"]}],
        }
        if scope is not None:
            block["scope"] = scope
        write_criteria_contract(repo, block)

    def scope_case(name, scope, rel, inside):
        reset()
        contract(scope)
        write_file(repo / rel, "x\n")
        git(("add", rel), repo)
        proved = qp(("prove",), repo)
        gated = qp(("check", "--staged"), repo)
        if inside:
            ok = (
                proved.returncode == 0
                and gated.returncode == 0
                and "OK scope" in gated.stdout
                and "FAIL out of scope" not in gated.stdout
            )
        else:
            ok = (
                proved.returncode == 0
                and gated.returncode == 1
                and ("FAIL out of scope %s" % rel) in gated.stdout
            )
        check("scope " + name, ok, gated.stdout + gated.stderr)

    reset()
    contract([])
    write_file(repo / "new.txt", "n\n")
    git(("add", "new.txt"), repo)
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    check(
        "scope [] fails every staged path and exits 1",
        proved.returncode == 0
        and gated.returncode == 1
        and "FAIL out of scope new.txt" in gated.stdout,
        gated.stdout + gated.stderr,
    )

    reset()
    contract(None)
    write_file(repo / "any/deep.txt", "x\n")
    git(("add", "any/deep.txt"), repo)
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    check(
        "absent scope skips the scope check",
        proved.returncode == 0
        and gated.returncode == 0
        and "out of scope" not in gated.stdout,
        gated.stdout + gated.stderr,
    )

    scope_case("exact path inside", ["pyproject.toml"], "pyproject.toml", True)
    scope_case("exact path sibling outside", ["pyproject.toml"], "pyproject.toml.bak", False)
    scope_case("dir prefix nested inside", ["src/"], "src/sub/a.py", True)
    scope_case("dir prefix does not match file named dir", ["assets/"], "assets", False)
    scope_case("star within one segment", ["src/*.py"], "src/a.py", True)
    scope_case("star does not cross slash", ["src/*.py"], "src/sub/a.py", False)
    scope_case("question matches one character", ["src/?.py"], "src/a.py", True)
    scope_case("question does not match zero chars", ["src/?.py"], "src/ab.py", False)
    scope_case("double star matches nested", ["src/**"], "src/a/b/c.py", True)
    scope_case("double star matches one level", ["src/**"], "src/a.py", True)
    scope_case("double star matches one intermediate segment", ["src/**/a.py"], "src/sub/a.py", True)
    scope_case("double star literal requires intermediate segment", ["src/**/a.py"], "src/a.py", False)
    scope_case("case-sensitive comparison", ["src/A.py"], "src/a.py", False)

    reset()
    contract(["src/new.py"])
    renamed = git(("mv", "src/old.py", "src/new.py"), repo)
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    check(
        "scope checks the old path of a rename",
        renamed.returncode == 0
        and proved.returncode == 0
        and gated.returncode == 1
        and "FAIL out of scope src/old.py" in gated.stdout
        and "src/new.py" not in gated.stdout,
        gated.stdout + gated.stderr,
    )

    reset()
    contract(["src/"])
    git(("mv", "src/old.py", "src/new.py"), repo)
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    check(
        "scope rename with both paths inside passes",
        proved.returncode == 0
        and gated.returncode == 0
        and "OK scope: 2/2 inside" in gated.stdout,
        gated.stdout + gated.stderr,
    )
    report_rename = qp(("report", "--staged"), repo)
    check(
        "report counts rename paths like the scope gate",
        report_rename.returncode == 0
        and "files: 2 (" in report_rename.stdout
        and "scope: declared, 2/2 inside" in report_rename.stdout,
        report_rename.stdout + report_rename.stderr,
    )

    reset()
    contract(["tests/"])
    removed = git(("rm", "-q", "src/old.py"), repo)
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    check(
        "scope checks a deletion path",
        removed.returncode == 0
        and proved.returncode == 0
        and gated.returncode == 1
        and "FAIL out of scope src/old.py" in gated.stdout,
        gated.stdout + gated.stderr,
    )

    reset()
    contract(["src/"])
    git(("rm", "-q", "src/old.py"), repo)
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    check(
        "scope deletion inside passes",
        proved.returncode == 0 and gated.returncode == 0,
        gated.stdout + gated.stderr,
    )

    reset()
    contract(["src/copy.py"])
    write_file(repo / "src/copy.py", "old\n")
    git(("add", "src/copy.py"), repo)
    detected = git(
        (
            "diff",
            "--cached",
            "--name-status",
            "-M",
            "-C",
            "--find-copies-harder",
        ),
        repo,
    )
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    check(
        "scope copy (C) checks the new path and not the unchanged source",
        detected.returncode == 0
        and detected.stdout.startswith("C")
        and proved.returncode == 0
        and gated.returncode == 0
        and "OK scope: 1/1 inside" in gated.stdout
        and "src/old.py" not in gated.stdout,
        detected.stdout + gated.stdout + gated.stderr,
    )

    reset()
    contract(["src/old.py"])
    write_file(repo / "src/copy.py", "old\n")
    git(("add", "src/copy.py"), repo)
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    check(
        "scope copy (C) fails when the new path is out of scope",
        proved.returncode == 0
        and gated.returncode == 1
        and "FAIL out of scope src/copy.py" in gated.stdout
        and "FAIL out of scope src/old.py" not in gated.stdout,
        gated.stdout + gated.stderr,
    )

    reset()
    contract(["src/"])
    write_file(repo / "src/new.py", "n\n")
    git(("add", "src/new.py"), repo)
    git(("add", "-f", "QHANDOFF.md"), repo)
    proved = qp(("prove",), repo)
    gated = qp(("check", "--staged"), repo)
    reported = qp(("report", "--staged"), repo)
    check(
        "layer paths are left to the leak guard and excluded from scope",
        proved.returncode == 0
        and gated.returncode == 1
        and "OK scope: 1/1 inside" in gated.stdout
        and "FAIL out of scope" not in gated.stdout
        and "layer path tracked (QHANDOFF.md)" in gated.stdout
        and reported.returncode == 0
        and "files: 1 (" in reported.stdout
        and "scope: declared, 1/1 inside" in reported.stdout
        and "leak: QHANDOFF.md" in reported.stdout
        and "(out:" not in reported.stdout,
        gated.stdout + gated.stderr + reported.stdout + reported.stderr,
    )

    conflict = make_repo("project-write-tree")
    init_qdev(conflict)
    write_criteria_contract(
        conflict,
        {"version": 1, "criteria": [{"id": "unit", "cmd": [PY, "-c", "pass"]}]},
    )
    write_file(conflict / "a.txt", "base\n")
    git(("add", "a.txt"), conflict)
    git(("commit", "--no-verify", "-q", "-m", "base"), conflict)
    git(("checkout", "-q", "-b", "side"), conflict)
    write_file(conflict / "a.txt", "two\n")
    git(("commit", "--no-verify", "-q", "-am", "side"), conflict)
    git(("checkout", "-q", "main"), conflict)
    write_file(conflict / "a.txt", "one\n")
    git(("commit", "--no-verify", "-q", "-am", "main"), conflict)
    merged = git(("merge", "side"), conflict)
    gated = qp(("check", "--staged"), conflict)
    reported = qp(("report", "--staged"), conflict)
    check(
        "write-tree failure exits 2 without traceback",
        merged.returncode != 0
        and gated.returncode == 2
        and "cannot compute index tree" in combined(gated)
        and "Traceback" not in combined(gated)
        and reported.returncode == 2
        and "Traceback" not in combined(reported),
        combined(gated) + combined(reported),
    )


# ------------------------------------------------------ freshness, hook, report


def test_prove_freshness_gate_hook():
    repo = make_repo("project-fresh")
    init_qdev(repo)
    base = commit_file(repo, "base.txt", "base\n", "base")
    if base.returncode != 0:
        check("freshness base commit", False, combined(base))
        return
    block = {
        "version": 1,
        "scope": ["src/"],
        "criteria": [{"id": "unit", "cmd": [PY, "-c", "print('unit ok')"]}],
    }
    write_criteria_contract(repo, block)
    write_file(repo / "src/a.py", "v1\n")
    git(("add", "src/a.py"), repo)
    proofs_path = repo / ".git/qprotocol/proofs.json"

    before = qp(("check", "--staged"), repo)
    blocked_commit = git(("commit", "-q", "-m", "no proof"), repo)
    check(
        "gate and hook block commit without fresh proof",
        before.returncode == 1
        and "FAIL no fresh proof for criterion unit" in before.stdout
        and blocked_commit.returncode != 0
        and head_count(repo) == 1
        and "FAIL no fresh proof for criterion unit" in combined(blocked_commit),
        before.stdout + combined(blocked_commit),
    )

    proved = qp(("prove",), repo)
    proved_record = read_json(proofs_path).get("records", [{}])[-1]
    after = qp(("check", "--staged"), repo)
    committed = git(("commit", "-q", "-m", "with proof"), repo)
    post = qp(("check", "--staged"), repo)
    check(
        "prove makes gate pass and hook allows commit",
        proved.returncode == 0
        and after.returncode == 0
        and "OK criteria: 1/1 green" in after.stdout
        and committed.returncode == 0
        and head_count(repo) == 2
        and post.returncode == 0
        and "OK nothing staged" in post.stdout,
        after.stdout + combined(committed) + post.stdout,
    )
    after_commit_record = read_json(proofs_path).get("records", [{}])[-1]
    after_commit_tree = git(("write-tree",), repo).stdout.strip()
    recomputed = hashlib.sha256(
        (
            after_commit_record.get("criteria_hash", "")
            + "\n"
            + after_commit_tree
        ).encode("utf-8")
    ).hexdigest()
    check(
        "after commit the unchanged index keeps the same proof state",
        proved_record.get("state") == recomputed
        and after_commit_record.get("state") == recomputed
        and post.returncode == 0
        and "OK nothing staged" in post.stdout,
        post.stdout + post.stderr,
    )

    write_file(repo / "src/a.py", "v2\n")
    git(("add", "src/a.py"), repo)
    stale = qp(("check", "--staged"), repo)
    check(
        "proof goes stale after the next staged change",
        stale.returncode == 1
        and "FAIL no fresh proof for criterion unit" in stale.stdout
        and "stale proof: index tree changed" in stale.stdout,
        stale.stdout + stale.stderr,
    )

    proof_bytes = proofs_path.read_bytes()
    write_file(repo / "src/a.py", "v3\n")
    dirty = qp(("prove",), repo)
    check(
        "prove refuses a dirty worktree file in scope",
        dirty.returncode == 1
        and "src/a.py" in combined(dirty)
        and proofs_path.read_bytes() == proof_bytes,
        combined(dirty),
    )
    write_file(repo / "src/a.py", "v2\n")
    write_file(repo / "src/untracked.py", "u\n")
    dirty_untracked = qp(("prove",), repo)
    check(
        "prove refuses an untracked file in scope",
        dirty_untracked.returncode == 1
        and "src/untracked.py" in combined(dirty_untracked)
        and proofs_path.read_bytes() == proof_bytes,
        combined(dirty_untracked),
    )
    (repo / "src/untracked.py").unlink()

    write_file(repo / "notes.txt", "outside scope\n")
    outside = qp(("prove",), repo)
    outside_gate = qp(("check", "--staged"), repo)
    check(
        "untracked file outside scope does not block prove",
        outside.returncode == 0 and outside_gate.returncode == 0,
        combined(outside) + outside_gate.stdout,
    )

    changed_block = dict(block)
    changed_block["criteria"] = [
        {"id": "unit", "cmd": [PY, "-c", "print('unit ok')"], "timeout_s": 30}
    ]
    write_criteria_contract(repo, changed_block)
    criteria_stale = qp(("check", "--staged"), repo)
    check(
        "changing criteria makes the proof stale",
        criteria_stale.returncode == 1
        and "stale proof: criteria changed" in criteria_stale.stdout,
        criteria_stale.stdout + criteria_stale.stderr,
    )
    write_criteria_contract(repo, block)
    restored = qp(("check", "--staged"), repo)
    check(
        "restoring identical criteria makes the proof fresh again",
        restored.returncode == 0,
        restored.stdout + restored.stderr,
    )

    git(("reset", "-q"), repo)
    nothing = qp(("check", "--staged"), repo)
    write_file(repo / "src/a.py", "v2\n")
    git(("add", "src/a.py"), repo)
    readded = qp(("check", "--staged"), repo)
    check(
        "reset then re-adding identical content keeps the proof valid",
        nothing.returncode == 0
        and "OK nothing staged" in nothing.stdout
        and readded.returncode == 0
        and "OK criteria: 1/1 green" in readded.stdout,
        nothing.stdout + readded.stdout + readded.stderr,
    )

    tree = git(("rev-parse", "HEAD^{tree}"), repo).stdout.strip()
    made = git(("commit-tree", tree, "-p", "HEAD", "-m", "move head"), repo)
    alt = made.stdout.strip()
    soft = git(("reset", "--soft", alt), repo)
    moved = qp(("check", "--staged"), repo)
    check(
        "moving HEAD without touching the index keeps the proof fresh",
        made.returncode == 0
        and soft.returncode == 0
        and moved.returncode == 0
        and "OK criteria: 1/1 green" in moved.stdout,
        combined(made) + combined(soft) + moved.stdout + moved.stderr,
    )

    head_before = head_count(repo)
    write_file(repo / "other.txt", "o\n")
    git(("add", "other.txt"), repo)
    out_gate = qp(("check", "--staged"), repo)
    out_proved = qp(("prove",), repo)
    out_commit = git(("commit", "-q", "-m", "out of scope"), repo)
    check(
        "scope violation fails gate and hook blocks commit",
        out_gate.returncode == 1
        and "FAIL out of scope other.txt" in out_gate.stdout
        and out_proved.returncode == 0
        and out_commit.returncode != 0
        and head_count(repo) == head_before
        and "FAIL out of scope other.txt" in combined(out_commit),
        out_gate.stdout + combined(out_commit),
    )
    git(("rm", "--cached", "-q", "other.txt"), repo)
    (repo / "other.txt").unlink()
    re_proved = qp(("prove",), repo)
    ok_commit = git(("commit", "-q", "-m", "with proof and scope"), repo)
    check(
        "commit passes hook after fresh proof and clean scope",
        re_proved.returncode == 0
        and ok_commit.returncode == 0
        and head_count(repo) == head_before + 1,
        combined(re_proved) + combined(ok_commit),
    )


def test_report_command():
    repo = make_repo("project-report")
    init_qdev(repo)
    base = commit_file(repo, "base.txt", "base\n", "base")
    if base.returncode != 0:
        check("report base commit", False, combined(base))
        return
    proofs_path = repo / ".git/qprotocol/proofs.json"
    empty = qp(("report", "--staged"), repo)
    empty_plain = qp(("report",), repo)
    check(
        "report with nothing staged says nothing staged and stays read-only",
        empty.returncode == 0
        and "nothing staged" in empty.stdout
        and empty_plain.returncode == 0
        and "nothing staged" in empty_plain.stdout
        and not proofs_path.exists(),
        combined(empty) + combined(empty_plain),
    )

    write_file(repo / "src/a.py", "a\n")
    git(("add", "src/a.py"), repo)
    undeclared = qp(("report", "--staged"), repo)
    check(
        "report shows not-declared scope and criteria without a block",
        undeclared.returncode == 0
        and "files: 1 (+1 -0)" in undeclared.stdout
        and "scope: not declared" in undeclared.stdout
        and "criteria: not declared" in undeclared.stdout
        and "stale: no" in undeclared.stdout
        and "adhoc: none" in undeclared.stdout
        and "leak: none" in undeclared.stdout
        and not proofs_path.exists(),
        undeclared.stdout + undeclared.stderr,
    )

    write_criteria_contract(repo, "{ broken")
    broken = qp(("report", "--staged"), repo)
    check(
        "report exits 2 on broken criteria configuration",
        broken.returncode == 2,
        combined(broken),
    )

    block = {
        "version": 1,
        "scope": ["src/"],
        "criteria": [{"id": "unit", "cmd": [PY, "-c", "print('ok')"]}],
    }
    write_criteria_contract(repo, block)
    before = qp(("report", "--staged"), repo)
    check(
        "report shows missing proof and declared scope",
        before.returncode == 0
        and "scope: declared, 1/1 inside" in before.stdout
        and "criteria: 0/1 green - proof: none" in before.stdout
        and "stale: no" in before.stdout
        and not proofs_path.exists(),
        before.stdout + before.stderr,
    )

    proved = qp(("prove",), repo)
    proof_bytes = proofs_path.read_bytes()
    fresh = qp(("report", "--staged"), repo)
    check(
        "report shows fresh proof, criteria and stays read-only",
        proved.returncode == 0
        and fresh.returncode == 0
        and "criteria: 1/1 green - proof " in fresh.stdout
        and "recorded " in fresh.stdout
        and "stale: no   adhoc: none" in fresh.stdout
        and "unit" in fresh.stdout
        and proofs_path.read_bytes() == proof_bytes,
        fresh.stdout + fresh.stderr,
    )

    adhoc = qp(("prove", "--", PY, "-c", "pass"), repo)
    with_adhoc = qp(("report", "--staged"), repo)
    check(
        "report shows the ad-hoc run without counting it as proof",
        adhoc.returncode == 0
        and "adhoc: exit 0" in with_adhoc.stdout
        and "criteria: 1/1 green" in with_adhoc.stdout,
        with_adhoc.stdout,
    )

    write_file(repo / "src/a.py", "b\n")
    git(("add", "src/a.py"), repo)
    stale = qp(("report", "--staged"), repo)
    check(
        "report shows a stale proof after an index change",
        stale.returncode == 0
        and "criteria: 0/1 green - proof: stale" in stale.stdout
        and "stale: yes (index tree changed)" in stale.stdout,
        stale.stdout + stale.stderr,
    )

    write_file(repo / "other.txt", "o\n")
    git(("add", "other.txt"), repo)
    git(("add", "-f", "QHANDOFF.md"), repo)
    mixed = qp(("report", "--staged"), repo)
    check(
        "report shows out-of-scope paths and leaks",
        mixed.returncode == 0
        and "files: 2 (" in mixed.stdout
        and "scope: declared, 1/2 inside (out: other.txt)" in mixed.stdout
        and "leak: QHANDOFF.md" in mixed.stdout
        and "leak: none" not in mixed.stdout,
        mixed.stdout + mixed.stderr,
    )


def test_prove_lifecycle_worktrees():
    repo = make_repo("project-proof-life")
    init_qdev(repo)
    base = commit_file(repo, "base.txt", "base\n", "base")
    if base.returncode != 0:
        check("proof lifecycle base commit", False, combined(base))
        return
    block = {
        "version": 1,
        "scope": ["src/"],
        "criteria": [{"id": "unit", "cmd": [PY, "-c", "pass"]}],
    }
    write_criteria_contract(repo, block)
    write_file(repo / "src/a.py", "a\n")
    git(("add", "src/a.py"), repo)
    proved = qp(("prove",), repo)
    proofs_main = repo / ".git/qprotocol/proofs.json"
    check(
        "prove writes proofs.json in the worktree git dir",
        proved.returncode == 0 and proofs_main.is_file(),
        combined(proved),
    )
    check(
        "proofs.json is not copied into the mirror",
        not (repo / ".git/qprotocol/layer/proofs.json").exists()
        and not (repo / ".git/qprotocol/layer/names.json").exists(),
    )

    linked = BASE / "project-proof-life-linked"
    added = git(("worktree", "add", "-q", "-b", "proof-wt", str(linked)), repo)
    check("proof lifecycle worktree add", added.returncode == 0, added.stderr)
    if added.returncode == 0:
        linked_init = init_qdev(linked)
        write_criteria_contract(linked, block)
        write_file(linked / "src/a.py", "wt\n")
        git(("add", "src/a.py"), linked)
        gitdirs = list((repo / ".git/worktrees").glob("*/"))
        linked_gitdir = gitdirs[0] if gitdirs else None
        linked_proofs = (
            linked_gitdir / "qprotocol/proofs.json" if linked_gitdir else None
        )
        before = qp(("check", "--staged"), linked)
        linked_prove = qp(("prove",), linked)
        after = qp(("check", "--staged"), linked)
        main_tree = read_json(proofs_main).get("records", [{}])[-1].get("index_tree")
        linked_tree = (
            read_json(linked_proofs).get("records", [{}])[-1].get("index_tree")
            if linked_proofs and linked_proofs.is_file()
            else None
        )
        check(
            "linked worktree records its own proof independently",
            linked_init.returncode == 0
            and before.returncode == 1
            and linked_prove.returncode == 0
            and after.returncode == 0
            and linked_proofs is not None
            and linked_proofs.is_file()
            and proofs_main.is_file()
            and linked_tree is not None
            and linked_tree != main_tree,
            combined(linked_prove) + after.stdout + after.stderr,
        )
        un_linked = qp(("uninstall", "--force"), linked)
        check(
            "uninstall linked worktree removes only its proofs.json",
            un_linked.returncode == 0
            and linked_proofs is not None
            and not linked_proofs.exists()
            and proofs_main.is_file(),
            combined(un_linked),
        )

    un_main = qp(("uninstall", "--force"), repo)
    check(
        "uninstall removes proofs.json",
        un_main.returncode == 0
        and not proofs_main.exists()
        and not (repo / ".git/qprotocol").exists(),
        combined(un_main),
    )


# ----------------------------------------------------------------------- main


def main():
    global BASE, GLOBAL_CONFIG, SH
    keep = "--keep" in sys.argv
    if not HAS_GIT:
        print("qp self-test: git not found; cannot run")
        return 1
    BASE = Path(tempfile.mkdtemp(prefix="qp-selftest-"))
    GLOBAL_CONFIG = BASE / "global.gitconfig"
    write_file(GLOBAL_CONFIG, "")
    SH = find_sh()
    outside = BASE / "outside"
    outside.mkdir()

    try:
        test_cli_basics(outside)
        test_interactive_init()
        test_init_basic()
        test_dry_run()
        test_collisions()
        test_tracked_version()
        test_check_drift_and_errors()
        test_commit_and_leak()
        test_verify_negative()
        test_launcher_mismatch_self_heal()
        test_worktrees()
        test_restore_uninstall()
        test_chain_default_delegate()
        test_chain_previous_local()
        test_chain_global()
        test_chain_overwrite_rechain()
        test_legacy_refusal()
        test_init_qhpc()
        test_init_qmath()
        test_init_tracked_version_families()
        test_add_extensions()
        test_qdebug_check()
        test_qmeasure_check()
        test_qbench_check()
        test_extension_lifecycle()
        test_worktree_extensions()
        test_criteria_and_prove()
        test_prove_parser_edges()
        test_scope_rules_and_gate()
        test_prove_freshness_gate_hook()
        test_report_command()
        test_prove_lifecycle_worktrees()
        test_install_and_launchers()
        test_install_agent_commands()
    finally:
        pass

    width = max(len(name) for name, _ok, _detail in results) + 2 if results else 2
    failed = 0
    for name, ok, detail in results:
        if not ok:
            failed += 1
        print(
            "%s %-*s %s"
            % ("OK  " if ok else "FAIL", width, name, detail if not ok else "")
        )
    print()
    if not keep:
        remove_tree(BASE)
        if BASE.exists():
            print("test folder not removed: %s" % BASE)
        else:
            print("test folder removed")
    else:
        print("test folder: %s" % BASE)
    if failed:
        print(
            "qp self-test: %d checks out of %d (%d failed)"
            % (len(results) - failed, len(results), failed)
        )
        return 1
    print("qp self-test: %d checks out of %d" % (len(results), len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
