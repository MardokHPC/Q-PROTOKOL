#!/usr/bin/env python3
"""Render assets/hero/lifecycle.gif from the local landing page.

The script serves the landing directory on 127.0.0.1 with a random free port,
opens it in headless Chromium (Playwright), closes the entry gate, pauses and
freezes every other animation, then replays the lifecycle flow deterministically
with the real CSS transitions driven through the Web Animations API. It captures
one frame every 50 ms (20 fps) across the full loop, resizes the figure to 880 px
wide, builds a shared 256-color palette with ffmpeg (from imageio-ffmpeg), and
encodes an optimized looping GIF with Pillow.

Only the rendering script needs these packages; they are not project
dependencies:

    python -m pip install playwright pillow imageio-ffmpeg
    python -m playwright install chromium

Usage:

    python assets/scripts/render_lifecycle.py --site ../mardokhpc.github.io
    python assets/scripts/render_lifecycle.py --site <dir> --out <file.gif>
    python assets/scripts/render_lifecycle.py --site <dir> --steps-file steps.json \
        --work <dir> --keep-work

The step timings mirror the list declared in the landing page's JavaScript
(v0.2.0, 9600 ms total). Pass --steps-file to override it for tests or
reproducibility; the JSON shape is:

    {"steps": [{"node": "init", "edge": "e-init-verify", "ms": 750}, ...]}
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "assets" / "hero" / "lifecycle.gif"

FPS = 20
FRAME_MS = 1000 // FPS
TARGET_WIDTH = 880
VIEWPORT = {"width": 1440, "height": 900}
DEVICE_SCALE_FACTOR = 2

# The captured timeline starts 250 ms into step 0's transition, so every step
# gets five transition frames (0..200 ms) followed by a long hold frame.
LEAD_IN_MS = 250
TRANSITION_OFFSETS_MS = tuple(range(0, LEAD_IN_MS, FRAME_MS))

# Lifecycle steps for v0.2.0, identical to assets/js/main.js on the landing.
DEFAULT_STEPS = [
    {"node": "init", "edge": "e-init-verify", "ms": 750},
    {"node": "verify", "edge": "e-verify-prove", "ms": 750},
    {"node": "prove", "edge": "e-prove-check", "ms": 800},
    {"node": "check", "edge": "", "ms": 800},
    {"node": "violation", "edge": "e-check-violation", "ms": 1000},
    {"node": "blocked", "edge": "e-violation-blocked", "ms": 1100},
    {"node": "check", "edge": "e-blocked-check", "ms": 1050},
    {"node": "commit", "edge": "e-check-ok", "ms": 1050},
    {"node": "handoff", "edge": "e-commit-handoff", "ms": 1000},
    {"node": "handoff", "edge": "e-loop", "ms": 1300},
]


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(2)


def validate_steps(raw_steps):
    """Return normalized steps and their total duration in ms."""
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("steps must be a non-empty list")
    steps = []
    for index, raw in enumerate(raw_steps):
        if not isinstance(raw, dict):
            raise ValueError("step %d must be an object" % index)
        node = raw.get("node")
        edge = raw.get("edge", "")
        ms = raw.get("ms")
        if not isinstance(node, str) or not node:
            raise ValueError("step %d: 'node' must be a non-empty string" % index)
        if not isinstance(edge, str):
            raise ValueError("step %d: 'edge' must be a string" % index)
        if isinstance(ms, bool) or not isinstance(ms, (int, float)):
            raise ValueError("step %d: 'ms' must be a positive integer" % index)
        if int(ms) != ms:
            raise ValueError("step %d: 'ms' must be an integer" % index)
        ms = int(ms)
        if ms <= LEAD_IN_MS + FRAME_MS:
            raise ValueError(
                "step %d: 'ms' must be greater than %d" % (index, LEAD_IN_MS + FRAME_MS)
            )
        if ms % FRAME_MS:
            raise ValueError("step %d: 'ms' must be a multiple of %d" % (index, FRAME_MS))
        steps.append({"node": node, "edge": edge, "ms": ms})
    total_ms = sum(step["ms"] for step in steps)
    if total_ms % FRAME_MS:
        raise ValueError("total step duration must be a multiple of %d ms" % FRAME_MS)
    return steps, total_ms


def load_steps_file(path):
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError("cannot read steps file %s: %s" % (path, exc)) from exc
    except json.JSONDecodeError as exc:
        raise ValueError("steps file %s is not valid JSON: %s" % (path, exc)) from exc
    steps = payload.get("steps") if isinstance(payload, dict) else None
    return validate_steps(steps)


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_port(port, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def reset_dir(path):
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def capture_frames(site, steps, total_ms, frames_dir):
    """Serve the landing, replay the flow deterministically, save raw frames."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "playwright is required: python -m pip install playwright && "
            "python -m playwright install chromium"
        ) from exc

    reset_dir(frames_dir)
    port = find_free_port()
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
        cwd=str(site),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        if not wait_port(port):
            raise RuntimeError("local HTTP server did not start on 127.0.0.1:%d" % port)
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except Exception as exc:  # pragma: no cover - depends on local install
                raise RuntimeError(
                    "could not launch headless Chromium (run: python -m playwright "
                    "install chromium): %s" % exc
                ) from exc
            try:
                context = browser.new_context(
                    viewport=VIEWPORT,
                    device_scale_factor=DEVICE_SCALE_FACTOR,
                    reduced_motion="no-preference",
                )
                page = context.new_page()
                console_errors = []
                page.on(
                    "console",
                    lambda message: console_errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.goto("http://127.0.0.1:%d/" % port, wait_until="load")
                page.wait_for_selector("#gateEnter", timeout=5000)
                page.click("#gateEnter")
                page.wait_for_function(
                    "document.getElementById('brassGate').hidden === true",
                    timeout=25000,
                )
                print("gate closed, html class:", page.evaluate("document.documentElement.className"))

                _check_live_flow(page, steps, total_ms)

                # Pause the live flow, keeping the is-running class for styling.
                page.click("#flowToggle")
                page.wait_for_timeout(150)
                stopped = page.evaluate(
                    "!document.getElementById('flowToggle').classList.contains('is-playing')"
                )
                if not stopped:
                    page.click("#flowToggle")
                    page.wait_for_timeout(150)

                # Freeze everything behind the figure so hold frames stay identical.
                page.evaluate(
                    """() => {
                        document.querySelectorAll('video').forEach(v => {
                            try { v.pause(); v.currentTime = 0; } catch (e) {}
                        });
                        document.getAnimations().forEach(a => {
                            try {
                                const t = a.effect && a.effect.target;
                                const flow = document.getElementById('lifecycleFlow');
                                if (!t || !(flow === t || flow.contains(t))) a.cancel();
                            } catch (e) {}
                        });
                    }"""
                )
                page.wait_for_timeout(250)
                page.evaluate(
                    """() => {
                        const style = document.createElement('style');
                        style.id = '__cap_hide_toggle';
                        style.textContent = '#flowToggle { visibility: hidden !important; }';
                        document.head.appendChild(style);
                    }"""
                )
                page.wait_for_timeout(100)
                page.evaluate(
                    """() => {
                        document.getAnimations().forEach(a => {
                            try {
                                const t = a.effect && a.effect.target;
                                const flow = document.getElementById('lifecycleFlow');
                                if (!t || !(flow === t || flow.contains(t))) a.cancel();
                            } catch (e) {}
                        });
                    }"""
                )
                page.wait_for_timeout(150)

                missing = page.evaluate(
                    """(steps) => {
                        const flow = document.getElementById('lifecycleFlow');
                        if (!flow) return ['#lifecycleFlow'];
                        const nodes = new Set(
                            [...flow.querySelectorAll('[data-node]')].map(n => n.getAttribute('data-node'))
                        );
                        const edges = new Set(
                            [...flow.querySelectorAll('[data-edge]')].map(e => e.getAttribute('data-edge'))
                        );
                        const missing = [];
                        for (const step of steps) {
                            if (!nodes.has(step.node)) missing.push('node:' + step.node);
                            if (step.edge && !edges.has(step.edge)) missing.push('edge:' + step.edge);
                        }
                        return [...new Set(missing)];
                    }""",
                    steps,
                )
                if missing:
                    raise RuntimeError(
                        "lifecycle steps reference elements missing from #lifecycleFlow: %s"
                        % ", ".join(missing)
                    )

                box = page.evaluate(
                    """() => {
                        const r = document.getElementById('lifecycleFlow').getBoundingClientRect();
                        return {x: r.x, y: r.y, width: r.width, height: r.height};
                    }"""
                )
                print("figure box:", box)

                init = page.evaluate(
                    """(config) => {
                        const steps = config.steps;
                        const flow = document.getElementById('lifecycleFlow');
                        flow.classList.add('is-running');
                        const nodes = [...flow.querySelectorAll('[data-node]')];
                        const edges = [...flow.querySelectorAll('[data-edge]')];
                        const starts = [0];
                        for (let i = 0; i < steps.length; i++) starts.push(starts[i] + steps[i].ms);
                        const total = starts[steps.length];
                        const style = document.createElement('style');
                        style.textContent = '#lifecycleFlow, #lifecycleFlow * { transition: none !important; }';
                        function cancelFlowAnimations() {
                            document.getAnimations().forEach(a => {
                                try {
                                    if (a.effect && a.effect.target &&
                                        (flow === a.effect.target || flow.contains(a.effect.target))) a.cancel();
                                } catch (e) {}
                            });
                        }
                        function applyState(index) {
                            const doneNodes = {};
                            const doneEdges = {};
                            for (let i = 0; i < index; i++) {
                                if (steps[i].node) doneNodes[steps[i].node] = true;
                                if (steps[i].edge) doneEdges[steps[i].edge] = true;
                            }
                            const cur = steps[index];
                            nodes.forEach(n => {
                                const id = n.getAttribute('data-node');
                                n.classList.toggle('is-active', id === cur.node);
                                n.classList.toggle('is-done', !!doneNodes[id] && id !== cur.node);
                            });
                            edges.forEach(e => {
                                const id = e.getAttribute('data-edge');
                                const active = id === cur.edge;
                                e.classList.toggle('is-active', active);
                                e.classList.toggle('is-done', !active && !!doneEdges[id]);
                            });
                        }
                        window.__cap = { total: total, render: function (phase) {
                            const q = ((phase % total) + total) % total;
                            let i = 0;
                            for (let k = 0; k < steps.length; k++) {
                                if (q >= starts[k] && q < starts[k + 1]) { i = k; break; }
                            }
                            const elapsed = q - starts[i];
                            const prev = (i + steps.length - 1) % steps.length;
                            cancelFlowAnimations();
                            document.head.appendChild(style);
                            applyState(prev);
                            flow.getBoundingClientRect();
                            if (elapsed >= 250) {
                                applyState(i);
                                flow.getBoundingClientRect();
                                style.remove();
                                return {i: i, elapsed: elapsed, anims: 0, mode: 'hold'};
                            }
                            style.remove();
                            applyState(i);
                            flow.getBoundingClientRect();
                            const anims = document.getAnimations().filter(a => {
                                try {
                                    return a.effect && a.effect.target &&
                                        (flow === a.effect.target || flow.contains(a.effect.target));
                                } catch (e) { return false; }
                            });
                            anims.forEach(a => { a.pause(); a.currentTime = elapsed; });
                            return {i: i, elapsed: elapsed, anims: anims.length, mode: 'trans'};
                        } };
                        return {total: total, starts: starts, steps: steps};
                    }""",
                    {"steps": steps},
                )
                if init["total"] != total_ms:
                    raise RuntimeError(
                        "page schedule total %d ms does not match requested %d ms"
                        % (init["total"], total_ms)
                    )
                print("schedule:", json.dumps(init))

                frame_count = total_ms // FRAME_MS + 1
                phases = [LEAD_IN_MS + FRAME_MS * k for k in range(frame_count)]
                locator = page.locator("#lifecycleFlow")
                for index, phase in enumerate(phases):
                    info = page.evaluate("(p) => window.__cap.render(p)", phase)
                    if index % 25 == 0 or index >= frame_count - 8 or index < 3:
                        print(
                            "frame %3d phase %5d -> step %2d elapsed %3d %s anims %d"
                            % (
                                index,
                                phase,
                                info["i"],
                                info["elapsed"],
                                info["mode"],
                                info["anims"],
                            )
                        )
                    locator.screenshot(
                        path=str(frames_dir / ("f%03d.png" % index)),
                        animations="allow",
                        caret="hide",
                    )
                print("captured", len(phases), "raw frames; console errors:", len(console_errors))
            finally:
                browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()


def _check_live_flow(page, steps, total_ms):
    """Print the signatures and timings observed in the page's live run."""
    try:
        page.evaluate(
            """() => {
                window.__log = [];
                const flow = document.getElementById('lifecycleFlow');
                if (!flow) return;
                let last = null;
                window.__logTimer = setInterval(() => {
                    const active = [...flow.querySelectorAll('.is-active')].map(
                        n => n.getAttribute('data-node') || n.getAttribute('data-edge')
                    );
                    const sig = active.join(',');
                    if (sig !== last) {
                        last = sig;
                        window.__log.push({t: performance.now(), sig});
                    }
                }, 8);
            }"""
        )
        page.evaluate("document.getElementById('lifecycleFlow').scrollIntoView({block:'center'})")
        page.wait_for_function(
            "document.getElementById('lifecycleFlow').classList.contains('is-running')",
            timeout=6000,
        )
        t_running = page.evaluate("performance.now()")
        page.wait_for_timeout(total_ms + 500)
        log = page.evaluate("window.__log")
        page.evaluate("clearInterval(window.__logTimer)")
    except Exception as exc:
        print("live flow check skipped: %s" % exc)
        return
    print("live run signatures (%d):" % len(log))
    sig_times = []
    for entry in log:
        relative = entry["t"] - t_running
        print("  %7.1f ms  %s" % (relative, entry["sig"]))
        sig_times.append((relative, entry["sig"]))
    observed = [
        round(second[0] - first[0]) for first, second in zip(sig_times, sig_times[1:])
    ]
    expected = [step["ms"] for step in steps]
    print("live step durations (ms):  ", observed)
    print("render step durations (ms):", expected)
    # Ignore the first partial interval and allow timer/polling jitter.
    paired = zip(observed[1 : len(expected)], expected[1:])
    if len(observed) < len(expected) or any(abs(o - e) > 100 for o, e in paired):
        print("note: live page steps differ from the render steps (render uses --steps-file/default)")


def prepare_frames(raw_dir, out_dir, expected_count):
    """Crop the locator's 1 px edge strip, resize to 880 px wide, save PNGs."""
    try:
        from PIL import Image, ImageChops
    except ImportError as exc:
        raise RuntimeError("Pillow is required: python -m pip install pillow") from exc

    raw_files = sorted(raw_dir.glob("f*.png"))
    if len(raw_files) != expected_count:
        raise RuntimeError(
            "expected %d raw frames, found %d in %s"
            % (expected_count, len(raw_files), raw_dir)
        )
    with Image.open(raw_files[0]) as first:
        raw_width, raw_height = first.size
    trim = DEVICE_SCALE_FACTOR  # Playwright pads the locator clip by 1 CSS px on the left/top edge.
    if raw_width <= 2 * trim or raw_height <= 2 * trim:
        raise RuntimeError("unexpected raw frame size: %dx%d" % (raw_width, raw_height))
    crop_box = (trim, trim, raw_width, raw_height)
    crop_width = crop_box[2] - crop_box[0]
    crop_height = crop_box[3] - crop_box[1]
    width = TARGET_WIDTH
    height = round(crop_height * width / crop_width)
    print(
        "raw frame size: %dx%d; crop: %s; output size: %dx%d"
        % (raw_width, raw_height, crop_box, width, height)
    )
    reset_dir(out_dir)
    hashes = []
    for raw_path in raw_files:
        with Image.open(raw_path) as image:
            if image.size != (raw_width, raw_height):
                raise RuntimeError(
                    "frame %s has size %s, expected %dx%d"
                    % (raw_path.name, image.size, raw_width, raw_height)
                )
            frame = image.convert("RGB").crop(crop_box).resize((width, height), Image.Resampling.LANCZOS)
            frame.save(out_dir / raw_path.name, optimize=False)
            hashes.append(hashlib.sha256(frame.tobytes()).hexdigest())
    print("unique frames:", len(set(hashes)), "of", len(hashes))
    print("first == last:", hashes[0] == hashes[-1])
    with Image.open(raw_files[0]) as first_raw, Image.open(raw_files[-1]) as last_raw:
        first_crop = first_raw.convert("RGB").crop(crop_box).resize((width, height), Image.Resampling.LANCZOS)
        last_crop = last_raw.convert("RGB").crop(crop_box).resize((width, height), Image.Resampling.LANCZOS)
        print("first/last bbox diff:", ImageChops.difference(first_crop, last_crop).getbbox())


def build_sequence(steps, total_ms, frame_count):
    """Map step timings to (captured frame index, duration ms) pairs."""
    durations = [step["ms"] for step in steps]
    starts = [0]
    for duration in durations:
        starts.append(starts[-1] + duration)
    if starts[-1] != total_ms:
        raise RuntimeError("step schedule does not sum to total duration")

    def k_for_q(q):
        # Captured frame k shows phase LEAD_IN_MS + FRAME_MS * k.
        phase = q if q >= 0 else q + total_ms
        delta = phase - LEAD_IN_MS
        if delta % FRAME_MS:
            raise RuntimeError("phase %d is not aligned to the capture grid" % phase)
        k = delta // FRAME_MS
        if not (0 <= k < frame_count):
            raise RuntimeError("phase %d maps to frame %d outside 0..%d" % (phase, k, frame_count - 1))
        return k

    sequence = []
    # Step 0 opens with the hold at 250 ms; the closing frame carries its first 50 ms.
    sequence.append((k_for_q(LEAD_IN_MS), durations[0] - LEAD_IN_MS - FRAME_MS))
    for index in range(1, len(steps)):
        for offset in TRANSITION_OFFSETS_MS:
            sequence.append((k_for_q(starts[index] + offset), FRAME_MS))
        sequence.append((k_for_q(starts[index] + LEAD_IN_MS), durations[index] - LEAD_IN_MS))
    # Wrap transition from the last step back to step 0.
    for offset in TRANSITION_OFFSETS_MS:
        sequence.append((k_for_q(total_ms + offset), FRAME_MS))
    # Closing frame, identical to the first, carries the first 50 ms of the loop.
    sequence.append((k_for_q(LEAD_IN_MS), FRAME_MS))

    expected_length = (
        1
        + (len(steps) - 1) * (len(TRANSITION_OFFSETS_MS) + 1)
        + len(TRANSITION_OFFSETS_MS)
        + 1
    )
    if len(sequence) != expected_length:
        raise RuntimeError("unexpected sequence length %d (expected %d)" % (len(sequence), expected_length))
    if sum(duration for _, duration in sequence) != total_ms:
        raise RuntimeError(
            "sequence duration %d ms does not match total %d ms"
            % (sum(duration for _, duration in sequence), total_ms)
        )
    if sequence[0][0] != 0 or sequence[-1][0] != 0:
        raise RuntimeError("sequence does not open and close on frame 0")
    if any(duration <= 0 for _, duration in sequence):
        raise RuntimeError("sequence contains a non-positive frame duration")
    return sequence, starts


def encode_gif(frames_dir, sequence, total_ms, out_path, work_dir):
    """Build the shared palette with ffmpeg and save the optimized GIF with Pillow."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required: python -m pip install pillow") from exc
    try:
        import imageio_ffmpeg
    except ImportError as exc:
        raise RuntimeError(
            "imageio-ffmpeg is required: python -m pip install imageio-ffmpeg"
        ) from exc
    try:
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover - depends on local install
        raise RuntimeError("imageio-ffmpeg could not locate its ffmpeg binary: %s" % exc) from exc

    palette_path = work_dir / "palette.png"
    command = [
        ffmpeg,
        "-y",
        "-framerate",
        str(FPS),
        "-i",
        str(frames_dir / "f%03d.png"),
        "-vf",
        "palettegen=max_colors=256:stats_mode=full:reserve_transparent=0",
        "-update",
        "1",
        str(palette_path),
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode != 0:
        raise RuntimeError("ffmpeg palettegen failed:\n%s" % result.stdout[-2000:])

    with Image.open(palette_path) as palette_image:
        palette_image = palette_image.convert("RGB")
        palette_flat = []
        for y in range(palette_image.height):
            for x in range(palette_image.width):
                palette_flat.extend(palette_image.getpixel((x, y))[:3])
    palette_flat = palette_flat[:768]
    if len(palette_flat) < 768:
        palette_flat.extend([0] * (768 - len(palette_flat)))
    palette = Image.new("P", (1, 1))
    palette.putpalette(palette_flat)
    print("palette entries:", len(palette_flat) // 3)

    frames = []
    durations = []
    for source_k, duration in sequence:
        with Image.open(frames_dir / ("f%03d.png" % source_k)) as image:
            rgb = image.convert("RGB")
            frames.append(rgb.quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG))
        durations.append(duration)

    built_path = work_dir / "lifecycle.build.gif"
    frames[0].save(
        built_path,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
        disposal=1,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(built_path, out_path)
    return verify_gif(out_path, sequence, total_ms)


def verify_gif(path, sequence, total_ms):
    """Reopen the GIF and check structure, timings, loop and closing frame."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required: python -m pip install pillow") from exc

    expected_durations = [duration for _, duration in sequence]
    with Image.open(path) as image:
        width, height = image.size
        loop = image.info.get("loop")
        frame_count = image.n_frames
        durations = []
        first_bytes = None
        last_bytes = None
        for index in range(frame_count):
            image.seek(index)
            durations.append(image.info.get("duration"))
            if index == 0:
                first_bytes = image.convert("RGB").tobytes()
            if index == frame_count - 1:
                last_bytes = image.convert("RGB").tobytes()
    problems = []
    if frame_count != len(sequence):
        problems.append("frames %d != %d" % (frame_count, len(sequence)))
    if durations != expected_durations:
        problems.append("durations do not match the sequence")
    if sum(durations) != total_ms:
        problems.append("total duration %s ms != %d ms" % (sum(durations), total_ms))
    if loop != 0:
        problems.append("loop=%r (expected 0)" % loop)
    if width != TARGET_WIDTH:
        problems.append("width %d != %d" % (width, TARGET_WIDTH))
    if first_bytes != last_bytes:
        problems.append("first and last frames differ")
    if problems:
        raise RuntimeError("GIF verification failed: %s" % "; ".join(problems))
    size_bytes = path.stat().st_size
    print(
        "gif: %s | %dx%d | frames=%d | duration=%d ms | loop=%s | first==last=True"
        % (path, width, height, frame_count, sum(durations), loop)
    )
    print("size: %d bytes (%.1f KiB)" % (size_bytes, size_bytes / 1024.0))
    return size_bytes


def cleanup_work(work, created_temp, keep_work):
    if keep_work:
        print("work directory kept:", work)
        return
    if created_temp:
        shutil.rmtree(work, ignore_errors=True)
        return
    # For an explicit --work directory only remove the artifacts written by this run.
    for name in ("frames_raw", "frames_880", "palette.png", "lifecycle.build.gif", "sequence.json"):
        target = work / name
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()
    try:
        work.rmdir()
    except OSError:
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Render the lifecycle flow GIF from a local copy of the landing page."
    )
    parser.add_argument(
        "--site",
        required=True,
        help="directory containing the landing page (index.html) to serve locally",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="output GIF (default: assets/hero/lifecycle.gif in this repository)",
    )
    parser.add_argument(
        "--work",
        default=None,
        help="working directory for intermediate frames (default: a temporary directory)",
    )
    parser.add_argument(
        "--keep-work",
        action="store_true",
        help="keep the working directory after the run and print its path",
    )
    parser.add_argument(
        "--steps-file",
        default=None,
        help="JSON file overriding the embedded step list",
    )
    args = parser.parse_args(argv)

    site = Path(args.site).expanduser().resolve()
    if not site.is_dir():
        fail("--site directory not found: %s" % site)
    if not (site / "index.html").is_file():
        fail("--site directory has no index.html: %s" % site)

    try:
        if args.steps_file:
            steps, total_ms = load_steps_file(args.steps_file)
        else:
            steps, total_ms = validate_steps(DEFAULT_STEPS)
    except ValueError as exc:
        fail(str(exc))

    out_path = Path(args.out).expanduser().resolve() if args.out else DEFAULT_OUT
    created_temp = args.work is None
    if created_temp:
        work = Path(tempfile.mkdtemp(prefix="qp-lifecycle-"))
    else:
        work = Path(args.work).expanduser().resolve()
        work.mkdir(parents=True, exist_ok=True)

    if args.keep_work:
        print("work directory:", work)
    try:
        frames_raw = work / "frames_raw"
        frames_880 = work / "frames_880"
        print("site:", site)
        print("steps: %d, total: %d ms" % (len(steps), total_ms))
        capture_frames(site, steps, total_ms, frames_raw)
        frame_count = total_ms // FRAME_MS + 1
        prepare_frames(frames_raw, frames_880, frame_count)
        sequence, starts = build_sequence(steps, total_ms, frame_count)
        (work / "sequence.json").write_text(
            json.dumps(
                {
                    "sequence": [[source_k, duration] for source_k, duration in sequence],
                    "total_ms": total_ms,
                    "steps": steps,
                    "starts_ms": starts[:-1],
                }
            ),
            encoding="utf-8",
        )
        print(
            "sequence: %d gif frames, %d ms total"
            % (len(sequence), sum(duration for _, duration in sequence))
        )
        encode_gif(frames_880, sequence, total_ms, out_path, work)
        print("wrote", out_path)
    except (RuntimeError, OSError) as exc:
        fail(str(exc))
    finally:
        cleanup_work(work, created_temp, args.keep_work)
    return 0


if __name__ == "__main__":
    sys.exit(main())
