"""Single names table, markers and collision resolution for qp."""

from __future__ import annotations

import json
import re
from pathlib import Path

PROTOCOL_QDEV = "QDev-1"
PROTOCOL_QHPC = "QHPC-1"
PROTOCOL_QMATH = "QMath-1"

FAMILY_PROTOCOLS = {
    "qdev": PROTOCOL_QDEV,
    "qhpc": PROTOCOL_QHPC,
    "qmath": PROTOCOL_QMATH,
}

FAMILY_CONTRACTS = {
    "qdev": "QDEVhandoff.md",
    "qhpc": "QHPChandoff.md",
    "qmath": "QMATHhandoff.md",
}

# Logical name -> default physical path.
NAME_TABLE = {
    "agents": "QAGENTS.md",
    "project": "QPROJECT.json",
    "version_file": "QVERSION",
    "live_state": "QHANDOFF.md",
    "contract": "QDEVhandoff.md",
    "state": "QSTATE.md",
    "bugs": "QBUGS.md",
    "claims": "QCLAIMS.md",
    "negatives": "QNEGATIVES.md",
    "probes": "QPROBES.md",
    "measure": "QMEASURE.json",
    "bench_dir": "Qbench",
    "bench": "Qbench/qbench.json",
}

# Keys resolved for every layer of a family, before extensions are added.
BASE_KEYS = {
    "qdev": (
        "agents",
        "project",
        "version_file",
        "live_state",
        "contract",
        "state",
    ),
    "qhpc": (
        "agents",
        "project",
        "version_file",
        "live_state",
        "contract",
        "state",
    ),
    "qmath": (
        "agents",
        "project",
        "version_file",
        "live_state",
        "contract",
        "state",
        "claims",
        "negatives",
        "probes",
    ),
}

# Display/order of all logical names; a mapping only holds its own keys.
ACTIVE_KEYS = (
    "agents",
    "project",
    "version_file",
    "live_state",
    "contract",
    "state",
    "claims",
    "negatives",
    "probes",
    "bugs",
    "measure",
    "bench_dir",
    "bench",
)

DIRECTORY_KEYS = {"bench_dir"}

JSON_PROTOCOLS = {
    "project": None,
    "measure": "QMeasure-1",
    "bench": "QBench-1",
}

EXTENSIONS = ("qdebug", "qmeasure", "qbench")

EXTENSION_PROTOCOLS = {
    "qdebug": "QDebug-1",
    "qmeasure": "QMeasure-1",
    "qbench": "QBench-1",
}

EXTENSION_CORES = {
    "qdebug": (PROTOCOL_QDEV, PROTOCOL_QHPC, PROTOCOL_QMATH),
    "qmeasure": (PROTOCOL_QDEV, PROTOCOL_QHPC),
    "qbench": (PROTOCOL_QDEV, PROTOCOL_QHPC, PROTOCOL_QMATH),
}

BENCH_ENTRY_FILES = ("baseline.json", "candidate.json", "comparison.json")

EXTENSION_TARGETS = {
    "qdebug": ("bugs",),
    "qmeasure": ("measure",),
    "qbench": ("bench_dir", "bench"),
}


def base_keys(family):
    return BASE_KEYS.get(family, ())


def installed_extensions(paths):
    """Extensions whose target keys are all present in a mapping."""
    if not isinstance(paths, dict):
        return []
    installed = []
    for extension in EXTENSIONS:
        targets = EXTENSION_TARGETS[extension]
        if all(key in paths for key in targets):
            installed.append(extension)
    return installed


def incomplete_extensions(paths):
    """Extensions with only part of their target keys in a mapping."""
    if not isinstance(paths, dict):
        return []
    incomplete = []
    for extension in EXTENSIONS:
        targets = EXTENSION_TARGETS[extension]
        present = [key for key in targets if key in paths]
        if present and len(present) != len(targets):
            incomplete.append(extension)
    return incomplete


def default_path(logical, family="qdev"):
    if logical == "contract":
        return FAMILY_CONTRACTS[family]
    return NAME_TABLE[logical]


def marker_for(logical, protocol):
    if logical == "bugs":
        return "<!-- QDebug-1 -->"
    if logical in ("claims", "negatives", "probes"):
        return "<!-- QMath-1:%s -->" % logical
    if logical in ("agents", "live_state", "contract", "state"):
        return "<!-- %s:%s -->" % (protocol, logical)
    return None


def safe_relative(value):
    """Return a normalized relative POSIX path or None if unsafe."""
    if not isinstance(value, str) or not value or not value.strip():
        return None
    if value != value.strip():
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return None
    if value.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", value):
        return None
    raw_parts = re.split(r"[\\/]", value)
    if any(part == ".." for part in raw_parts):
        return None
    parts = [part for part in raw_parts if part not in ("", ".")]
    if not parts:
        return None
    if parts[0].lower() == ".git":
        return None
    for part in parts:
        if part.endswith(".") or part.endswith(" "):
            return None
        if part in ("", "."):
            return None
    return "/".join(parts)


def prepend_q(path):
    """Prepend another Q to the basename of a relative path."""
    parts = path.split("/")
    parts[-1] = "Q" + parts[-1]
    return "/".join(parts)


def _json_protocol(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    value = data.get("protocol")
    return value if isinstance(value, str) else None


def is_owned(path, logical, family, protocol):
    """True when an existing path carries this protocol's marker/ownership."""
    path = Path(path)
    try:
        if not path.is_file():
            return False
    except OSError:
        return False
    if logical == "contract":
        # The contract may be authored before qp init and carries no marker.
        return True
    if logical == "version_file":
        return True
    if logical in JSON_PROTOCOLS:
        expected = JSON_PROTOCOLS[logical]
        if expected is None:
            expected = protocol
        return _json_protocol(path) == expected
    marker = marker_for(logical, protocol)
    if marker is None:
        return False
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return False
    return marker in text
