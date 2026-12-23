"""Dispatch qp check across the family core, extensions and staged proof gate."""

from __future__ import annotations

import sys

from .. import layer
from .. import names
from .. import prove
from . import qbench
from . import qdev
from . import qdebug
from . import qmath
from . import qhpc
from . import qmeasure

CORE_CHECKS = {
    "qdev": qdev.check,
    "qhpc": qhpc.check,
    "qmath": qmath.check,
}

EXTENSION_CHECKS = {
    "qdebug": qdebug.check,
    "qmeasure": qmeasure.check,
    "qbench": qbench.check,
}


def _run_staged_gate(repo, mapping, out):
    entries = prove.staged_entries(repo)
    if not entries:
        print("OK nothing staged", file=out)
        return 0
    cfg = prove.load_criteria(repo, mapping)
    if cfg is None:
        print("WARN no criteria declared", file=out)
        return 0

    code = 0
    scope_result = prove.check_scope(cfg, entries, mapping)
    if scope_result is not None:
        for path in scope_result["out"]:
            print("FAIL out of scope %s" % path, file=out)
        if scope_result["out"]:
            print(
                "FAIL scope: %d/%d inside"
                % (scope_result["inside"], scope_result["total"]),
                file=out,
            )
            code = 1
        else:
            print(
                "OK scope: %d/%d inside"
                % (scope_result["inside"], scope_result["total"]),
                file=out,
            )

    result = prove.evaluate_criteria(repo, cfg)
    if result["record"] is None:
        for item in result["results"]:
            print(prove.failure_line(item, result), file=out)
        return 1
    criteria_ok = True
    for item in result["results"]:
        criterion = item["criterion"]
        if item["ok"]:
            print(
                "OK criterion %s: exit 0" % criterion["id"],
                file=out,
            )
        else:
            print(prove.failure_line(item, result), file=out)
            criteria_ok = False
    if criteria_ok:
        print(
            "OK criteria: %d/%d green (proof %s)"
            % (result["green"], result["total"], result["state"][:12]),
            file=out,
        )
    else:
        code = 1
    return code


def run_checks(repo, staged=False, out=None, refresh=True, heal_launcher=True):
    out = out if out is not None else sys.stdout
    try:
        mapping = layer.load_mapping(repo)
        paths = layer.mapping_paths(mapping)
    except layer.LayerError as exc:
        print("qp check: %s" % exc, file=out)
        return 2
    family = mapping.get("family")
    protocol = mapping.get("protocol")
    if family not in names.FAMILY_PROTOCOLS or protocol != names.FAMILY_PROTOCOLS[family]:
        print(
            "qp check: unsupported protocol/family (%r, %r)"
            % (family, protocol),
            file=out,
        )
        return 2
    if heal_launcher:
        try:
            layer.heal_qp_path(repo)
        except (layer.LayerError, OSError):
            pass
    codes = [
        CORE_CHECKS[family](repo, staged=staged, out=out, refresh=refresh)
    ]
    installed = names.installed_extensions(paths)
    for extension in names.EXTENSIONS:
        if extension not in installed:
            continue
        codes.append(EXTENSION_CHECKS[extension](repo, staged=staged, out=out))
    if staged:
        try:
            codes.append(_run_staged_gate(repo, mapping, out))
        except prove.ProveError as exc:
            print("qp check: %s" % exc.message, file=out)
            codes.append(exc.code)
    if 2 in codes:
        return 2
    if 1 in codes:
        return 1
    return 0
