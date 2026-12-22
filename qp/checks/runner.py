"""Dispatch qp check across the family core and installed extensions."""

from __future__ import annotations

import sys

from .. import layer
from .. import names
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


def run_checks(repo, staged=False, out=None, refresh=True):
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
    codes = [
        CORE_CHECKS[family](repo, staged=staged, out=out, refresh=refresh)
    ]
    installed = names.installed_extensions(paths)
    for extension in names.EXTENSIONS:
        if extension not in installed:
            continue
        codes.append(EXTENSION_CHECKS[extension](repo, staged=staged, out=out))
    if 2 in codes:
        return 2
    if 1 in codes:
        return 1
    return 0
