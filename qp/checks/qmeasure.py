"""QMeasure-1 check: measurement provenance rows in QSTATE.md."""

from __future__ import annotations

import hashlib
import json
import re
import sys

from .. import gitops
from .. import layer
from .. import names
from . import common

PROTOCOL = "QMeasure-1"
HEADER = ["what", "value", "date", "source", "configuration"]
PLACEHOLDERS = common.PLACEHOLDERS
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
ARTIFACT = re.compile(r"^(.*)#sha256=([0-9a-fA-F]{64})$")
COMMAND_PREFIX = "cmd:"


class ConfigError(Exception):
    pass


def load_config(repo, config_rel):
    path = repo.toplevel / config_rel
    try:
        if not path.is_file():
            raise ConfigError(
                "%s missing; install QMeasure-1 or restore the configuration"
                % config_rel
            )
        text = common.read_worktree(path)
    except OSError as exc:
        raise ConfigError("%s cannot be read (%s)" % (config_rel, exc))
    if text is None:
        raise ConfigError("%s cannot be read" % config_rel)
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ConfigError("%s is not valid JSON (%s)" % (config_rel, exc))
    if not isinstance(data, dict):
        raise ConfigError("%s is not a JSON object" % config_rel)
    if data.get("protocol") != PROTOCOL:
        raise ConfigError(
            "%s is not a QMeasure-1 file (missing protocol %s)"
            % (config_rel, PROTOCOL)
        )
    cleaned = {}
    for section in ("configurations", "commands"):
        mapping = data.get(section)
        if not isinstance(mapping, dict):
            raise ConfigError("%s: %s must be an object" % (config_rel, section))
        entries = {}
        for key, value in mapping.items():
            if not isinstance(key, str) or not ID_RE.match(key):
                raise ConfigError(
                    "%s: %s identifier %r must match [A-Za-z0-9][A-Za-z0-9._-]*"
                    % (config_rel, section, key)
                )
            if (
                not isinstance(value, str)
                or not value.strip()
                or value.strip() in PLACEHOLDERS
            ):
                raise ConfigError(
                    "%s: %s %r has no definition" % (config_rel, section, key)
                )
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
                raise ConfigError(
                    "%s: %s %r contains control characters"
                    % (config_rel, section, key)
                )
            entries[key] = value.strip()
        cleaned[section] = entries
    return cleaned["configurations"], cleaned["commands"]


def check_source(repo, source, commands, config_rel, staged):
    if source.startswith(COMMAND_PREFIX):
        command_id = source[len(COMMAND_PREFIX):].strip()
        if not command_id:
            raise ConfigError("source command id is empty")
        if not ID_RE.match(command_id):
            raise ConfigError("source command id %r is malformed" % command_id)
        if command_id not in commands:
            raise ConfigError(
                "source command %r is not declared in %s" % (command_id, config_rel)
            )
        return None
    match = ARTIFACT.match(source)
    if not match:
        return (
            "source %r must be <relative-path>#sha256=<64 hex> or cmd:<id>"
            % source
        )
    artifact_path = match.group(1)
    expected_hash = match.group(2).lower()
    relative, error = common.validate_relative(repo.toplevel, artifact_path)
    if error:
        return "source %s: %s" % (artifact_path, error)
    if staged:
        data = gitops.read_index_file(repo, relative, binary=True)
        if data is None:
            return "source %s: missing from the staged index" % relative
    else:
        path = repo.toplevel / relative
        try:
            if not path.is_file():
                return "source %s: missing" % relative
            data = path.read_bytes()
        except OSError as exc:
            return "source %s: cannot read (%s)" % (relative, exc)
    if not data:
        return "source %s is empty" % relative
    if hashlib.sha256(data).hexdigest() != expected_hash:
        return "source %s sha256 differs from the cited hash" % relative
    return None


def check(repo, staged=False, out=None, refresh=None):
    out = out if out is not None else sys.stdout
    try:
        mapping = layer.load_mapping(repo)
        paths = layer.mapping_paths(mapping)
    except layer.LayerError as exc:
        print("qmeasure: configuration error: %s" % exc, file=out)
        return 2
    if "measure" not in paths:
        print(
            "qmeasure: configuration error: QMeasure is not installed in this layer; run `qp add qmeasure`",
            file=out,
        )
        return 2
    family = mapping.get("family")
    protocol = mapping.get("protocol")
    if (
        family not in names.FAMILY_PROTOCOLS
        or protocol != names.FAMILY_PROTOCOLS[family]
    ):
        print(
            "qmeasure: configuration error: unsupported core (%r, %r)"
            % (family, protocol),
            file=out,
        )
        return 2
    if protocol == names.PROTOCOL_QMATH:
        print(
            "qmeasure: configuration error: requires a QDev-1 or QHPC-1 core; QMath-1 is out of scope",
            file=out,
        )
        return 2
    if protocol not in names.EXTENSION_CORES["qmeasure"]:
        print(
            "qmeasure: configuration error: requires a QDev-1 or QHPC-1 core; %s is out of scope"
            % protocol,
            file=out,
        )
        return 2
    config_rel = paths["measure"]
    state_rel = paths.get("state", "QSTATE.md")
    try:
        configurations, commands = load_config(repo, config_rel)
    except ConfigError as exc:
        print("qmeasure: configuration error: %s" % exc, file=out)
        return 2
    state_path = repo.toplevel / state_rel
    try:
        exists = state_path.exists() or state_path.is_symlink()
    except OSError:
        exists = False
    if not exists:
        print(
            "qmeasure consistent: %s is absent; no measurement rows to verify."
            % state_rel,
            file=out,
        )
        return 0
    if common.is_reparse(state_path):
        print(
            "qmeasure: configuration error: %s goes through a link or junction"
            % state_rel,
            file=out,
        )
        return 2
    if not state_path.is_file():
        print(
            "qmeasure: configuration error: %s is not a regular file" % state_rel,
            file=out,
        )
        return 2
    state_text = common.read_worktree(state_path)
    if state_text is None:
        print(
            "qmeasure: configuration error: %s cannot be read" % state_rel,
            file=out,
        )
        return 2
    try:
        matches = common.match_tables(state_text, HEADER)
        if len(matches) > 1:
            raise ConfigError("%s has multiple tables with the expected header" % state_rel)
        rows = matches[0] if matches else None
    except ConfigError as exc:
        print("qmeasure: configuration error: %s" % exc, file=out)
        return 2

    if rows is None:
        print(
            "FAIL %s has no table with header: | %s |"
            % (state_rel, " | ".join(HEADER)),
            file=out,
        )
        print("1 violation(s) in %s." % state_rel, file=out)
        return 1
    if not rows:
        print(
            "FAIL %s QMeasure table has no data rows" % state_rel,
            file=out,
        )
        print("1 violation(s) in %s." % state_rel, file=out)
        return 1

    failures = []
    config_failures = []
    for number, row_cells in rows:
        where = "%s:%d" % (state_rel, number)
        if len(row_cells) != len(HEADER):
            failures.append(
                "%s: expected %d cells, found %d"
                % (where, len(HEADER), len(row_cells))
            )
            continue
        values = dict(zip(HEADER, row_cells))
        what = values["what"]
        value = values["value"]
        date = values["date"]
        source = values["source"]
        configuration = values["configuration"]

        if not what or what in PLACEHOLDERS:
            failures.append("%s: what is empty or a placeholder" % where)
        if not value or value in PLACEHOLDERS:
            failures.append("%s: value is empty or a placeholder" % where)
        elif not re.search(r"\d", value):
            failures.append("%s: value %r must contain a digit" % (where, value))
        if not date:
            failures.append("%s: date is empty" % where)
        elif not common.iso_date(date):
            failures.append(
                "%s: date %r must be a valid ISO date (YYYY-MM-DD)"
                % (where, date)
            )
        if not configuration or configuration in PLACEHOLDERS:
            config_failures.append("%s: configuration is missing" % where)
        elif configuration not in configurations:
            config_failures.append(
                "%s: configuration %r is not defined in %s"
                % (where, configuration, config_rel)
            )
        if not source or source in PLACEHOLDERS:
            failures.append("%s: source is empty or a placeholder" % where)
        else:
            try:
                reason = check_source(repo, source, commands, config_rel, staged)
            except ConfigError as exc:
                config_failures.append("%s: %s" % (where, exc))
                reason = None
            if reason:
                failures.append("%s: %s" % (where, reason))

    for line in failures:
        print("FAIL %s" % line, file=out)
    if failures:
        print("%d violation(s) in %s." % (len(failures), state_rel), file=out)
    for line in config_failures:
        print("qmeasure: configuration error: %s" % line, file=out)
    if config_failures:
        return 2
    if failures:
        return 1
    print(
        "qmeasure consistent: %s verified (%d row(s))." % (state_rel, len(rows)),
        file=out,
    )
    return 0
