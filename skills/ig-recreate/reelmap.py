#!/usr/bin/env python3
"""Measure a reference reel, then check your own cut against it.

  python3 reelmap.py map reference.mp4 [--grid 0-2.5]
  python3 reelmap.py check export.mp4 --cuts 16,34,57 [--stills 34] [--ref reference.mp4]
  python3 reelmap.py selftest

Needs ffmpeg and ffprobe on PATH, and numpy. Nothing leaves the machine.
"""
import argparse
import subprocess
import sys

import numpy as np

W, H, SR = 90, 160, 44100
HOP, WIN = 110, 1024


def run(*cmd):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        sys.exit(p.stderr.decode(errors="replace").strip() or f"{cmd[0]} failed")
    return p.stdout


def probe(path, stream, entry):
    return run("ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", f"stream={entry}",
               "-of", "default=nk=1:nw=1", path).decode().strip()


def video(path):
    """Return (fps, grayscale frames, frame-to-frame change per frame)."""
    num, den = probe(path, "v:0", "r_frame_rate").split("/")
    if probe(path, "v:0", "color_transfer") in ("smpte2084", "arib-std-b67"):
        print("NOTE  HDR video: these brightness numbers do not compare with a normal reel. Convert it first.")
    raw = run("ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0", "-vf", f"scale={W}:{H}",
              "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
    rgb = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32)
    change = np.concatenate([[0], np.abs(np.diff(rgb, axis=0)).mean((1, 2, 3))])
    return float(num) / float(den), rgb @ np.array([.2126, .7152, .0722], np.float32), change


def is_cut(change, i, ratio):
    """A cut is the biggest change nearby and stands well above the motion around it."""
    near = np.delete(change[max(1, i - 5):i + 6], min(5, i - 1))
    return change[i] > 4 and change[i] > ratio * np.median(near) and change[i] == change[max(1, i - 2):i + 3].max()


def find_cuts(change):
    return [i for i in range(1, len(change)) if is_cut(change, i, 2.5)]


def flashes(luma, cuts):
    """Frames where the whole picture jumps in brightness without a cut: strobes and flicker."""
    step = np.abs(np.diff(luma.mean((1, 2))))
    return [i + 1 for i, s in enumerate(step) if s > 20 and i + 1 not in cuts]


def shots(luma, cuts):
    edges = [0, *cuts, len(luma)]
    return [(a, b, luma[a:b].mean(), *np.percentile(luma[a:b], [50, 95])) for a, b in zip(edges, edges[1:])]


def envelope(x):
    win = np.hanning(WIN)
    spec = np.abs(np.array([np.fft.rfft(x[i:i + WIN] * win) for i in range(0, len(x) - WIN, HOP)]))
    bands = np.log1p(300 * spec)
    rise = np.maximum(0, bands[5:] - bands[:-5]).mean(1)
    return (np.arange(len(rise)) + 2.5) * HOP / SR + WIN / 2 / SR, rise


def peaks(t, env):
    return [(t[i], env[i] / env.max()) for i in range(len(env))
            if env[i] == env[max(0, i - 16):i + 17].max()
            and env[i] > .08 * env.max() and env[i] > 2.2 * np.median(env[max(0, i - 250):i + 251])]


def hits(path):
    """Return (rows, stereo, envelope). Left minus right drops a centred voice and keeps wide music."""
    raw = run("ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "2", "-ar", str(SR), "-f", "s16le", "-")
    x = np.frombuffer(raw, np.int16).reshape(-1, 2) / 32768
    mid, side = x.mean(1), x[:, 0] - x[:, 1]
    t, env = envelope(mid)
    stereo = np.sqrt((side ** 2).mean()) > .02 * np.sqrt((mid ** 2).mean())
    wide = [p for p, _ in peaks(*envelope(side))] if stereo else []
    return [(p, s, any(abs(p - w) < .03 for w in wide)) for p, s in peaks(t, env)], stereo, (t, env)


def fit_grid(t, env, start, end):
    """Best evenly spaced step between two times. Steps are half or quarter beats, so count in fours."""
    z, best = (env - env.mean()) / env.std(), (-9, 0, 0)
    for step in np.arange(.10, .26, .0005):
        for phase in np.arange(0, step, .005):
            marks = np.arange(phase, end, step)
            marks = marks[marks >= start]
            if len(marks) > 3:
                best = max(best, (np.interp(marks, t, z).mean(), step, phase))
    return best


def cmd_map(a):
    fps, luma, change = video(a.video)
    cuts = find_cuts(change)
    print(f"{len(luma)} frames at {fps:g} fps, {len(luma) / fps:.2f} s, {len(cuts)} cuts")
    print("\nSHOTS  frames      secs   brightness mean / median / p95  (0-255)")
    for s, e, mean, med, p95 in shots(luma, cuts):
        print(f"       {s:4}-{e - 1:<4}  {(e - s) / fps:5.2f}   {mean:5.0f} / {med:3.0f} / {p95:3.0f}")
    if f := flashes(luma, cuts):
        print(f"\nFLASHES without a cut at frames {f}")
    if not probe(a.video, "a:0", "codec_name"):
        print("\nNo audio track, so there are no hits to map.")
        return
    rows, stereo, (t, env) = hits(a.video)
    print("\nHITS   time   frame  strength")
    for p, s, wide in rows:
        print(f"      {p:5.2f}   {p * fps:5.1f}   {s:.2f}  {'music' if wide else 'maybe voice' if stereo else ''}")
    if not stereo:
        print("       Mono audio: voice and music cannot be separated. Listen before trusting quiet hits.")
    if a.grid:
        start, end = a.grid
        score, step, phase = fit_grid(t, env, start, end)
        print(f"\nGRID   step {step:.4f} s from {phase:.3f} s, fitted on {start:g}-{end:g} s (score {score:.1f}, weak under 2)")
        print("       frames", [round((phase + k * step) * fps) for k in range(int((len(luma) / fps - phase) / step) + 1)])


def cmd_check(a):
    fps, luma, change = video(a.video)
    cuts, bad = a.cuts, 0
    if cuts != sorted(set(cuts)) or cuts[0] < 1 or cuts[-1] >= len(luma):
        sys.exit(f"--cuts must be rising frame numbers between 1 and {len(luma) - 1}")

    def line(ok, name, text):
        nonlocal bad
        bad += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {name:<11}{text}")

    missing = [c for c in cuts if not is_cut(change, c, 1.8)]
    line(not missing, "CUTS", f"{len(cuts) - len(missing)} of {len(cuts)} on the exact frame" + (f", not {missing}" if missing else ""))
    edges = [0, *cuts, len(luma)]
    for s in a.stills or []:
        if s not in edges[:-1]:
            line(False, "STILL", f"frame {s} does not start a shot")
            continue
        e = edges[edges.index(s) + 1]
        moved = np.abs(luma[s] - luma[e - 1]).mean()
        line(moved < 1, "STILL", f"frames {s}-{e - 1} move by {moved:.2f}")
    f = flashes(luma, cuts)
    worst = max((sum(x <= y < x + fps for y in f) for x in f), default=0)
    line(worst <= 3, "FLASHES", f"at most {worst} in one second" + (f", frames {f}" if f else ""))
    mine = [m for *_, m, _, _ in shots(luma, cuts)]
    if a.ref:
        _, rl, rc = video(a.ref)
        theirs = [m for *_, m, _, _ in shots(rl, find_cuts(rc))]
        line(np.median(mine) <= 2 * np.median(theirs) and np.median(theirs) <= 2 * np.median(mine), "BRIGHTNESS",
             f"median shot {np.median(mine):.0f}, reference {np.median(theirs):.0f}")
        print(f"        per shot {[round(float(m)) for m in mine]}\n        reference {[round(float(m)) for m in theirs]}")
    print("  VERDICT  " + ("READY" if not bad else f"{bad} TO FIX"))
    return bad


def selftest():
    import contextlib
    import io
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.mp4")
        run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=0x202020:s=90x160:r=30:d=1", "-f", "lavfi", "-i",
            "color=0xa0a0a0:s=90x160:r=30:d=1", "-f", "lavfi", "-i",
            "aevalsrc='sin(2*PI*440*t)*exp(-30*mod(t,0.5))|-sin(2*PI*440*t)*exp(-30*mod(t,0.5))*0.5':s=44100:d=2",
            "-filter_complex", "[0][1]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a", p)
        _, luma, change = video(p)
        assert find_cuts(change) == [30], find_cuts(change)
        assert flashes(luma, [30]) == [] and flashes(luma, []) == [30]
        rows, stereo, _ = hits(p)
        assert stereo and all(any(abs(r[0] - x) < .03 for r in rows) for x in (.5, 1, 1.5)), rows
        with contextlib.redirect_stdout(io.StringIO()):
            for cuts, stills, want in (([30], [0, 30], 0), ([29], None, 1), ([31], None, 1), ([30], [10], 1)):
                got = cmd_check(argparse.Namespace(video=p, cuts=cuts, stills=stills, ref=None))
                assert got >= want and (want or not got), (cuts, stills, got)
    print("selftest ok")


def frames(text):
    return [int(x) for x in text.split(",")]


def span(text):
    start, end = map(float, text.split("-"))
    return start, end


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("map")
    m.add_argument("video")
    m.add_argument("--grid", type=span, help="fit a beat grid on this stretch, for example 0-2.5")
    c = sub.add_parser("check")
    c.add_argument("video")
    c.add_argument("--cuts", type=frames, required=True, help="first frame of every shot after the first")
    c.add_argument("--stills", type=frames, help="first frame of every photo shot")
    c.add_argument("--ref", help="reference reel, to compare brightness")
    sub.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "selftest":
        selftest()
    elif a.cmd == "map":
        cmd_map(a)
    else:
        sys.exit(1 if cmd_check(a) else 0)


if __name__ == "__main__":
    main()
