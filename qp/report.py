"""Read-only `qp report`: diffstat, scope, criteria/proof age and leak summary."""

from __future__ import annotations

import datetime
import sys

from . import gitops
from . import layer
from . import prove


class ReportError(Exception):
    def __init__(self, message, code=2):
        Exception.__init__(self, message)
        self.message = message
        self.code = code


def _age_text(started_at):
    if not isinstance(started_at, str) or not started_at:
        return "unknown time"
    raw = started_at.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        moment = datetime.datetime.fromisoformat(raw)
    except ValueError:
        return "unknown time"
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    now = datetime.datetime.now(datetime.timezone.utc)
    seconds = int((now - moment).total_seconds())
    if seconds < 0:
        seconds = 0
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        return "%d min ago" % minutes
    hours = minutes // 60
    if hours < 24:
        return "%d h ago" % hours
    days = hours // 24
    return "%d day%s ago" % (days, "" if days == 1 else "s")


def _exit_text(run):
    if not isinstance(run, dict):
        return "no fresh run"
    if run.get("timeout") is True:
        return "timeout"
    return "exit %s" % run.get("exit")


def _last_adhoc(records):
    for record in reversed(records):
        if not isinstance(record, dict):
            continue
        if record.get("id") == "adhoc" or record.get("satisfies") is False:
            runs = record.get("runs")
            run = runs[-1] if isinstance(runs, list) and runs else None
            return record, run
    return None, None


def run_report(repo, staged=False, out=None):
    out = out if out is not None else sys.stdout
    try:
        mapping = layer.load_mapping(repo)
        family = mapping.get("family", "?")
        protocol = mapping.get("protocol", "?")
    except layer.LayerError as exc:
        raise ReportError(str(exc), exc.code)

    entries = gitops.diff_cached_entries(repo)
    if entries is None:
        raise ReportError("cannot read staged changes (git diff --cached failed)", 2)

    print(
        "Q-PROTOKOL report (staged vs HEAD) - %s/%s" % (family, protocol),
        file=out,
    )
    if not entries:
        print("nothing staged", file=out)
        return 0

    try:
        cfg = prove.load_criteria(repo, mapping)
    except prove.ProveError as exc:
        raise ReportError(exc.message, exc.code)
    try:
        records = prove.load_proofs(repo)["records"]
    except prove.ProveError as exc:
        raise ReportError(exc.message, exc.code)

    stats = gitops.diff_cached_numstat(repo)
    if stats is None:
        raise ReportError("cannot read staged diffstat", 2)
    files, added, deleted = stats

    try:
        leaks = layer.leaked_layer_paths(repo, mapping)
    except layer.LayerError as exc:
        raise ReportError(str(exc), exc.code)
    leak_text = "none" if not leaks else ", ".join(leaks)

    if cfg is None or cfg.get("scope") is None:
        scope_text = "not declared"
        scope_result = None
    else:
        scope_result = prove.check_scope(cfg, entries, mapping)
        scope_text = "declared, %d/%d inside" % (
            scope_result["inside"],
            scope_result["total"],
        )
        if scope_result["out"]:
            scope_text += " (out: %s)" % ", ".join(scope_result["out"])

    if scope_result is not None:
        # Count the same paths the scope gate evaluates (rename = old + new,
        # copy = new only, layer paths excluded), so the two numbers agree.
        files = scope_result["total"]

    print(
        "files: %d (+%d -%d)   scope: %s   leak: %s"
        % (files, added, deleted, scope_text, leak_text),
        file=out,
    )

    adhoc_record, adhoc_run = _last_adhoc(records)
    if adhoc_record is None:
        adhoc_text = "none"
    else:
        adhoc_text = "%s, %s" % (
            _exit_text(adhoc_run),
            _age_text(adhoc_record.get("started_at")),
        )

    if cfg is None:
        print("criteria: not declared", file=out)
        print("stale: no   adhoc: %s" % adhoc_text, file=out)
        return 0

    try:
        result = prove.evaluate_criteria(repo, cfg, records=records)
    except prove.ProveError as exc:
        raise ReportError(exc.message, exc.code)

    record = result["record"]
    if record is not None:
        print(
            "criteria: %d/%d green - proof %s recorded %s"
            % (
                result["green"],
                result["total"],
                result["state"][:12],
                _age_text(record.get("started_at")),
            ),
            file=out,
        )
        for item in result["results"]:
            criterion = item["criterion"]
            run = item["run"]
            exit_text = _exit_text(run)
            duration = (
                prove._duration_text(run.get("duration_ms"))
                if isinstance(run, dict)
                else "-"
            )
            print(
                "  %-6s %-28s %-8s %s"
                % (
                    criterion["id"],
                    " ".join(criterion["cmd"]),
                    exit_text,
                    duration,
                ),
                file=out,
            )
    else:
        label = "stale" if result["stale_reason"] else "none"
        print(
            "criteria: 0/%d green - proof: %s"
            % (result["total"], label),
            file=out,
        )
        for item in result["results"]:
            criterion = item["criterion"]
            print(
                "  %-6s %-28s %-8s %s"
                % (
                    criterion["id"],
                    " ".join(criterion["cmd"]),
                    "no run",
                    "-",
                ),
                file=out,
            )

    if record is not None:
        stale_text = "no"
    elif result["stale_reason"]:
        stale_text = "yes (%s)" % result["stale_reason"]
    else:
        stale_text = "no"
    print("stale: %s   adhoc: %s" % (stale_text, adhoc_text), file=out)
    return 0
