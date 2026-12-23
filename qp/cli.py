"""Command line interface for qp."""

from __future__ import annotations

import argparse
import re
import sys

from . import __version__
from . import gitops
from . import hook
from . import layer
from . import names
from . import prove
from . import report
from .checks import runner
from .data import read_text as read_data_text


def build_parser():
    parser = argparse.ArgumentParser(
        prog="qp",
        description=(
            "Local work protocol engine for repositories. The qp layer lives "
            "in ignored local files; nothing enters git."
        ),
        epilog=(
            "Note: git clean -fdx/-fdX removes the ignored local layer; the mirror "
            "under <gitdir>/qprotocol/layer/ keeps a copy. Use `qp restore` to "
            "bring missing layer files back."
        ),
    )
    parser.add_argument(
        "--version", action="version", version="qp %s" % __version__
    )
    sub = parser.add_subparsers(dest="command")

    p_init = sub.add_parser(
        "init", help="create or repair the local protocol layer"
    )
    p_init.add_argument(
        "family",
        nargs="?",
        help="family: qdev, qhpc or qmath; omit in a terminal for the interactive menu",
    )
    p_init.add_argument("--name", help="project name (default: repository folder name)")
    p_init.add_argument(
        "--dry-run", action="store_true", help="print the plan; write nothing"
    )
    p_init.add_argument(
        "--interactive",
        "-i",
        action="store_true",
        help="force the interactive family and sub-protocol menu (reads stdin)",
    )

    p_add = sub.add_parser("add", help="add a protocol extension")
    p_add.add_argument("extension", help="extension: qdebug, qmeasure or qbench")
    p_add.add_argument(
        "--dry-run", action="store_true", help="print the plan; write nothing"
    )

    p_check = sub.add_parser(
        "check", help="verify the declared state (working tree or staged index)"
    )
    p_check.add_argument(
        "--staged",
        action="store_true",
        help="read project facts from the git index and declarations from the working tree",
    )

    p_prove = sub.add_parser(
        "prove",
        help="run declared criteria and record a proof, or run an ad-hoc command",
    )
    p_prove.add_argument(
        "cmd",
        nargs=argparse.REMAINDER,
        help="ad-hoc command and arguments after `--`",
    )

    p_report = sub.add_parser(
        "report",
        help="read-only report of staged changes, criteria, proof, scope and leak",
    )
    p_report.add_argument(
        "--staged",
        action="store_true",
        help="compare the index against HEAD (the only supported mode)",
    )

    sub.add_parser(
        "verify", help="check installation integrity (layer, ignore, hook, state)"
    )
    sub.add_parser("status", help="read-only summary of the local layer")

    p_uninstall = sub.add_parser(
        "uninstall", help="remove this worktree's local layer"
    )
    p_uninstall.add_argument(
        "--force", action="store_true", help="remove without a TTY confirmation"
    )

    sub.add_parser("restore", help="restore missing layer files from the mirror")

    p_hook = sub.add_parser("hook", help="internal hook entry points")
    p_hook.add_argument("hook_name", help="hook name (pre-commit)")

    p_prompt = sub.add_parser(
        "prompt", help="print the contract prompt for a family"
    )
    p_prompt.add_argument("family", help="family: qdev, qhpc or qmath")

    sub.add_parser("help", help="show this help message")
    return parser


def _require_repo(parser, command):
    repo = gitops.find_repo()
    if repo is None:
        print(
            "qp %s: not inside a git work tree" % command, file=sys.stderr
        )
        return None
    return repo


FAMILY_LABELS = (
    ("1", "qdev", "general software repositories"),
    ("2", "qhpc", "GPU / HPC repositories"),
    ("3", "qmath", "mathematical and theoretical research repositories"),
)

EXTENSION_LABELS = {
    "qdebug": "defect cycle (QBUGS.md)",
    "qmeasure": "measurement provenance (QSTATE.md, QMEASURE.json)",
    "qbench": "benchmark declaration and coherence (Qbench/)",
}


def _stdin_tty():
    try:
        return bool(layer._stdin_is_tty())
    except (AttributeError, ValueError, OSError):
        return False


def _read_line(prompt):
    sys.stdout.write(prompt)
    sys.stdout.flush()
    line = sys.stdin.readline()
    if line == "":
        return None
    return line.strip()


def _compatible_extensions(family):
    protocol = names.FAMILY_PROTOCOLS[family]
    return [ext for ext in names.EXTENSIONS if protocol in names.EXTENSION_CORES[ext]]


def _choose_family():
    print("Q-PROTOKOL — choose a family:")
    for number, family, label in FAMILY_LABELS:
        print("  %s  %-5s %s" % (number, family, label))
    print("  x  cancel")
    mapping = {number: family for number, family, _label in FAMILY_LABELS}
    for _attempt in range(10):
        raw = _read_line("choose 1-3 (x to cancel): ")
        if raw is None:
            print("\nqp init: no input; cancelled", file=sys.stderr)
            return None
        token = raw.lower()
        if token in ("x", "quit", "exit"):
            return ""
        if token in mapping:
            return mapping[token]
        if token in names.FAMILY_PROTOCOLS:
            return token
        print("invalid choice; enter 1, 2, 3, a family name or x")
    print("qp init: no valid choice; cancelled", file=sys.stderr)
    return None


def _choose_extensions(family, installed):
    available = _compatible_extensions(family)
    print()
    print("%s — install sub-protocols (optional):" % family)
    if family == "qmath":
        print("  (QMeasure is not available for QMath: the core validates its own QSTATE.md rows)")
    for index, ext in enumerate(available, 1):
        suffix = " [installed]" if ext in installed else ""
        print("  %d  %-8s %s%s" % (index, ext, EXTENSION_LABELS.get(ext, ""), suffix))
    print("  q  install all compatible")
    print("  0  none (core only)")
    print("  x  cancel")
    for _attempt in range(10):
        raw = _read_line("pick numbers (e.g. 1 or 1,3), q, 0 or x: ")
        if raw is None:
            print("\nqp init: no input; cancelled", file=sys.stderr)
            return None
        token = raw.strip().lower()
        if token in ("x", "quit", "exit"):
            return "cancel"
        if token in ("q", "a", "all", "q install all"):
            return list(available)
        if token in ("0", "n", "none", "-"):
            return []
        parts = [p for p in re.split(r"[\s,]+", token) if p]
        chosen = []
        bad = False
        for part in parts:
            if part in available:
                ext = part
            elif part in names.EXTENSIONS:
                bad = True
                break
            elif part.isdigit():
                number = int(part)
                if number < 1 or number > len(available):
                    bad = True
                    break
                ext = available[number - 1]
            else:
                bad = True
                break
            if ext not in chosen:
                chosen.append(ext)
        if not bad and chosen:
            return [ext for ext in available if ext in chosen]
        print("invalid choice; enter numbers 1-%d, q, 0 or x" % len(available))
    print("qp init: no valid choice; cancelled", file=sys.stderr)
    return None


def _interactive_init(repo, args):
    mapping = None
    try:
        mapping = layer.load_mapping(repo, missing_ok=True)
    except layer.LayerError:
        mapping = None
    family = None
    if args.family is not None:
        family = str(args.family).lower()
        if family not in names.FAMILY_PROTOCOLS:
            print("qp init: unknown family %r" % args.family, file=sys.stderr)
            return 2
    installed = []
    existing_family = None
    if isinstance(mapping, dict) and mapping.get("family") in names.FAMILY_PROTOCOLS:
        existing_family = mapping["family"]
        if family is not None and family != existing_family:
            print(
                "qp init: layer already installed for family %s; one memory core per repository"
                % existing_family,
                file=sys.stderr,
            )
            return 2
        if family is None:
            family = existing_family
            installed = names.installed_extensions(layer.mapping_paths(mapping))
            print(
                "qp init: layer already installed — family %s (%s)"
                % (family, mapping.get("protocol", ""))
            )
            print("one memory core per clone; to change family run: qp uninstall --force")
    if family is None:
        selected = _choose_family()
        if selected is None:
            return 2
        if selected == "":
            print("cancelled; nothing written")
            return 0
        family = selected
    extensions = _choose_extensions(family, installed)
    if extensions is None:
        return 2
    if extensions == "cancel":
        print("cancelled; nothing written")
        return 0
    print()
    if extensions:
        print("selected: family %s; sub-protocols: %s" % (family, ", ".join(extensions)))
    else:
        print("selected: family %s; no sub-protocols" % family)
    name = args.name if args.name is not None else repo.toplevel.name
    dry_run = bool(getattr(args, "dry_run", False))
    try:
        result = layer.init_family(repo, family, name, dry_run=dry_run)
    except layer.LayerError as exc:
        print("qp init: %s" % exc, file=sys.stderr)
        return exc.code
    if result:
        return result
    if dry_run:
        if extensions:
            print("dry-run: would add after init: %s" % ", ".join(extensions))
        return 0
    for ext in extensions:
        try:
            result = layer.add_extension(repo, ext)
        except layer.LayerError as exc:
            print("qp add: %s" % exc, file=sys.stderr)
            return exc.code
        if result:
            return result
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command
    if command is None:
        parser.print_help(sys.stderr)
        return 2
    if command == "help":
        parser.print_help(sys.stdout)
        return 0

    if command == "prompt":
        family = str(args.family).lower()
        if family not in names.FAMILY_PROTOCOLS:
            print("qp prompt: unknown family %r" % args.family, file=sys.stderr)
            return 2
        text = read_data_text("%s/prompt.txt" % family)
        sys.stdout.write(text if text.endswith("\n") else text + "\n")
        return 0

    if command == "add":
        extension = str(args.extension).lower()
        if extension not in names.EXTENSIONS:
            print("qp add: unknown extension %r" % args.extension, file=sys.stderr)
            return 2
        repo = _require_repo(parser, "add")
        if repo is None:
            return 2
        try:
            return layer.add_extension(
                repo, extension, dry_run=bool(args.dry_run)
            )
        except layer.LayerError as exc:
            print("qp add: %s" % exc, file=sys.stderr)
            return exc.code

    if command == "init":
        family = None
        if args.family is not None:
            family = str(args.family).lower()
            if family not in names.FAMILY_PROTOCOLS:
                print("qp init: unknown family %r" % args.family, file=sys.stderr)
                return 2
        if family is None and not args.interactive and not _stdin_tty():
            print(
                "qp init: choose a family: qp init qdev | qp init qhpc | qp init qmath",
                file=sys.stderr,
            )
            print(
                "run qp init in a terminal without a family for the menu (or pass --interactive)",
                file=sys.stderr,
            )
            return 2
        repo = _require_repo(parser, "init")
        if repo is None:
            return 2
        if args.interactive or (family is None and _stdin_tty()):
            return _interactive_init(repo, args)
        name = args.name if args.name is not None else repo.toplevel.name
        try:
            return layer.init_family(
                repo, family, name, dry_run=bool(args.dry_run)
            )
        except layer.LayerError as exc:
            print("qp init: %s" % exc, file=sys.stderr)
            return exc.code

    if command == "check":
        repo = _require_repo(parser, "check")
        if repo is None:
            return 2
        return runner.run_checks(repo, staged=bool(args.staged))

    if command == "prove":
        repo = _require_repo(parser, "prove")
        if repo is None:
            return 2
        try:
            return prove.run_prove(repo, list(args.cmd or []))
        except prove.ProveError as exc:
            print("qp prove: %s" % exc.message, file=sys.stderr)
            return exc.code

    if command == "report":
        repo = _require_repo(parser, "report")
        if repo is None:
            return 2
        try:
            return report.run_report(repo, staged=bool(args.staged))
        except report.ReportError as exc:
            print("qp report: %s" % exc.message, file=sys.stderr)
            return exc.code

    if command == "verify":
        repo = _require_repo(parser, "verify")
        if repo is None:
            return 2
        try:
            return layer.verify(repo)
        except layer.LayerError as exc:
            print("qp verify: %s" % exc, file=sys.stderr)
            return exc.code

    if command == "status":
        repo = _require_repo(parser, "status")
        if repo is None:
            return 2
        try:
            return layer.status(repo)
        except layer.LayerError as exc:
            print("qp status: %s" % exc, file=sys.stderr)
            return exc.code

    if command == "uninstall":
        repo = _require_repo(parser, "uninstall")
        if repo is None:
            return 2
        try:
            return layer.uninstall(repo, force=bool(args.force))
        except layer.LayerError as exc:
            print("qp uninstall: %s" % exc, file=sys.stderr)
            return exc.code

    if command == "restore":
        repo = _require_repo(parser, "restore")
        if repo is None:
            return 2
        try:
            return layer.restore(repo)
        except layer.LayerError as exc:
            print("qp restore: %s" % exc, file=sys.stderr)
            return exc.code

    if command == "hook":
        hook_name = str(args.hook_name)
        if hook_name != "pre-commit":
            print("qp hook: unknown hook %r" % args.hook_name, file=sys.stderr)
            return 2
        return hook.run_hook_pre_commit()

    print("qp: unknown command %r" % command, file=sys.stderr)
    return 2
