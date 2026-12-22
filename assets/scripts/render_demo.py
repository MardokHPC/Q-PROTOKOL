#!/usr/bin/env python3
"""Regenerate the Q-PROTOKOL P1 assets from real qp output.

Outputs:
  assets/hero/hero.gif            960x480, 10 fps, 9.0 s, loop, opaque palette
  assets/hero/gate.gif            960x480, 10 fps, 11.4 s, loop, opaque palette
  assets/social/social-preview.png 1280x640, opaque RGB

Every terminal frame is drawn from commands actually executed in throwaway
repositories: qp is installed with install_qp.py into a temporary bin/data/home
(--no-agent-rules) and put first on PATH, so the command shown on screen is
the command that ran. Temporary absolute paths are sanitized to ~ and
~/demo-repo before drawing. Commit dates and git config are pinned so the
transcript and frames are deterministic.

Pillow is used only to render these images; it is not a Q-PROTOKOL dependency.
Install it into a temporary directory (never add it to pyproject.toml):

    python -m pip install --target <temp>/qp-pillow pillow
    PYTHONPATH=<temp>/qp-pillow python assets/scripts/render_demo.py

Or use a throwaway virtual environment:

    python -m venv <temp>/qp-render && <temp>/qp-render/Scripts/activate
    python -m pip install pillow
    python assets/scripts/render_demo.py
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover - guidance for a missing render-only dep
    sys.exit(
        "Pillow is required to render the assets. Install it into a temporary "
        "directory:\n  python -m pip install --target <temp>/qp-pillow pillow\n"
        "  PYTHONPATH=<temp>/qp-pillow python assets/scripts/render_demo.py"
    )

REPO_ROOT = Path(__file__).resolve().parents[2]

WIDTH, HEIGHT = 960, 480
FPS = 10
FRAME_MS = 1000 // FPS
TOP_BAR = 38
TEXT_X = 40
TEXT_Y = 48
LINE_H = 22
VISIBLE_LINES = 19
MONO_SIZE = 20

# #0B0F14 base; sharp borders, stamp amber and family accents.
BG = (11, 15, 20)
BAR_BG = (13, 19, 27)
SCAN = (9, 12, 17)
BORDER = (30, 41, 59)
CARD_BG = (15, 22, 32)
TEXT = (203, 213, 225)
BRIGHT = (248, 250, 252)
MUTED = (148, 163, 184)
DIM = (100, 116, 139)
CYAN = (103, 232, 249)
PURPLE = (196, 181, 253)
GREEN = (110, 231, 183)
RED = (248, 113, 113)
RED_SOFT = (252, 165, 165)
AMBER = (251, 191, 36)

HERO_STAMP = "LOCAL LAYER // NOTHING ENTERS GIT"
GATE_STAMP = "NO PROOF, NO COMMIT"
ANNOTATION_TEXT = "clean: no Q* files tracked"

FONT_CANDIDATES = {
    "mono": [
        "consola.ttf",
        "DejaVuSansMono.ttf",
        "LiberationMono-Regular.ttf",
    ],
    "mono_bold": [
        "consolab.ttf",
        "DejaVuSansMono-Bold.ttf",
        "LiberationMono-Bold.ttf",
    ],
    "sans": [
        "segoeui.ttf",
        "DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
    ],
    "sans_semibold": [
        "seguisb.ttf",
        "segoeuib.ttf",
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
    ],
    "sans_bold": [
        "segoeuib.ttf",
        "seguisb.ttf",
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
    ],
}


def _font_dirs():
    dirs = []
    if os.name == "nt":
        win = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
        dirs.append(Path(win) / "Fonts")
    dirs.extend(
        [
            Path("/usr/share/fonts/truetype/dejavu"),
            Path("/usr/share/fonts/truetype/liberation"),
            Path("/usr/share/fonts/truetype/liberation2"),
            Path("/usr/local/share/fonts"),
            Path("/Library/Fonts"),
            Path("/System/Library/Fonts"),
        ]
    )
    return dirs


@lru_cache(maxsize=None)
def font_path(kind):
    for directory in _font_dirs():
        for name in FONT_CANDIDATES[kind]:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    raise RuntimeError(
        "No system font found for %r (looked for %s). Install Segoe UI/Consolas "
        "or DejaVu fonts." % (kind, ", ".join(FONT_CANDIDATES[kind]))
    )


@lru_cache(maxsize=None)
def font(kind, size):
    return ImageFont.truetype(str(font_path(kind)), size)


def mono_width(text, f):
    return f.getlength(text)


def max_terminal_cols():
    f = font("mono", MONO_SIZE)
    usable = WIDTH - 2 * TEXT_X
    width = mono_width("0", f)
    cols = int(usable // width)
    return max(40, cols)


# ---------------------------------------------------------------------------
# Real qp recordings in throwaway repositories


def _run(argv, cwd, env):
    proc = subprocess.run(
        argv,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout or ""


def _path_variants(path):
    raw = str(path)
    variants = {raw, raw.replace("\\", "/"), raw.rstrip("\\/")}
    return sorted((v for v in variants if v), key=len, reverse=True)


def sanitize_text(text, home, repo, root):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    flags = re.IGNORECASE if os.name == "nt" else 0
    for path, replacement in ((repo, "~/demo-repo"), (home, "~"), (root, "~")):
        for variant in _path_variants(path):
            text = re.sub(re.escape(variant), lambda _m, r=replacement: r, text, flags=flags)
    return text


def _forbidden_tokens():
    tokens = {"Users", "userprofile"}
    names = set()
    for value in (
        os.environ.get("USERNAME"),
        os.environ.get("USER"),
        os.environ.get("LOGNAME"),
        getpass.getuser(),
    ):
        if value:
            names.add(value)
    try:
        names.add(Path.home().name)
    except Exception:
        pass
    for name in names:
        if name and len(name) >= 3:
            tokens.add(name)
    hosts = set()
    for value in (os.environ.get("COMPUTERNAME"), os.environ.get("HOSTNAME")):
        if value:
            hosts.add(value)
    try:
        hosts.add(socket.gethostname())
    except Exception:
        pass
    host_tokens = {h for h in hosts if h and len(h) >= 4}
    return tokens, host_tokens


def assert_clean(lines):
    text = "\n".join(lines)
    tokens, host_tokens = _forbidden_tokens()
    lowered = text.lower()
    for token in tokens:
        if token and token.lower() in lowered:
            raise RuntimeError("private token %r leaked into transcript" % token)
    for token in host_tokens:
        if token.lower() in lowered:
            raise RuntimeError("host name leaked into transcript")
    if re.search(r"[A-Za-z]:[\\/]", text):
        raise RuntimeError("absolute drive path leaked into transcript")
    if "\\Users" in text or "/Users" in text:
        raise RuntimeError("user home path leaked into transcript")
    if re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text):
        raise RuntimeError("email address leaked into transcript")


class DemoContext:
    """Install qp into temporary dirs and prepare an isolated git environment."""

    def __init__(self, root, label):
        self.root = Path(root) / label
        self.home = self.root / "home"
        self.bin_dir = self.home / ".local" / "bin"
        self.data_dir = self.home / ".local" / "share" / "qp"
        self.repo = self.home / "demo-repo"
        for directory in (self.home, self.bin_dir, self.data_dir, self.repo):
            directory.mkdir(parents=True, exist_ok=True)
        self.gitconfig = self.root / "gitconfig-empty"
        self.gitconfig.write_text("", encoding="utf-8")
        self.env = self._environment()
        install = [
            sys.executable,
            str(REPO_ROOT / "install_qp.py"),
            "--bin-dir",
            str(self.bin_dir),
            "--data-dir",
            str(self.data_dir),
            "--home",
            str(self.home),
            "--no-agent-rules",
        ]
        code, output = _run(install, REPO_ROOT, self.env)
        if code != 0:
            raise RuntimeError("install_qp.py failed (%s): %s" % (code, output))
        self._ensure_launcher()

    def _environment(self):
        env = os.environ.copy()
        env["HOME"] = str(self.home)
        env["USERPROFILE"] = str(self.home)
        env["PATH"] = str(self.bin_dir) + os.pathsep + env.get("PATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["GIT_CONFIG_GLOBAL"] = str(self.gitconfig)
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_AUTHOR_DATE"] = "2020-01-01T00:00:00Z"
        env["GIT_COMMITTER_DATE"] = "2020-01-01T00:00:00Z"
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["LC_ALL"] = "C"
        env["LANGUAGE"] = "C"
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env.pop(key, None)
        return env

    def _ensure_launcher(self):
        launcher = self.bin_dir / ("qp.cmd" if os.name == "nt" else "qp")
        if not launcher.is_file():
            raise RuntimeError("installed launcher not found: %s" % launcher)

    def git(self, *args):
        return _run(["git", *args], self.repo, self.env)

    def qp(self, *args):
        if os.name == "nt":
            argv = ["cmd.exe", "/d", "/c", "qp", *args]
        else:
            argv = ["qp", *args]
        return _run(argv, self.repo, self.env)

    def setup_repo(self):
        code, out = self.git("init", "-b", "main")
        if code != 0:
            raise RuntimeError("git init failed: %s" % out)
        for key, value in (
            ("user.name", "Demo"),
            ("user.email", "demo@example.com"),
            ("core.autocrlf", "false"),
        ):
            code, out = self.git("config", key, value)
            if code != 0:
                raise RuntimeError("git config %s failed: %s" % (key, out))
        (self.repo / "app.py").write_text("def main():\n    return 0\n", encoding="utf-8")
        code, out = self.git("add", "app.py")
        if code != 0:
            raise RuntimeError("git add app.py failed: %s" % out)
        code, out = self.git("commit", "-m", "initial app")
        if code != 0:
            raise RuntimeError("initial git commit failed: %s" % out)

    def clean(self, text):
        return sanitize_text(text, self.home, self.repo, self.root)


def build_hero_transcript(root):
    ctx = DemoContext(root, "hero")
    ctx.setup_repo()

    code, out = ctx.qp("init", "qdev")
    if code != 0:
        raise RuntimeError("qp init qdev failed: %s" % ctx.clean(out))
    init_out = ctx.clean(out).rstrip("\n")

    code, out = ctx.qp("verify")
    if code != 0:
        raise RuntimeError("qp verify failed: %s" % ctx.clean(out))
    verify_out = ctx.clean(out).rstrip("\n")
    if "FAIL" in verify_out or "qp verify: OK" not in verify_out:
        raise RuntimeError("qp verify output is not all OK: %s" % verify_out)
    for line in verify_out.splitlines():
        if ": OK" not in line:
            raise RuntimeError("unexpected qp verify line: %s" % line)

    code, out = ctx.git("status", "--short")
    if code != 0:
        raise RuntimeError("git status failed: %s" % ctx.clean(out))
    status_out = ctx.clean(out).rstrip("\n")
    if status_out:
        raise RuntimeError("git status not clean: %s" % status_out)

    transcript = {
        "commands": [
            "qp init qdev",
            "qp verify",
            "git status --short",
        ],
        "init": init_out,
        "verify": verify_out,
        "annotation": ANNOTATION_TEXT,
    }
    all_lines = (
        transcript["commands"]
        + init_out.splitlines()
        + verify_out.splitlines()
        + [ANNOTATION_TEXT]
    )
    assert_clean(all_lines)
    transcript["all_lines"] = all_lines
    return transcript


def build_gate_transcript(root):
    ctx = DemoContext(root, "gate")
    ctx.setup_repo()
    code, out = ctx.qp("init", "qdev")
    if code != 0:
        raise RuntimeError("qp init qdev failed: %s" % ctx.clean(out))
    (ctx.repo / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")

    code, out = ctx.git("add", "-f", "QAGENTS.md")
    if code != 0:
        raise RuntimeError("git add -f QAGENTS.md failed: %s" % ctx.clean(out))
    if ctx.clean(out).strip():
        raise RuntimeError("git add -f unexpectedly printed output: %s" % out)

    code, out = ctx.git("commit", "-m", "ship app change")
    blocked_out = ctx.clean(out).rstrip("\n")
    if code == 0:
        raise RuntimeError("blocked commit unexpectedly succeeded")
    for needle in (
        "pre-commit: qp check --staged failed; commit blocked",
        "FAIL layer path tracked (QAGENTS.md)",
        "1 checks failed",
    ):
        if needle not in blocked_out:
            raise RuntimeError("blocked output missing %r: %s" % (needle, blocked_out))

    code, out = ctx.git("reset", "-q", "QAGENTS.md")
    if code != 0:
        raise RuntimeError("git reset QAGENTS.md failed: %s" % ctx.clean(out))
    if ctx.clean(out).strip():
        raise RuntimeError("git reset unexpectedly printed output: %s" % out)

    code, out = ctx.git("add", "app.py")
    if code != 0:
        raise RuntimeError("git add app.py failed: %s" % ctx.clean(out))

    code, out = ctx.git("commit", "-m", "ship app change")
    passed_out = ctx.clean(out).rstrip("\n")
    if code != 0:
        raise RuntimeError("final commit failed: %s" % passed_out)
    for needle in ("state consistent", "[main ", "ship app change", "1 file changed"):
        if needle not in passed_out:
            raise RuntimeError("commit output missing %r: %s" % (needle, passed_out))

    code, head = ctx.git("rev-parse", "--short", "HEAD")
    if code != 0 or not head.strip():
        raise RuntimeError("final commit not found")
    if ("[main %s]" % head.strip()) not in passed_out:
        raise RuntimeError("commit hash mismatch in transcript output")

    transcript = {
        "commands": [
            "git add -f QAGENTS.md",
            'git commit -m "ship app change"',
            "git reset -q QAGENTS.md",
            "git add app.py",
            'git commit -m "ship app change"',
        ],
        "blocked": blocked_out,
        "passed": passed_out,
        "all_lines": (
            [
                "git add -f QAGENTS.md",
                'git commit -m "ship app change"',
                "git reset -q QAGENTS.md",
                "git add app.py",
                'git commit -m "ship app change"',
            ]
            + blocked_out.splitlines()
            + passed_out.splitlines()
        ),
    }
    assert_clean(transcript["all_lines"])
    return transcript


# ---------------------------------------------------------------------------
# Transcript styling, soft wrapping and terminal rendering


def _group_chars(chars):
    spans = []
    for ch, color, bold in chars:
        if spans and spans[-1][1] == color and spans[-1][2] == bold:
            spans[-1] = (spans[-1][0] + ch, color, bold)
        else:
            spans.append((ch, color, bold))
    return spans


def wrap_spans(spans, width):
    chars = []
    for text, color, bold in spans:
        for ch in text:
            chars.append((ch, color, bold))
    if len(chars) <= width:
        return [spans]
    lines = []
    pos = 0
    total = len(chars)
    while total - pos > width:
        limit = min(total, pos + width)
        # Prefer a column gap (run of 2+ spaces) so fixed columns stay tidy.
        gap_cut = -1
        index = pos
        while index < limit:
            if chars[index][0] == " ":
                run_end = index
                while run_end < total and chars[run_end][0] == " ":
                    run_end += 1
                if run_end - index >= 2 and index > pos:
                    gap_cut = index
                index = run_end
            else:
                index += 1
        if gap_cut > pos:
            cut = gap_cut
        else:
            cut = -1
            for index in range(limit, pos, -1):
                if index < total and chars[index][0] == " ":
                    cut = index
                    break
            if cut <= pos:
                cut = limit if limit > pos else pos + width
            remaining = total - (cut + 1 if cut < total and chars[cut][0] == " " else cut)
            if remaining < 16 and cut - pos > 36:
                earlier = -1
                for index in range(cut - 1, pos + 20, -1):
                    if chars[index][0] == " ":
                        earlier = index
                        break
                if earlier > pos:
                    cut = earlier
        segment = chars[pos:cut]
        while segment and segment[-1][0] == " ":
            segment.pop()
        lines.append(_group_chars(segment))
        pos = cut
        while pos < total and chars[pos][0] == " ":
            pos += 1
    lines.append(_group_chars(chars[pos:]))
    return lines


def styled_output_line(line):
    if line == "":
        return []
    if line.startswith("pre-commit:"):
        return [(line, RED, True)]
    if line.startswith("FAIL "):
        return [("FAIL", RED, True), (line[4:], RED_SOFT, True)]
    if re.match(r"^\d+ checks failed", line):
        return [(line, RED_SOFT, True)]
    if line.startswith("state consistent"):
        return [(line, GREEN, True)]
    if line.startswith("[main "):
        return [(line, BRIGHT, True)]
    if line.startswith(" 1 file changed") or line.startswith(" create mode"):
        return [(line, MUTED, False)]
    if line.startswith("OK   "):
        return [("OK", GREEN, True), (line[2:], TEXT, False)]
    if line.startswith("qp init qdev:"):
        return [(line[:13], CYAN, True), (line[13:], TEXT, False)]
    if line.startswith("created:"):
        spans = [("created:", GREEN, True)]
        rest = line[8:]
        for part in re.split(r"(Q[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)?)", rest):
            if not part:
                continue
            if re.fullmatch(r"Q[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)?", part):
                spans.append((part, CYAN, False))
            else:
                spans.append((part, TEXT, False))
        return spans
    if line.startswith("kept:"):
        return [("kept:", MUTED, False), (line[5:], MUTED, False)]
    if line.startswith("next:"):
        return [("next:", CYAN, True), (line[5:], TEXT, False)]
    for label in ("mapping:", "exclude:", "hooks:", "mirror:"):
        if line.startswith(label):
            return [(label, MUTED, False), (line[len(label):], DIM, False)]
    if re.search(r"\bOK\b", line):
        spans = []
        for part in re.split(r"(\bOK\b)", line):
            if part == "OK":
                spans.append((part, GREEN, True))
            elif part:
                spans.append((part, TEXT, False))
        return spans
    return [(line, TEXT, False)]


def make_output_lines(raw_output, width):
    if raw_output == "":
        return []
    display = []
    for raw in raw_output.rstrip("\n").split("\n"):
        if raw == "":
            display.append([])
            continue
        spans = styled_output_line(raw)
        wrapped = wrap_spans(spans, width)
        display.extend(wrapped)
    return display


def command_spans(text):
    spans = [("demo-repo", CYAN, True), (" $ ", MUTED, False)]
    if text:
        spans.append((text, BRIGHT, True))
    return spans


def active_spans(typed):
    return command_spans(typed)


def annotation_spans(text):
    return [("clean:", GREEN, True), (text[len("clean:"):], GREEN, True)]


def spans_width(spans, draw):
    total = 0.0
    f = font("mono_bold", MONO_SIZE)
    for text, _color, _bold in spans:
        total += draw.textlength(text, font=f)
    return total


def draw_spans(draw, x, y, spans):
    cursor_x = x
    f = font("mono_bold", MONO_SIZE)
    for text, color, _bold in spans:
        draw.text((cursor_x, y), text, font=f, fill=color, anchor="la")
        cursor_x += draw.textlength(text, font=f)
    return cursor_x


def render_terminal(lines, typed, frame_index, total_frames, title, stamp, stamp_color):
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    for y in range(TOP_BAR + 2, HEIGHT, 4):
        draw.line([(0, y), (WIDTH - 1, y)], fill=SCAN)
    draw.rectangle([0, 0, WIDTH - 1, HEIGHT - 1], outline=BORDER)
    draw.rectangle([0, 0, WIDTH - 1, TOP_BAR - 1], fill=BAR_BG)
    draw.line([(0, TOP_BAR - 1), (WIDTH - 1, TOP_BAR - 1)], fill=BORDER)
    # Playback progress tick on the title bar lip; changes every frame.
    draw.line([(0, TOP_BAR - 2), (WIDTH - 1, TOP_BAR - 2)], fill=BORDER)
    progress = int(round((frame_index + 1) / float(max(1, total_frames)) * WIDTH))
    progress = max(8, min(WIDTH, progress))
    draw.line([(0, TOP_BAR - 2), (progress - 1, TOP_BAR - 2)], fill=stamp_color)
    for index, color in enumerate((RED, AMBER, GREEN)):
        x = 16 + index * 14
        draw.rectangle([x, 15, x + 7, 22], fill=color)
    draw.text(
        (66, TOP_BAR // 2),
        title,
        font=font("mono_bold", 14),
        fill=MUTED,
        anchor="lm",
    )
    stamp_font = font("mono_bold", 14)
    stamp_w = draw.textlength(stamp, font=stamp_font)
    bx1 = WIDTH - 16
    bx0 = int(bx1 - stamp_w - 18)
    draw.rectangle([bx0, 8, bx1, 30], outline=stamp_color)
    draw.text(
        ((bx0 + bx1) // 2, 19),
        stamp,
        font=stamp_font,
        fill=stamp_color,
        anchor="mm",
    )
    draw.line(
        [(WIDTH - 1, HEIGHT - 34), (WIDTH - 1, HEIGHT - 1), (WIDTH - 34, HEIGHT - 1)],
        fill=stamp_color,
        width=2,
    )

    full = list(lines)
    active_index = None
    if typed is not None:
        full.append(active_spans(typed))
        active_index = len(full) - 1
    visible = full[-VISIBLE_LINES:]
    offset = len(full) - len(visible)
    for index, spans in enumerate(visible):
        y = TEXT_Y + index * LINE_H
        draw_spans(draw, TEXT_X, y, spans)
    if active_index is not None:
        idle = typed == ""
        cursor_on = (not idle) or ((frame_index // 4) % 2 == 0)
        index_in_view = active_index - offset
        if cursor_on and 0 <= index_in_view < VISIBLE_LINES:
            end_x = spans_width(active_spans(typed), draw)
            x = TEXT_X + int(round(end_x))
            y = TEXT_Y + index_in_view * LINE_H
            char_w = int(round(draw.textlength("M", font=font("mono", MONO_SIZE))))
            draw.rectangle([x, y + 1, x + char_w - 1, y + LINE_H - 1], fill=CYAN)
    return img


# ---------------------------------------------------------------------------
# Deterministic GIF palette and saving


def build_palette_image():
    colors = []
    seen = set()

    def add(color):
        if color not in seen:
            seen.add(color)
            colors.append(color)

    exact = [
        BG,
        BAR_BG,
        SCAN,
        BORDER,
        CARD_BG,
        TEXT,
        BRIGHT,
        MUTED,
        DIM,
        CYAN,
        PURPLE,
        GREEN,
        RED,
        RED_SOFT,
        AMBER,
    ]
    for color in exact:
        add(color)
    text_colors = [TEXT, BRIGHT, MUTED, DIM, CYAN, PURPLE, GREEN, RED, RED_SOFT, AMBER]
    for fg in text_colors:
        for bg in (BG, BAR_BG):
            for step in range(1, 11):
                t = step / 11.0
                blend = tuple(
                    int(round(fg[i] * t + bg[i] * (1.0 - t))) for i in range(3)
                )
                add(blend)
    if len(colors) > 256:
        colors = colors[:256]
    palette = Image.new("P", (1, 1))
    flat = []
    for color in colors:
        flat.extend(color)
    flat.extend([0] * (768 - len(flat)))
    palette.putpalette(flat)
    return palette


def build_timeline_hero(transcript, width):
    states = []
    lines = []

    def emit(typed=None):
        states.append({"lines": list(lines), "typed": typed})

    def add_extra(extra, typed=None):
        states.append({"lines": list(lines) + list(extra), "typed": typed})

    def type_command(command, step=1):
        pos = 0
        while pos < len(command):
            pos = min(len(command), pos + step)
            emit(command[:pos])
        lines.append(command_spans(command))
        emit(None)

    def reveal(raw, step=1):
        out_lines = make_output_lines(raw, width)
        for count in range(step, len(out_lines) + step, step):
            add_extra(out_lines[: min(count, len(out_lines))])
        lines.extend(out_lines)
        return len(out_lines)

    cmd1, cmd2, cmd3 = transcript["commands"]
    for _ in range(7):
        emit("")
    type_command(cmd1, 1)
    reveal(transcript["init"], 1)
    for _ in range(4):
        emit(None)
    type_command(cmd2, 1)
    reveal(transcript["verify"], 1)
    for _ in range(5):
        emit(None)
    type_command(cmd3, 1)
    lines.append(annotation_spans(transcript["annotation"]))
    emit(None)
    emit("")
    target = 90
    while len(states) < target:
        emit("")
    milestones = {"mid": len(states) // 2, "last": len(states) - 1}
    return states, milestones


def build_timeline_gate(transcript, width):
    states = []
    lines = []

    def emit(typed=None):
        states.append({"lines": list(lines), "typed": typed})

    def add_extra(extra, typed=None):
        states.append({"lines": list(lines) + list(extra), "typed": typed})

    def type_command(command, step=3):
        pos = 0
        while pos < len(command):
            pos = min(len(command), pos + step)
            emit(command[:pos])
        lines.append(command_spans(command))
        emit(None)

    def reveal(raw, step=1):
        out_lines = make_output_lines(raw, width)
        for count in range(step, len(out_lines) + step, step):
            add_extra(out_lines[: min(count, len(out_lines))])
        lines.extend(out_lines)
        return len(out_lines)

    commands = transcript["commands"]
    for _ in range(5):
        emit("")
    type_command(commands[0], 3)
    type_command(commands[1], 3)
    reveal(transcript["blocked"], 1)
    block_hold = 23
    for _ in range(block_hold):
        emit(None)
    milestones = {"block": len(states) - 1}
    type_command(commands[2], 3)
    type_command(commands[3], 3)
    type_command(commands[4], 3)
    reveal(transcript["passed"], 1)
    target = 114
    if len(states) >= target:
        raise RuntimeError("gate timeline already %d frames" % len(states))
    while len(states) < target:
        emit("")
    milestones["last"] = len(states) - 1
    return states, milestones


def render_animation(states, title, stamp, stamp_color, path, poster_map, posters_dir):
    palette = build_palette_image()
    frames = []
    posters = {}
    total = len(states)
    for index, state in enumerate(states):
        img = render_terminal(
            state["lines"],
            state["typed"],
            index,
            total,
            title,
            stamp,
            stamp_color,
        )
        if index in poster_map.values():
            posters[index] = img.copy()
        p_frame = img.quantize(palette=palette, dither=Image.Dither.NONE)
        p_frame.info.pop("transparency", None)
        frames.append(p_frame)
    path.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        path,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=FRAME_MS,
        loop=0,
        disposal=1,
        optimize=False,
    )
    if posters_dir is not None:
        posters_dir = Path(posters_dir)
        posters_dir.mkdir(parents=True, exist_ok=True)
        for name, index in poster_map.items():
            posters[index].save(posters_dir / (name + ".png"), "PNG", optimize=True)


# ---------------------------------------------------------------------------
# Social preview, 1280x640, true-colour opaque PNG


def render_social(path, posters_dir=None):
    W, H = 1280, 640
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Sober scanlines and sharp frame.
    for y in range(2, H, 4):
        draw.line([(0, y), (W - 1, y)], fill=SCAN)
    draw.rectangle([0, 0, W - 1, H - 1], outline=BORDER, width=2)
    draw.line([(0, 0), (64, 0)], fill=CYAN, width=3)
    draw.line([(0, 0), (0, 64)], fill=CYAN, width=3)
    draw.line([(W - 1, H - 45), (W - 1, H - 1), (W - 45, H - 1)], fill=CYAN, width=3)

    margin = 64
    # Top meta line.
    meta_font = font("mono_bold", 17)
    slash_w = draw.textlength("// ", font=meta_font)
    draw.text((margin, 34), "//", font=meta_font, fill=CYAN, anchor="la")
    draw.text(
        (margin + slash_w, 34),
        "LOCAL WORK PROTOCOL // GIT COMMIT GATE",
        font=meta_font,
        fill=CYAN,
        anchor="la",
    )

    # Rotated stamp, inked amber box.
    stamp_text = "NO PROOF, NO COMMIT"
    stamp_font = font("mono_bold", 24)
    temp_draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    stamp_w = int(temp_draw.textlength(stamp_text, font=stamp_font))
    box_w = stamp_w + 44
    box_h = 54
    stamp = Image.new("RGBA", (box_w + 16, box_h + 16), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rectangle(
        [8, 8, 8 + box_w - 1, 8 + box_h - 1],
        fill=(11, 15, 20, 235),
        outline=AMBER + (255,),
        width=2,
    )
    sd.rectangle(
        [13, 13, 8 + box_w - 6, 8 + box_h - 6],
        outline=(120, 88, 20, 255),
        width=1,
    )
    sd.text(
        (8 + box_w // 2, 8 + box_h // 2 - 1),
        stamp_text,
        font=stamp_font,
        fill=AMBER + (255,),
        anchor="mm",
    )
    stamp = stamp.rotate(2.2, resample=Image.Resampling.BICUBIC, expand=True)
    img.paste(stamp, (W - margin - stamp.width + 4, 22), stamp)

    # Wordmark: cyan misregistration under crisp white print.
    wordmark = "Q-PROTOKOL"
    size = 172
    max_word_w = W - 2 * margin - 8
    while True:
        word_font = font("sans_bold", size)
        if temp_draw.textlength(wordmark, font=word_font) <= max_word_w:
            break
        size -= 2
    wm_x = margin - 4
    wm_y = 82
    draw.text((wm_x + 5, wm_y + 5), wordmark, font=word_font, fill=CYAN, anchor="la")
    draw.text((wm_x, wm_y), wordmark, font=word_font, fill=BRIGHT, anchor="la")
    wm_bottom = wm_y + int(word_font.getbbox(wordmark, anchor="la")[3])
    # Sharp rule under the wordmark.
    rule_y = wm_bottom + 10
    draw.rectangle([margin, rule_y, margin + 168, rule_y + 5], fill=CYAN)
    draw.line([(margin + 168, rule_y + 2), (W - margin, rule_y + 2)], fill=BORDER, width=2)
    draw.line([(W - margin - 96, rule_y + 2), (W - margin, rule_y + 2)], fill=AMBER, width=2)

    # Tagline, exact sentence split on readable lines.
    line1_font = font("sans_semibold", 33)
    line2_font = font("sans_bold", 35)
    line3_font = font("mono_bold", 40)
    draw.text(
        (margin, rule_y + 20),
        "Your agent is a smooth-talking corpo liar.",
        font=line1_font,
        fill=TEXT,
        anchor="la",
    )
    draw.text(
        (margin, rule_y + 62),
        "Arm your Git to shoot down the BS.",
        font=line2_font,
        fill=BRIGHT,
        anchor="la",
    )
    draw.text(
        (margin, rule_y + 110),
        "No proof, no commit.",
        font=line3_font,
        fill=AMBER,
        anchor="la",
    )

    # Three family cards with sigla + name, accent colours and cut corners.
    families = [
        ("01", "QDev", "general software", "/qdev", CYAN),
        ("02", "QHPC", "GPU / HPC software", "/qhpc", PURPLE),
        ("03", "QMath", "mathematical and theoretical research", "/qmath", GREEN),
    ]
    gap = 22
    card_w = (W - 2 * margin - 2 * gap) // 3
    card_h = 100
    card_y = H - 40 - card_h - 44
    for index, (number, sigla, family_name, agents, accent) in enumerate(families):
        x0 = margin + index * (card_w + gap)
        x1 = x0 + card_w
        y0 = card_y
        y1 = card_y + card_h
        cut = 16
        points = [
            (x0, y0),
            (x1 - cut, y0),
            (x1, y0 + cut),
            (x1, y1),
            (x0, y1),
        ]
        draw.polygon(points, fill=CARD_BG)
        draw.line(points + [points[0]], fill=BORDER, width=2)
        draw.line([(x0 + 2, y0 + 3), (x1 - cut - 4, y0 + 3)], fill=accent, width=4)
        draw.line(
            [(x1 - cut, y0 + 2), (x1 - 2, y0 + cut)],
            fill=accent,
            width=3,
        )
        draw.text(
            (x0 + 20, y0 + 13),
            sigla,
            font=font("sans_bold", 26),
            fill=accent,
            anchor="la",
        )
        draw.text(
            (x1 - 18, y0 + 19),
            number,
            font=font("mono_bold", 13),
            fill=DIM,
            anchor="ra",
        )
        name_font = font("sans_semibold", 16)
        if draw.textlength(family_name, font=name_font) > card_w - 40:
            name_font = font("sans_semibold", 13)
        draw.text(
            (x0 + 20, y0 + 47),
            family_name,
            font=name_font,
            fill=BRIGHT,
            anchor="la",
        )
        draw.text(
            (x0 + 20, y0 + 72),
            agents,
            font=font("mono", 14),
            fill=MUTED,
            anchor="la",
        )

    # Bottom truthful line.
    bottom_font = font("mono", 19)
    draw.rectangle([margin, H - 58, margin + 9, H - 49], fill=CYAN)
    draw.text(
        (margin + 20, H - 62),
        "qp local layer - nothing enters git",
        font=bottom_font,
        fill=TEXT,
        anchor="la",
    )
    draw.text(
        (W - margin, H - 62),
        "qp",
        font=font("mono_bold", 19),
        fill=AMBER,
        anchor="ra",
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG", optimize=True)
    if posters_dir is not None:
        posters_dir = Path(posters_dir)
        posters_dir.mkdir(parents=True, exist_ok=True)
        img.save(posters_dir / "social.png", "PNG", optimize=True)


# ---------------------------------------------------------------------------
# Verification helpers and entry point


def gif_structure(path):
    """Parse GIF blocks: return (gce_packed_flags, frame_count, local_tables)."""
    data = path.read_bytes()
    pos = 6
    flags = data[pos + 4]
    pos += 7
    if flags & 0x80:
        pos += 3 * (2 ** ((flags & 0x07) + 1))
    gce = []
    frames = 0
    local_tables = 0

    def skip_subblocks(index):
        while index < len(data):
            size = data[index]
            index += 1
            if size == 0:
                return index
            index += size
        return index

    while pos < len(data):
        marker = data[pos]
        pos += 1
        if marker == 0x3B:
            break
        if marker == 0x21:
            label = data[pos]
            pos += 1
            if label == 0xF9 and data[pos] == 4:
                gce.append(data[pos + 1])
            pos = skip_subblocks(pos)
        elif marker == 0x2C:
            frames += 1
            image_flags = data[pos + 8]
            pos += 9
            if image_flags & 0x80:
                local_tables += 1
                pos += 3 * (2 ** ((image_flags & 0x07) + 1))
            pos += 1  # LZW minimum code size
            pos = skip_subblocks(pos)
        else:
            break
    return gce, frames, local_tables


def check_assets(out_dir):
    problems = []

    def inspect_gif(path, min_s, max_s, max_bytes):
        gce_flags, raw_frames, local_tables = gif_structure(path)
        with Image.open(path) as im:
            n_frames = getattr(im, "n_frames", 1)
            width, height = im.size
            mode = im.mode
            duration = 0
            transparency = False
            loop = im.info.get("loop")
            durations = []
            for index in range(n_frames):
                im.seek(index)
                frame_ms = im.info.get("duration", 0)
                duration += frame_ms
                durations.append(frame_ms)
                if im.info.get("transparency") is not None:
                    transparency = True
            size = path.stat().st_size
        seconds = duration / 1000.0
        fps = n_frames / seconds if seconds else 0.0
        raw_transparency = any(flag & 1 for flag in gce_flags)
        print(
            "%s: %dx%d mode=%s frames=%d durations=%s duration=%.2fs fps=%.1f loop=%s bytes=%d transparency=%s raw_frames=%d raw_gce_transparency=%s local_palettes=%d"
            % (
                path.name,
                width,
                height,
                mode,
                n_frames,
                sorted(set(durations)),
                seconds,
                fps,
                loop,
                size,
                transparency,
                raw_frames,
                raw_transparency,
                local_tables,
            )
        )
        if (width, height) != (960, 480):
            problems.append("%s size %dx%d" % (path.name, width, height))
        if mode != "P" or transparency or raw_transparency:
            problems.append("%s mode/transparency invalid" % path.name)
        if raw_frames != n_frames or len(gce_flags) != n_frames:
            problems.append("%s raw frames %d / GCE %d != %d" % (path.name, raw_frames, len(gce_flags), n_frames))
        if set(durations) != {FRAME_MS}:
            problems.append("%s frame durations %s != %dms" % (path.name, sorted(set(durations)), FRAME_MS))
        if not (min_s <= seconds <= max_s):
            problems.append("%s duration %.2fs outside %s-%ss" % (path.name, seconds, min_s, max_s))
        if size > max_bytes:
            problems.append("%s bytes %d > %d" % (path.name, size, max_bytes))
        if loop != 0:
            problems.append("%s loop=%r" % (path.name, loop))

    inspect_gif(out_dir / "hero" / "hero.gif", 8.0, 10.0, 2 * 1024 * 1024)
    inspect_gif(out_dir / "hero" / "gate.gif", 10.0, 12.0, int(2.5 * 1024 * 1024))
    social = out_dir / "social" / "social-preview.png"
    with Image.open(social) as im:
        social_size = social.stat().st_size
        print(
            "social-preview.png: %dx%d mode=%s bytes=%d"
            % (im.size[0], im.size[1], im.mode, social_size)
        )
        if im.size != (1280, 640):
            problems.append("social size %s" % (im.size,))
        if im.mode != "RGB":
            problems.append("social mode %s" % im.mode)
        if social_size > 1024 * 1024:
            problems.append("social bytes %d > 1MB" % social_size)
        colors = im.getcolors(maxcolors=1 << 20)
        if not colors or BG not in [color for _count, color in colors]:
            problems.append("social background #0B0F14 not found")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Render Q-PROTOKOL demo assets from real qp output.")
    parser.add_argument(
        "--output-dir",
        default=str(REPO_ROOT / "assets"),
        help="output assets root (default: %s)" % (REPO_ROOT / "assets"),
    )
    parser.add_argument(
        "--posters-dir",
        default=None,
        help="optional directory for PNG key frames (kept outside the repo)",
    )
    parser.add_argument(
        "--skip-verify",
        action="store_true",
        help="skip the post-render measurement check",
    )
    args = parser.parse_args(argv)

    out_dir = Path(args.output_dir)
    posters_dir = Path(args.posters_dir) if args.posters_dir else None
    if posters_dir is not None:
        try:
            posters_dir.resolve().relative_to(REPO_ROOT.resolve())
            raise SystemExit("--posters-dir must be outside the repository")
        except ValueError:
            pass

    width = max_terminal_cols()
    if width < 60:
        raise RuntimeError("too few terminal columns for the recording: %d" % width)

    work_root = Path(tempfile.mkdtemp(prefix="qp-render-"))
    try:
        hero_tx = build_hero_transcript(work_root)
        gate_tx = build_gate_transcript(work_root)

        hero_states, hero_mile = build_timeline_hero(hero_tx, width)
        gate_states, gate_mile = build_timeline_gate(gate_tx, width)

        render_animation(
            hero_states,
            "demo-repo // qp local layer",
            HERO_STAMP,
            CYAN,
            out_dir / "hero" / "hero.gif",
            {"hero_mid": hero_mile["mid"], "hero_last": hero_mile["last"]},
            posters_dir,
        )
        render_animation(
            gate_states,
            "demo-repo // pre-commit gate",
            GATE_STAMP,
            AMBER,
            out_dir / "hero" / "gate.gif",
            {"gate_block": gate_mile["block"], "gate_final": gate_mile["last"]},
            posters_dir,
        )
        render_social(out_dir / "social" / "social-preview.png", posters_dir)

        all_strings = hero_tx["all_lines"] + gate_tx["all_lines"]
        assert_clean(all_strings)
        print(
            "sanitized transcript: %d hero lines, %d gate lines, no private tokens"
            % (len(hero_tx["all_lines"]), len(gate_tx["all_lines"]))
        )
        print("wrap columns: %d; hero frames=%d; gate frames=%d" % (width, len(hero_states), len(gate_states)))
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    if not args.skip_verify:
        problems = check_assets(out_dir)
        if problems:
            for problem in problems:
                print("FAIL:", problem, file=sys.stderr)
            return 1
    print("assets written to %s" % out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
