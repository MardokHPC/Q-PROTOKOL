"""QMath-1 state and registry check for the local layer."""

from __future__ import annotations

import json
import re
import sys

from .. import gitops
from .. import layer
from .. import names
from . import common

PROTOCOL = "QMath-1"
HEADER_CLAIMS = ["id", "claim", "status", "date", "source", "notes"]
HEADER_NEGATIVES = ["id", "what died", "evidence", "why it died", "date"]
HEADER_PROBES = ["id", "question", "claim", "gate", "kill", "budget", "status", "outcome"]
HEADER_STATE = ["what", "value", "date", "source", "configuration"]

CLAIM_STATUSES = ("open", "conditional", "numerical-evidence", "proved", "refuted")
PROBE_STATUSES = ("planned", "in-progress", "passed", "killed", "withdrawn")
ID_PATTERNS = {
    "C": re.compile(r"^C-\d+$"),
    "N": re.compile(r"^N-\d+$"),
    "P": re.compile(r"^P-\d+$"),
}
PLACEHOLDERS = common.PLACEHOLDERS
EXT_RE = re.compile(
    r"^(?:arxiv:\d{4}\.\d{4,5}(?:v\d+)?|doi:10\.\d{4,}/\S+|https?://\S+)$",
    re.IGNORECASE,
)
REF_NC = re.compile(r"(?<![A-Za-z0-9-])([NC])-(\d+)(?![0-9])")
REF_N = re.compile(r"(?<![A-Za-z0-9-])N-\d+(?![0-9])")


def canonical_id(value, letter):
    if not isinstance(value, str) or value != value.strip():
        return None
    pattern = ID_PATTERNS.get(letter)
    if not pattern or not pattern.match(value):
        return None
    number = value.split("-", 1)[1]
    if not number.isdecimal():
        return None
    return "%s-%d" % (letter, int(number))


def tokenize(cell):
    cell = cell.strip()
    if not cell:
        return []
    return [token.strip() for token in cell.split(";") if token.strip()]


def is_placeholder(token):
    return token in PLACEHOLDERS


def usable_line(line):
    stripped = line.strip()
    if not stripped:
        return False, "empty line"
    if stripped.startswith("#"):
        return False, "heading line"
    if "|" in stripped:
        values = common.cells(stripped)
        if all(value == "" for value in values):
            return False, "empty table row"
        if all(common.SEPARATOR.match(value) for value in values):
            return False, "table separator"
    return True, ""


def substantial(text):
    for line in text.splitlines():
        ok, _why = usable_line(line)
        if ok:
            return True
    return False


def check(repo, staged=False, out=None, refresh=True):
    out = out if out is not None else sys.stdout

    def emit(text=""):
        print(text, file=out)

    def config_error(message):
        emit("qp check: %s" % message)
        return 2

    try:
        mapping = layer.load_mapping(repo)
        paths = layer.mapping_paths(mapping)
    except layer.LayerError as exc:
        return config_error(str(exc))

    family = mapping.get("family")
    protocol = mapping.get("protocol")
    if family != "qmath" or protocol != names.PROTOCOL_QMATH:
        return config_error(
            "unsupported protocol/family (%r, %r); expected qmath/QMath-1"
            % (family, protocol)
        )
    for key in ("agents", "project", "live_state", "claims", "negatives", "probes"):
        if key not in paths:
            return config_error("layer mapping missing logical name %s" % key)
    if refresh:
        layer.refresh_mirror(repo, mapping)

    project_rel = paths["project"]
    claims_rel = paths["claims"]
    negatives_rel = paths["negatives"]
    probes_rel = paths["probes"]
    state_rel = paths.get("state", "QSTATE.md")

    def read_local(relative):
        path = repo.toplevel / relative
        try:
            if not path.is_file():
                return None
            return common.read_worktree(path)
        except OSError:
            return None

    rows = []

    def record(name, expected, found, ok, level="FAIL"):
        rows.append(
            (str(name), str(expected), str(found), "OK" if ok else level)
        )

    code, inside, _err = gitops.git(repo, "rev-parse", "--is-inside-work-tree")
    in_git = code == 0 and inside.strip() == "true"
    layer_files = {rel for _key, rel in layer.layer_file_items(mapping)}

    # 1. PROJECT.json (local layer declaration, read from the working tree)
    project_text = read_local(project_rel)
    if project_text is None:
        return config_error(
            "%s is missing; the layer is absent or incomplete." % project_rel
        )
    try:
        state = json.loads(project_text)
    except ValueError as exc:
        return config_error("%s is not valid JSON: %s" % (project_rel, exc))
    if not isinstance(state, dict):
        return config_error("%s must be a JSON object" % project_rel)
    declared_protocol = state.get("protocol")
    if declared_protocol != PROTOCOL:
        return config_error(
            "unsupported protocol %r in %s (expected %s)"
            % (declared_protocol, project_rel, PROTOCOL)
        )
    required = ("protocol", "project", "live_state", "agents")
    missing = [
        field
        for field in required
        if not isinstance(state.get(field), str) or not state.get(field).strip()
    ]
    if missing:
        return config_error(
            "%s missing or empty fields: %s"
            % (project_rel, ", ".join(missing))
        )
    live_rel = names.safe_relative(state.get("live_state"))
    if live_rel is None:
        return config_error(
            "invalid live_state path %r in %s" % (state.get("live_state"), project_rel)
        )
    agents_rel = names.safe_relative(state.get("agents"))
    if agents_rel is None:
        return config_error(
            "invalid agents path %r in %s" % (state.get("agents"), project_rel)
        )
    record(project_rel, "valid JSON", "valid", True)
    record("protocol", PROTOCOL, declared_protocol, True)
    if not (repo.toplevel / agents_rel).is_file():
        record("file agents", agents_rel, "missing", False)

    # 2. declared version against version_file and live state
    declared_version = state.get("version")
    if isinstance(declared_version, str) and declared_version.strip():
        declared_version = declared_version.strip()
        version_file = state.get("version_file")
        if not isinstance(version_file, str) or not version_file.strip():
            version_file = (
                "VERSION" if layer.tracked_version(repo) else "QVERSION"
            )
        version_rel = names.safe_relative(version_file)
        if version_rel is None:
            return config_error(
                "invalid version_file path %r in %s"
                % (version_file, project_rel)
            )
        local_version = version_rel in layer_files or not gitops.is_tracked(
            repo, version_rel
        )
        found_data = None
        if local_version:
            found_data = read_local(version_rel)
        elif staged:
            found_data = gitops.read_index_file(repo, version_rel)
        else:
            found_data = read_local(version_rel)
        if found_data is not None:
            found_version = found_data.strip()
            record(
                "version (%s)" % version_rel,
                declared_version,
                found_version,
                found_version == declared_version,
            )
        else:
            record(
                "version (%s)" % version_rel,
                declared_version,
                "file missing",
                False,
                "WARN",
            )

    live_path = repo.toplevel / live_rel
    if live_path.is_file():
        record("file live_state", live_rel, "exists", True)
        state_text_live = common.read_worktree(live_path) or ""
        if declared_version:
            record(
                "live state names the version",
                declared_version,
                "yes" if declared_version in state_text_live else "no",
                declared_version in state_text_live,
                "WARN",
            )
    elif live_path.exists():
        record("file live_state", live_rel, "not a file", False)
    else:
        record("file live_state", live_rel, "missing (local, ignored)", False, "WARN")

    # 3. STATE.md schema: if the file exists, the table header is required
    state_rows_by_line = None
    state_path = repo.toplevel / state_rel
    state_text = None
    if state_path.exists() or state_path.is_symlink():
        if common.is_reparse(state_path) or not state_path.is_file():
            record(
                state_rel,
                "regular file inside the root",
                "link, junction or non-regular file",
                False,
            )
        else:
            state_text = read_local(state_rel)
            if state_text is None:
                record(state_rel, "readable", "unreadable", False)
    if state_text is not None:
        matches = common.match_tables(state_text, HEADER_STATE)
        expected_header = "header | %s |" % " | ".join(HEADER_STATE)
        if len(matches) > 1:
            record(state_rel + ": table", expected_header, "multiple tables with expected header", False)
        elif not matches:
            record(state_rel + ": table", expected_header, "table with expected header not found", False)
        else:
            state_rows_by_line = {number: cells for number, cells in matches[0]}
            record(state_rel + ": table", expected_header, "valid", True)

    # 4. registries
    texts = {}
    for name, rel in (
        ("claims", claims_rel),
        ("negatives", negatives_rel),
        ("probes", probes_rel),
    ):
        text = read_local(rel)
        texts[name] = text
        if text is None:
            record("file %s" % rel, rel, "missing", False)
        else:
            record("file %s" % rel, rel, "exists", True)
    claims_text = texts["claims"]
    negatives_text = texts["negatives"]
    probes_text = texts["probes"]

    claim_rows = []
    claim_by_canon = {}
    if claims_text is not None:
        matches = common.match_tables(claims_text, HEADER_CLAIMS)
        expected_header = "header | %s |" % " | ".join(HEADER_CLAIMS)
        if len(matches) > 1:
            record(claims_rel + ": table", expected_header, "multiple tables with expected header", False)
        elif not matches:
            record(claims_rel + ": table", expected_header, "table with expected header not found", False)
        else:
            claim_table = matches[0]
            if not claim_table:
                record(claims_rel + ": rows", ">= 1", "0 (allowed on day zero)", False, "WARN")
            for number, cells in claim_table:
                if len(cells) != len(HEADER_CLAIMS):
                    record(
                        "%s:%d" % (claims_rel, number),
                        "%d cells" % len(HEADER_CLAIMS),
                        "%d cells" % len(cells),
                        False,
                    )
                    continue
                claim_id, claim_text, status, date, source, _notes = cells
                problems = []
                canon = canonical_id(claim_id, "C")
                if canon is None:
                    problems.append(("id %r" % claim_id, "C-<number>", "invalid format"))
                if not claim_text:
                    problems.append(("claim", "not empty", "empty"))
                if status not in CLAIM_STATUSES:
                    problems.append(
                        (
                            "status",
                            "one of: " + ", ".join(CLAIM_STATUSES),
                            status or "empty",
                        )
                    )
                if not common.iso_date(date):
                    problems.append(("date", "YYYY-MM-DD", date or "empty"))
                if canon is not None and canon in claim_by_canon:
                    problems.append(
                        ("unique id", "unique id", "duplicate %s" % claim_id)
                    )
                for field, expected, found in problems:
                    record(
                        "%s:%d %s" % (claims_rel, number, field),
                        expected,
                        found,
                        False,
                    )
                info = {
                    "number": number,
                    "id": claim_id,
                    "canon": canon,
                    "claim": claim_text,
                    "status": status,
                    "source": source,
                    "ok": not problems,
                }
                if canon is not None and canon not in claim_by_canon:
                    claim_by_canon[canon] = info
                claim_rows.append(info)

    negative_rows = []
    negative_by_canon = {}
    if negatives_text is not None:
        matches = common.match_tables(negatives_text, HEADER_NEGATIVES)
        expected_header = "header | %s |" % " | ".join(HEADER_NEGATIVES)
        if len(matches) > 1:
            record(negatives_rel + ": table", expected_header, "multiple tables with expected header", False)
        elif not matches:
            record(negatives_rel + ": table", expected_header, "table with expected header not found", False)
        else:
            negative_table = matches[0]
            for number, cells in negative_table:
                if len(cells) != len(HEADER_NEGATIVES):
                    record(
                        "%s:%d" % (negatives_rel, number),
                        "%d cells" % len(HEADER_NEGATIVES),
                        "%d cells" % len(cells),
                        False,
                    )
                    continue
                negative_id, what_died, evidence, why_died, date = cells
                problems = []
                canon = canonical_id(negative_id, "N")
                if canon is None:
                    problems.append(("id %r" % negative_id, "N-<number>", "invalid format"))
                if not what_died:
                    problems.append(("what died", "not empty", "empty"))
                if not evidence.strip():
                    problems.append(("evidence", "path or ext pointer", "empty"))
                if not why_died:
                    problems.append(("why it died", "not empty", "empty"))
                if not common.iso_date(date):
                    problems.append(("date", "YYYY-MM-DD", date or "empty"))
                if canon is not None and canon in negative_by_canon:
                    problems.append(
                        ("unique id", "unique id", "duplicate %s" % negative_id)
                    )
                for field, expected, found in problems:
                    record(
                        "%s:%d %s" % (negatives_rel, number, field),
                        expected,
                        found,
                        False,
                    )
                info = {
                    "number": number,
                    "id": negative_id,
                    "canon": canon,
                    "evidence": evidence,
                    "ok": not problems,
                }
                if canon is not None and canon not in negative_by_canon:
                    negative_by_canon[canon] = info
                negative_rows.append(info)

    probe_rows = []
    probe_by_canon = {}
    if probes_text is not None:
        matches = common.match_tables(probes_text, HEADER_PROBES)
        expected_header = "header | %s |" % " | ".join(HEADER_PROBES)
        if len(matches) > 1:
            record(probes_rel + ": table", expected_header, "multiple tables with expected header", False)
        elif not matches:
            record(probes_rel + ": table", expected_header, "table with expected header not found", False)
        else:
            probe_table = matches[0]
            for number, cells in probe_table:
                if len(cells) != len(HEADER_PROBES):
                    record(
                        "%s:%d" % (probes_rel, number),
                        "%d cells" % len(HEADER_PROBES),
                        "%d cells" % len(cells),
                        False,
                    )
                    continue
                (
                    probe_id,
                    question,
                    claim,
                    gate,
                    kill,
                    budget,
                    status,
                    outcome,
                ) = cells
                problems = []
                canon = canonical_id(probe_id, "P")
                if canon is None:
                    problems.append(("id %r" % probe_id, "P-<number>", "invalid format"))
                if not question:
                    problems.append(("question", "not empty", "empty"))
                claim_canon = canonical_id(claim.strip(), "C")
                if claim_canon is None or claim_canon not in claim_by_canon:
                    problems.append(
                        ("claim", "C-xx existing in QCLAIMS.md", claim or "empty")
                    )
                for field_name, value in (("gate", gate), ("kill", kill), ("budget", budget)):
                    if not value or value.strip() in PLACEHOLDERS:
                        problems.append(
                            (field_name, "required and not —", value or "empty")
                        )
                if status not in PROBE_STATUSES:
                    problems.append(
                        (
                            "status",
                            "one of: " + ", ".join(PROBE_STATUSES),
                            status or "empty",
                        )
                    )
                if canon is not None and canon in probe_by_canon:
                    problems.append(
                        ("unique id", "unique id", "duplicate %s" % probe_id)
                    )
                for field, expected, found in problems:
                    record(
                        "%s:%d %s" % (probes_rel, number, field),
                        expected,
                        found,
                        False,
                    )
                info = {
                    "number": number,
                    "id": probe_id,
                    "canon": canon,
                    "claim_canon": claim_canon,
                    "status": status,
                    "outcome": outcome,
                    "ok": not problems,
                }
                if canon is not None and canon not in probe_by_canon:
                    probe_by_canon[canon] = info
                probe_rows.append(info)

    registry_basenames = {
        rel.rsplit("/", 1)[-1].lower()
        for rel in (project_rel, claims_rel, negatives_rel, probes_rel)
    }
    state_basename = state_rel.rsplit("/", 1)[-1].lower()

    def resolve_token(token, role):
        raw = token.strip()
        if raw[:4].lower() == "ext:":
            body = raw[4:].strip()
            if EXT_RE.fullmatch(body) and body:
                if role == "probe:passed":
                    return False, "ext", "probe outcome must be a path or STATE.md:line"
                return True, "ext", body
            return (
                False,
                "ext",
                "invalid ext format (expected arXiv:id, DOI:10.x/y or http(s) URL)",
            )
        if ID_PATTERNS["C"].match(raw):
            return False, "C", "C-xx is not a source pointer"
        if ID_PATTERNS["N"].match(raw) or ID_PATTERNS["P"].match(raw):
            if role == "negative":
                return False, "id", "ID pointers are not allowed in negative evidence"
            if role == "probe:passed":
                return False, "id", "probe outcome must be a path or STATE.md:line"
            letter = "N" if raw.startswith("N-") else "P"
            canon = canonical_id(raw, letter)
            if letter == "N":
                if canon in negative_by_canon:
                    return True, "N", canon
                return False, "N", "N not defined in QNEGATIVES.md"
            if canon in probe_by_canon:
                return True, "P", canon
            return False, "P", "P not defined in QPROBES.md"
        path_part, line = raw, None
        if ":" in raw:
            base, tail = raw.rsplit(":", 1)
            if tail.isdecimal():
                path_part, line = base, int(tail)
        rel, error = common.validate_relative(repo.toplevel, path_part)
        if error:
            return False, "path", error
        base_name = rel.rsplit("/", 1)[-1].lower()
        if base_name == state_basename:
            if rel.lower() != state_rel.lower():
                return False, "state", "%s must be the root %s" % (state_rel, state_rel)
            if role not in ("claim:numerical-evidence", "probe:passed"):
                return (
                    False,
                    "state",
                    "%s is only allowed for numerical-evidence or probe outcomes"
                    % state_rel,
                )
            if line is None:
                return False, "state", "%s pointer requires :line" % state_rel
            if state_rows_by_line is None:
                return False, "state", "%s table is missing or invalid" % state_rel
            cells = state_rows_by_line.get(line)
            if cells is None:
                return (
                    False,
                    "state",
                    "not a %s data row (header, separator or other line)" % state_rel,
                )
            if len(cells) != len(HEADER_STATE):
                return (
                    False,
                    "state",
                    "%s row must have %d cells" % (state_rel, len(HEADER_STATE)),
                )
            what, value, date, source, configuration = cells
            if not common.iso_date(date):
                return False, "state", "%s row date is not ISO" % state_rel
            if not re.search(r"\d", value):
                return False, "state", "%s row value has no digit" % state_rel
            for field_name, field_value in (
                ("what", what),
                ("source", source),
                ("configuration", configuration),
            ):
                if not field_value.strip() or field_value.strip() in PLACEHOLDERS:
                    return (
                        False,
                        "state",
                        "%s row %s is empty" % (state_rel, field_name),
                    )
            return True, "state", (rel, line, cells)
        if base_name in registry_basenames:
            return False, "registry", "registry files cannot be cited as evidence"
        if staged:
            fact_text = gitops.read_index_file(repo, rel)
            if fact_text is None:
                return False, "path", "missing from the staged index"
        else:
            fact_text = common.read_worktree(repo.toplevel / rel)
            if fact_text is None:
                return False, "path", "file missing"
            if in_git and not gitops.is_tracked(repo, rel):
                return False, "path", "file not tracked in git"
        if not fact_text.strip():
            return False, "path", "empty file"
        if line is not None:
            lines = fact_text.splitlines()
            if line < 1 or line > len(lines):
                return (
                    False,
                    "path",
                    "line %d out of range 1..%d" % (line, len(lines)),
                )
            ok_line, why = usable_line(lines[line - 1])
            if not ok_line:
                return False, "path", why
        elif role in ("claim:proved", "probe:passed") and not substantial(fact_text):
            return False, "path", "file content is not substantial"
        return True, "path", (rel, line)

    # 4b. CLAIMS sources and status rules
    for info in claim_rows:
        number = info["number"]
        status = info["status"]
        cell = info["source"]
        stripped = cell.strip()
        tokens = tokenize(cell)
        valid = []
        ok = info["ok"]
        if not stripped:
            if status != "open":
                record(
                    "%s:%d source" % (claims_rel, number),
                    "source not empty",
                    "empty",
                    False,
                )
                ok = False
        elif stripped in PLACEHOLDERS:
            if status != "open":
                record(
                    "%s:%d source" % (claims_rel, number),
                    "source required for %s" % (status or "empty status"),
                    stripped,
                    False,
                )
                ok = False
        else:
            for token in tokens:
                if is_placeholder(token):
                    record(
                        "%s:%d source" % (claims_rel, number),
                        "— only if open and alone",
                        cell,
                        False,
                    )
                    ok = False
                    continue
                token_ok, kind, detail = resolve_token(token, "claim:%s" % status)
                if not token_ok:
                    record(
                        "%s:%d source %s" % (claims_rel, number, token),
                        "pointer that resolves",
                        detail,
                        False,
                    )
                    ok = False
                else:
                    valid.append((token, kind, detail))

        if status == "proved":
            if not any(kind in ("path", "ext") for _t, kind, _d in valid):
                record(
                    "%s:%d proved rule" % (claims_rel, number),
                    "path[:line] or ext:",
                    cell or "empty",
                    False,
                )
                ok = False
        elif status == "conditional":
            if not valid:
                record(
                    "%s:%d conditional rule" % (claims_rel, number),
                    "at least one pointer",
                    cell or "empty",
                    False,
                )
                ok = False
        elif status == "numerical-evidence":
            has_probe = False
            for _token, kind, detail in valid:
                if kind == "P":
                    probe = probe_by_canon.get(detail)
                    if (
                        probe
                        and probe.get("status") == "passed"
                        and probe.get("claim_canon") == info["canon"]
                    ):
                        has_probe = True
            has_state = any(kind == "state" for _t, kind, _d in valid)
            if not has_probe:
                record(
                    "%s:%d numerical-evidence rule" % (claims_rel, number),
                    "P-xx passed for this claim",
                    cell or "empty",
                    False,
                )
                ok = False
            if not has_state:
                record(
                    "%s:%d numerical-evidence rule" % (claims_rel, number),
                    "%s:line data row" % state_rel,
                    cell or "empty",
                    False,
                )
                ok = False
        elif status == "refuted":
            cited_negatives = [
                detail for _t, kind, detail in valid if kind == "N"
            ]
            if not cited_negatives:
                record(
                    "%s:%d refuted rule" % (claims_rel, number),
                    "an existing N-xx",
                    cell or "empty",
                    False,
                )
                ok = False
            for negative_canon in cited_negatives:
                negative = negative_by_canon.get(negative_canon)
                if not negative:
                    continue
                evidence_text = negative["evidence"]
                bad = False
                if "qclaims.md" in evidence_text.lower():
                    bad = True
                for letter, digits in REF_NC.findall(evidence_text):
                    if canonical_id("%s-%s" % (letter, digits), letter) == info["canon"]:
                        bad = True
                    else:
                        bad = True
                if bad:
                    record(
                        "%s:%d refuted rule" % (claims_rel, number),
                        "N evidence free of registry references, this claim and other N/C ids",
                        evidence_text or "empty",
                        False,
                    )
                    ok = False
        info["ok"] = ok
        info["valid"] = valid

    # 5b. NEGATIVES evidence
    for info in negative_rows:
        number = info["number"]
        cell = info["evidence"].strip()
        ok = info["ok"]
        if cell:
            if REF_NC.search(cell):
                record(
                    "%s:%d evidence" % (negatives_rel, number),
                    "no N-xx or C-xx citations",
                    cell,
                    False,
                )
                ok = False
            tokens = tokenize(cell)
            valid_pointer = False
            for token in tokens:
                if is_placeholder(token):
                    record(
                        "%s:%d evidence" % (negatives_rel, number),
                        "pointer(s) (not —)",
                        token,
                        False,
                    )
                    ok = False
                    continue
                token_ok, kind, detail = resolve_token(token, "negative")
                if not token_ok:
                    record(
                        "%s:%d evidence %s" % (negatives_rel, number, token),
                        "path or ext pointer",
                        detail,
                        False,
                    )
                    ok = False
                elif kind in ("path", "ext"):
                    valid_pointer = True
            if not valid_pointer:
                record(
                    "%s:%d evidence" % (negatives_rel, number),
                    "at least one path or ext pointer",
                    cell,
                    False,
                )
                ok = False
        info["ok"] = ok

    # 6b. PROBES outcomes
    for info in probe_rows:
        number = info["number"]
        status = info["status"]
        cell = info["outcome"].strip()
        tokens = tokenize(cell)
        ok = info["ok"]
        if status in ("planned", "in-progress"):
            if cell and cell not in PLACEHOLDERS:
                record(
                    "%s:%d outcome" % (probes_rel, number),
                    "empty or — until the probe is closed",
                    cell,
                    False,
                )
                ok = False
        elif status == "withdrawn":
            if not cell or cell in PLACEHOLDERS:
                record(
                    "%s:%d outcome" % (probes_rel, number),
                    "reason in one line",
                    cell or "empty",
                    False,
                )
                ok = False
        elif status == "passed":
            if not cell or cell in PLACEHOLDERS or not tokens:
                record(
                    "%s:%d outcome" % (probes_rel, number),
                    "pointer to a substantial path or %s:line" % state_rel,
                    cell or "empty",
                    False,
                )
                ok = False
            else:
                valid_pointer = False
                for token in tokens:
                    if is_placeholder(token):
                        record(
                            "%s:%d outcome" % (probes_rel, number),
                            "pointer that resolves (not —)",
                            token,
                            False,
                        )
                        ok = False
                        continue
                    token_ok, kind, detail = resolve_token(token, "probe:passed")
                    if not token_ok:
                        record(
                            "%s:%d outcome %s" % (probes_rel, number, token),
                            "pointer that resolves",
                            detail,
                            False,
                        )
                        ok = False
                    elif kind in ("path", "state"):
                        valid_pointer = True
                if not valid_pointer:
                    record(
                        "%s:%d outcome" % (probes_rel, number),
                        "pointer to a substantial path or %s:line" % state_rel,
                        cell,
                        False,
                    )
                    ok = False
        elif status == "killed":
            if not cell or cell in PLACEHOLDERS:
                record(
                    "%s:%d outcome" % (probes_rel, number),
                    "cites an existing N-xx",
                    cell or "empty",
                    False,
                )
                ok = False
            else:
                found_ids = REF_N.findall(cell)
                if not found_ids:
                    record(
                        "%s:%d outcome" % (probes_rel, number),
                        "cites at least one existing N-xx",
                        cell,
                        False,
                    )
                    ok = False
                for negative_id in found_ids:
                    canon = canonical_id(negative_id, "N")
                    if canon not in negative_by_canon:
                        record(
                            "%s:%d outcome" % (probes_rel, number),
                            "N-xx existing in QNEGATIVES.md",
                            "%s not defined" % negative_id,
                            False,
                        )
                        ok = False
        info["ok"] = ok

    # 7. leak guard: exact resolved layer path set, case-insensitive against the index
    leaks = layer.leaked_layer_paths(repo, mapping)
    for tracked in leaks:
        record(
            "layer path tracked (%s)" % tracked,
            "not tracked/staged",
            "tracked",
            False,
        )

    width = max(len(entry[0]) for entry in rows) + 2 if rows else 2
    failed = 0
    for name, expected, found, status in rows:
        if status == "FAIL":
            failed += 1
        emit(
            "%-4s %-*s expected: %-28s found: %s"
            % (status, width, name, expected, found)
        )
    emit("")
    if failed:
        emit(
            "%d checks failed: the declared memory does not match the repo."
            % failed
        )
        return 1
    emit(
        "memory consistent: %s and registries match (skeleton only)."
        % project_rel
    )
    return 0
