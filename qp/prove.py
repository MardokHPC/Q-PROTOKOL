"""Criteria block parsing, `qp prove`, proof records and freshness state."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time

from . import gitops
from . import layer

BLOCK_FENCE = "qp-criteria"
MAX_RECORDS = 20
TAIL_BYTES = 4096
DEFAULT_TIMEOUT = 600
ID_RE = re.compile(r"[a-z0-9._-]{1,32}")
ROOT_KEYS = ("version", "scope", "criteria")
CRITERION_KEYS = ("id", "cmd", "timeout_s")


class ProveError(Exception):
    def __init__(self, message, code=2):
        Exception.__init__(self, message)
        self.message = message
        self.code = code


def proofs_path(repo):
    return layer.proofs_path(repo)


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


def _iso_utc(moment):
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


# --------------------------------------------------------------- block parsing


def find_criteria_blocks(text):
    """Return the bodies of qp-criteria fenced blocks (skipping other fences)."""
    lines = text.splitlines()
    blocks = []
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        match = re.match(r"^(`{3,}|~{3,})\s*(\S*)\s*$", stripped)
        if not match:
            index += 1
            continue
        fence = match.group(1)
        info = match.group(2)
        char = fence[0]
        length = len(fence)
        body = []
        cursor = index + 1
        closed = False
        while cursor < len(lines):
            candidate = lines[cursor].strip()
            if (
                candidate
                and candidate[0] == char
                and set(candidate) == {char}
                and len(candidate) >= length
            ):
                closed = True
                break
            body.append(lines[cursor])
            cursor += 1
        if info == BLOCK_FENCE:
            if not closed:
                raise ProveError(
                    "unterminated %s block in the contract" % BLOCK_FENCE
                )
            blocks.append("\n".join(body))
            index = cursor + 1
        else:
            index = cursor + 1
    return blocks


def compile_scope_pattern(pattern):
    if not isinstance(pattern, str) or not pattern:
        raise ProveError("scope pattern must be a non-empty string")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in pattern):
        raise ProveError("scope pattern contains control characters")
    if pattern.startswith("/"):
        raise ProveError(
            "scope pattern %r must be repo-relative without a leading slash"
            % pattern
        )
    if "\\" in pattern:
        raise ProveError(
            "scope pattern %r must use POSIX slashes" % pattern
        )
    if "//" in pattern:
        raise ProveError("scope pattern %r contains an empty segment" % pattern)
    for bad in ("[", "]", "!"):
        if bad in pattern:
            raise ProveError(
                "scope pattern %r uses unsupported syntax %r "
                "(no classes or negation)" % (pattern, bad)
            )
    dir_mode = pattern.endswith("/")
    body = pattern[:-1] if dir_mode else pattern
    if not body:
        raise ProveError("scope pattern %r is empty" % pattern)
    segments = body.split("/")
    for segment in segments:
        if segment in ("", ".", ".."):
            raise ProveError(
                "scope pattern %r contains an invalid segment" % pattern
            )
    regex = _glob_body_to_regex(body)
    if dir_mode:
        regex = regex + "/.*"
    try:
        return re.compile("^" + regex + r"\Z", re.DOTALL)
    except re.error as exc:
        raise ProveError("invalid scope pattern %r: %s" % (pattern, exc))


def _glob_body_to_regex(body):
    out = []
    index = 0
    length = len(body)
    while index < length:
        ch = body[index]
        if ch == "*":
            if index + 1 < length and body[index + 1] == "*":
                out.append(".*")
                index += 2
                continue
            out.append("[^/]*")
            index += 1
            continue
        if ch == "?":
            out.append("[^/]")
            index += 1
            continue
        out.append(re.escape(ch))
        index += 1
    return "".join(out)


def path_matches_scope(path, scope_regexes):
    for regex in scope_regexes:
        if regex.match(path):
            return True
    return False


def parse_criteria_text(text):
    """Parse a contract; return a config dict, or None when no block exists."""
    blocks = find_criteria_blocks(text or "")
    if not blocks:
        return None
    if len(blocks) > 1:
        raise ProveError(
            "duplicate %s blocks in the contract (exactly one allowed)"
            % BLOCK_FENCE
        )
    try:
        raw = json.loads(blocks[0])
    except ValueError as exc:
        raise ProveError("%s block is not valid JSON: %s" % (BLOCK_FENCE, exc))
    if not isinstance(raw, dict):
        raise ProveError("%s block must be a JSON object" % BLOCK_FENCE)
    return _validate_config(raw)


def _validate_config(raw):
    for key in raw:
        if key not in ROOT_KEYS:
            raise ProveError(
                "unknown key %r in %s block" % (key, BLOCK_FENCE)
            )
    if "version" not in raw:
        raise ProveError("missing 'version' in %s block" % BLOCK_FENCE)
    version = raw["version"]
    if isinstance(version, bool) or not isinstance(version, int) or version != 1:
        raise ProveError(
            "unsupported %s version %r (expected 1)" % (BLOCK_FENCE, version)
        )
    if "criteria" not in raw:
        raise ProveError("missing 'criteria' in %s block" % BLOCK_FENCE)
    criteria_raw = raw["criteria"]
    if not isinstance(criteria_raw, list):
        raise ProveError("'criteria' must be a list")
    if not criteria_raw:
        raise ProveError(
            "'criteria' must declare at least one criterion in %s block"
            % BLOCK_FENCE
        )
    criteria = []
    seen = set()
    for position, item in enumerate(criteria_raw, 1):
        where = "criterion #%d" % position
        if not isinstance(item, dict):
            raise ProveError("%s must be an object" % where)
        for key in item:
            if key not in CRITERION_KEYS:
                raise ProveError("unknown key %r in %s" % (key, where))
        cid = item.get("id")
        if not isinstance(cid, str) or not ID_RE.fullmatch(cid):
            raise ProveError(
                "invalid id %r in %s (expected [a-z0-9._-]{1,32})"
                % (cid, where)
            )
        if cid in seen:
            raise ProveError("duplicate criterion id %r" % cid)
        seen.add(cid)
        cmd = item.get("cmd")
        validate_argv(cmd, "criterion %r" % cid)
        timeout = item.get("timeout_s", DEFAULT_TIMEOUT)
        if isinstance(timeout, bool) or not isinstance(timeout, int):
            raise ProveError(
                "timeout_s must be an integer in criterion %r" % cid
            )
        if timeout < 1 or timeout > 3600:
            raise ProveError(
                "timeout_s out of range 1..3600 in criterion %r" % cid
            )
        criteria.append({"id": cid, "cmd": list(cmd), "timeout_s": timeout})

    scope_raw = None
    scope_regexes = None
    if "scope" in raw:
        scope_raw = raw["scope"]
        if not isinstance(scope_raw, list):
            raise ProveError("'scope' must be a list of path patterns")
        scope_regexes = []
        for pattern in scope_raw:
            scope_regexes.append(compile_scope_pattern(pattern))

    return {
        "raw": raw,
        "criteria_hash": _sha256_text(canonical_json(raw)),
        "scope": scope_raw,
        "scope_regexes": scope_regexes,
        "criteria": criteria,
    }


def validate_argv(argv, where):
    if not isinstance(argv, list) or not argv:
        raise ProveError(
            "cmd must be a non-empty list of strings in %s" % where
        )
    for arg in argv:
        if not isinstance(arg, str):
            raise ProveError("cmd entries must be strings in %s" % where)
        if "\x00" in arg:
            raise ProveError(
                "cmd entries must not contain NUL bytes in %s" % where
            )
    if not argv[0].strip():
        raise ProveError("cmd[0] must not be empty in %s" % where)


def contract_name(mapping):
    try:
        paths = layer.mapping_paths(mapping)
    except layer.LayerError:
        return "the contract"
    return paths.get("contract") or "the contract"


def load_criteria(repo, mapping):
    """Return parsed criteria from the worktree contract, or None when absent."""
    try:
        paths = layer.mapping_paths(mapping)
    except layer.LayerError as exc:
        raise ProveError(str(exc), exc.code)
    rel = paths.get("contract")
    if not rel:
        return None
    text = gitops.read_worktree_file(repo.toplevel / rel)
    if text is None:
        return None
    return parse_criteria_text(text)


# ------------------------------------------------------------------ state/proofs


def compute_state(repo, cfg):
    index_tree, error = gitops.write_tree(repo)
    if index_tree is None:
        raise ProveError(
            "cannot compute index tree (git write-tree failed: %s)" % error,
            2,
        )
    criteria_hash = cfg["criteria_hash"]
    state = _sha256_text(criteria_hash + "\n" + index_tree)
    return state, index_tree, criteria_hash


def load_proofs(repo):
    path = proofs_path(repo)
    if not path.is_file():
        return {"format": 1, "records": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ProveError("cannot read %s: %s" % (path, exc), 2)
    if not isinstance(data, dict) or not isinstance(data.get("records"), list):
        raise ProveError("invalid proofs file %s" % path, 2)
    return data


def save_proofs(repo, data):
    path = proofs_path(repo)
    records = data.get("records")
    if not isinstance(records, list):
        records = []
    records = [record for record in records if isinstance(record, dict)]
    records = records[-MAX_RECORDS:]
    payload = {"format": 1, "records": records}
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    temp = path.with_name(path.name + ".tmp.%d" % os.getpid())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp.write_bytes(text.encode("utf-8"))
        os.replace(str(temp), str(path))
    except OSError as exc:
        try:
            if temp.exists():
                temp.unlink()
        except OSError:
            pass
        raise ProveError("cannot write %s: %s" % (path, exc), 2)


def append_record(repo, record):
    data = load_proofs(repo)
    records = [
        item for item in data.get("records", []) if isinstance(item, dict)
    ]
    records.append(record)
    save_proofs(repo, {"format": 1, "records": records})


# ------------------------------------------------------------- worktree hygiene


def staged_entries(repo):
    entries = gitops.diff_cached_entries(repo)
    if entries is None:
        raise ProveError("cannot read staged changes (git diff --cached failed)", 2)
    return entries


def entry_paths(entries, mapping=None):
    """Return staged paths to evaluate: rename old+new, copy new only, no layer paths."""
    paths = []
    for status, old, new in entries:
        kind = status[:1]
        if kind == "R" and old is not None and old not in paths:
            paths.append(old)
        if new not in paths:
            paths.append(new)
    if mapping is not None:
        paths = [path for path in paths if not layer.is_layer_path(path, mapping)]
    return paths


def dirty_worktree_paths(repo, cfg):
    entries = staged_entries(repo)
    staged = set()
    for status, old, new in entries:
        staged.add(new)
        if status[:1] == "R" and old is not None:
            staged.add(old)
    scope_regexes = None
    if cfg is not None:
        scope_regexes = cfg.get("scope_regexes")
    status = gitops.status_entries(repo)
    if status is None:
        raise ProveError("cannot read worktree status (git status failed)", 2)
    dirty = []
    for xy, path, old in status:
        candidates = [path]
        if old is not None:
            candidates.append(old)
        relevant = any(candidate in staged for candidate in candidates)
        if not relevant and scope_regexes is not None:
            relevant = any(
                path_matches_scope(candidate, scope_regexes)
                for candidate in candidates
            )
        if not relevant:
            continue
        if (
            xy == "??"
            or xy == "!!"
            or xy[1] != " "
            or xy[0] not in "MADRC"
        ):
            dirty.append(path)
    return sorted(set(dirty))


# ------------------------------------------------------------------ execution


def _tail_text(data):
    if isinstance(data, str):
        data = data.encode("utf-8", errors="replace")
    if not isinstance(data, (bytes, bytearray)):
        return ""
    return bytes(data[-TAIL_BYTES:]).decode("utf-8", errors="replace")


def run_command(argv, cwd, timeout_s):
    started = time.monotonic()
    timed_out = False
    exit_code = None
    output = b""
    try:
        completed = subprocess.run(
            list(argv),
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout_s,
        )
        exit_code = completed.returncode
        output = completed.stdout or b""
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = None
        raw = exc.output or b""
        if isinstance(raw, str):
            raw = raw.encode("utf-8", errors="replace")
        output = raw
    except ValueError as exc:
        raise ProveError(
            "invalid command %r: %s" % (argv[0], exc),
            2,
        )
    except OSError as exc:
        exit_code = 127
        output = (
            "command not found: %s (%s)" % (argv[0], exc)
        ).encode("utf-8", errors="replace")
    duration_ms = int(round((time.monotonic() - started) * 1000))
    return {
        "exit": exit_code,
        "timeout": timed_out,
        "duration_ms": duration_ms,
        "output_sha256": hashlib.sha256(output).hexdigest(),
        "output_tail": _tail_text(output),
    }


def _duration_text(duration_ms):
    try:
        duration_ms = int(duration_ms)
    except (TypeError, ValueError):
        return "-"
    if duration_ms < 0:
        duration_ms = 0
    total = duration_ms / 1000.0
    if total < 60:
        return "%.1fs" % total
    seconds = int(round(total))
    minutes = seconds // 60
    remainder = seconds % 60
    if remainder:
        return "%dm%ds" % (minutes, remainder)
    return "%dm" % minutes


def _print_run(out, run, label):
    if run.get("timeout"):
        status = "FAIL"
        detail = "timeout"
    elif run.get("exit") == 0:
        status = "OK"
        detail = "exit 0"
    else:
        status = "FAIL"
        detail = "exit %s" % run.get("exit")
    print(
        "%s %s: %s (%s)"
        % (status, label, detail, _duration_text(run.get("duration_ms"))),
        file=out,
    )
    if status == "FAIL":
        tail = str(run.get("output_tail") or "").strip()
        if tail:
            lines = tail.splitlines()
            if lines:
                print("  %s" % lines[-1][:200], file=out)


def _record_state_fields(repo, cfg):
    if cfg is None:
        return None, None, None
    state, index_tree, criteria_hash = compute_state(repo, cfg)
    return state, index_tree, criteria_hash


def run_prove(repo, cmd_args, out=None):
    out = out if out is not None else sys.stdout
    try:
        mapping = layer.load_mapping(repo)
    except layer.LayerError as exc:
        raise ProveError(str(exc), exc.code)
    try:
        layer.heal_qp_path(repo)
    except (layer.LayerError, OSError):
        pass
    args = list(cmd_args or [])
    adhoc = False
    argv = []
    if args:
        if args[0] != "--":
            raise ProveError(
                "ad-hoc commands must follow `--`: qp prove -- <cmd> [args]",
                2,
            )
        argv = args[1:]
        if not argv:
            raise ProveError("empty command after `--`", 2)
        adhoc = True

    cfg = load_criteria(repo, mapping)
    if adhoc:
        validate_argv(argv, "ad-hoc command")
    elif cfg is None:
        raise ProveError(
            "no %s block declared in %s"
            % (BLOCK_FENCE, contract_name(mapping)),
            2,
        )

    dirty = dirty_worktree_paths(repo, cfg)
    if dirty:
        raise ProveError(
            "refused: worktree differs from index for: %s"
            % ", ".join(dirty),
            1,
        )

    if adhoc:
        state, index_tree, criteria_hash = _record_state_fields(repo, cfg)
        started_at = _iso_utc(_now_utc())
        run = run_command(argv, repo.toplevel, DEFAULT_TIMEOUT)
        run["id"] = "adhoc"
        run["argv"] = list(argv)
        record = {
            "id": "adhoc",
            "satisfies": False,
            "state": state,
            "criteria_hash": criteria_hash,
            "index_tree": index_tree,
            "started_at": started_at,
            "duration_ms": run["duration_ms"],
            "runs": [run],
        }
        append_record(repo, record)
        _print_run(out, run, "adhoc")
        print(
            "qp prove: recorded ad-hoc run (informative; does not satisfy criteria)",
            file=out,
        )
        if run.get("timeout") or run.get("exit") != 0:
            return 1
        return 0

    state, index_tree, criteria_hash = compute_state(repo, cfg)
    started_at = _iso_utc(_now_utc())
    runs = []
    green = 0
    for criterion in cfg["criteria"]:
        run = run_command(
            criterion["cmd"], repo.toplevel, criterion["timeout_s"]
        )
        run["id"] = criterion["id"]
        run["argv"] = list(criterion["cmd"])
        runs.append(run)
        _print_run(out, run, criterion["id"])
        if not run.get("timeout") and run.get("exit") == 0:
            green += 1
    total_duration = sum(run.get("duration_ms", 0) for run in runs)
    record = {
        "id": "declared",
        "satisfies": True,
        "state": state,
        "criteria_hash": criteria_hash,
        "index_tree": index_tree,
        "started_at": started_at,
        "duration_ms": total_duration,
        "runs": runs,
    }
    append_record(repo, record)
    print(
        "qp prove: %d/%d criteria green, state %s"
        % (green, len(runs), state[:12]),
        file=out,
    )
    if green == len(runs):
        return 0
    return 1


# ---------------------------------------------------------------- gate helpers


def check_scope(cfg, entries, mapping=None):
    """Return scope stats for staged entries, or None when scope is absent."""
    if cfg.get("scope") is None:
        return None
    paths = entry_paths(entries, mapping)
    regexes = cfg.get("scope_regexes") or []
    out = [path for path in paths if not path_matches_scope(path, regexes)]
    return {
        "declared": True,
        "total": len(paths),
        "inside": len(paths) - len(out),
        "out": out,
    }


def find_fresh_record(records, state, criteria_hash, index_tree):
    for record in reversed(records):
        if not isinstance(record, dict):
            continue
        if record.get("satisfies") is not True:
            continue
        if record.get("id") == "adhoc":
            continue
        if (
            record.get("state") == state
            and record.get("criteria_hash") == criteria_hash
            and record.get("index_tree") == index_tree
        ):
            return record
    return None


def stale_reason(records, state, criteria_hash, index_tree):
    for record in reversed(records):
        if not isinstance(record, dict):
            continue
        if record.get("satisfies") is not True:
            continue
        if record.get("id") == "adhoc":
            continue
        if (
            record.get("state") == state
            and record.get("criteria_hash") == criteria_hash
            and record.get("index_tree") == index_tree
        ):
            continue
        record_hash = record.get("criteria_hash")
        record_tree = record.get("index_tree")
        if record_hash == criteria_hash and record_tree != index_tree:
            return "index tree changed"
        if record_tree == index_tree and record_hash != criteria_hash:
            return "criteria changed"
        return "state changed"
    return None


def criterion_status(record, criterion):
    if record is None:
        return "no fresh proof", None
    runs = record.get("runs")
    if not isinstance(runs, list):
        runs = []
    same_id = [
        run
        for run in runs
        if isinstance(run, dict) and run.get("id") == criterion["id"]
    ]
    for run in same_id:
        if (
            run.get("argv") == criterion["cmd"]
            and run.get("exit") == 0
            and run.get("timeout") is not True
        ):
            return "green", run
    if not same_id:
        return "missing run", None
    different = [
        run for run in same_id if run.get("argv") != criterion["cmd"]
    ]
    if different and len(different) == len(same_id):
        return "argv differs", different[-1]
    run = same_id[-1]
    if run.get("timeout") is True:
        return "timeout", run
    return "exit %s" % run.get("exit"), run


def evaluate_criteria(repo, cfg, records=None):
    if records is None:
        records = load_proofs(repo)["records"]
    state, index_tree, criteria_hash = compute_state(repo, cfg)
    record = find_fresh_record(records, state, criteria_hash, index_tree)
    results = []
    green = 0
    for criterion in cfg["criteria"]:
        status, run = criterion_status(record, criterion)
        ok = status == "green"
        if ok:
            green += 1
        results.append(
            {
                "criterion": criterion,
                "ok": ok,
                "status": status,
                "run": run,
            }
        )
    reason = None
    if record is None:
        reason = stale_reason(records, state, criteria_hash, index_tree)
    return {
        "state": state,
        "index_tree": index_tree,
        "criteria_hash": criteria_hash,
        "record": record,
        "stale_reason": reason,
        "results": results,
        "green": green,
        "total": len(cfg["criteria"]),
    }


def failure_line(item, result):
    criterion = item["criterion"]
    cid = criterion["id"]
    status = item["status"]
    if result["record"] is None:
        reason = result["stale_reason"]
        if reason:
            return (
                "FAIL no fresh proof for criterion %s "
                "(stale proof: %s; run: qp prove)" % (cid, reason)
            )
        return (
            "FAIL no fresh proof for criterion %s "
            "(no proof recorded; run: qp prove)" % cid
        )
    if status == "missing run":
        return (
            "FAIL no fresh proof for criterion %s "
            "(not in proof %s; run: qp prove)"
            % (cid, result["state"][:12])
        )
    if status == "argv differs":
        return (
            "FAIL criterion %s: recorded argv differs from declared argv "
            "(run: qp prove)" % cid
        )
    if status == "timeout":
        return "FAIL criterion %s: timed out in the recorded proof" % cid
    return "FAIL criterion %s: recorded %s" % (cid, status)
