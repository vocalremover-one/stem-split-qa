#!/usr/bin/env python3
"""
stem-split-qa MCP Server (Model Context Protocol over stdio, JSON-RPC 2.0).

Zero third-party MCP SDK required — runs on Python >= 3.9 stdlib only
(plus ffmpeg/ffprobe on PATH for MP3/FLAC/M4A/MP4 decoding).

Exposes three local, read-only audio QA tools for AI coding agents:
  1. inspect_audio_track              — pre-separation source track audit (readiness, peak/RMS, L/R correlation, 4-band energy)
  2. audit_four_stems                 — 4-stem null test with auto MP3 encoder-delay alignment + stem bleed probes
  3. inspect_wav_headers_and_clipping — pure-Python (no FFmpeg needed) WAV header, DC offset, clipping & stereo phase audit

Usage:
  stem-split-qa-mcp
  python3 mcp/server.py
"""
from __future__ import annotations

import array
import json
import math
import sys
import wave
from pathlib import Path
from typing import Any, Dict, List

from . import __version__
from .dsp import audit_four_stems, inspect_track, lin_to_db

SERVER_INFO = {
    "name": "stem-split-qa-mcp",
    "version": __version__,
    "description": (
        "Local offline MCP server for auditing 4-stem audio separation quality "
        "(vocals, drums, bass, other), MP3 encoder-delay null tests, clipping, and stereo phase."
    ),
}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "inspect_audio_track",
        "description": (
            "Inspect a local audio or video track (MP3, WAV, FLAC, M4A, MP4, MOV) before 4-stem separation. "
            "Returns format probe, readiness score (0-100), peak/RMS/crest dBFS, clipped sample %, "
            "Mid/Side stereo geometry, L/R phase correlation, 4-band energy distribution, and warnings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute or relative path to a local audio/video file.",
                },
                "max_seconds": {
                    "type": "number",
                    "description": "Maximum seconds to decode and analyze (default 90; 0 = full track).",
                    "default": 90.0,
                },
            },
            "required": ["path"],
        },
    },
    {
        "name": "audit_four_stems",
        "description": (
            "Audit 4 separated stems (vocals, drums, bass, other) against the original mix. "
            "Runs two-stage cross-correlation lag alignment to catch LAME MP3 encoder delay (e.g. 1105 samples / 25 ms), "
            "reports unaligned vs aligned reconstruction SNR, per-stem energy share, stereo width, and bleed probes "
            "(<120 Hz vocal rumble, >1 kHz bass bleed, >6 kHz cymbal air)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "original": {"type": "string", "description": "Path to original full-mix audio file."},
                "vocals": {"type": "string", "description": "Path to separated vocals stem."},
                "drums": {"type": "string", "description": "Path to separated drums stem."},
                "bass": {"type": "string", "description": "Path to separated bass stem."},
                "other": {"type": "string", "description": "Path to separated other/accompaniment stem."},
                "max_seconds": {
                    "type": "number",
                    "description": "Maximum seconds to analyze (default 60; 0 = full track).",
                    "default": 60.0,
                },
            },
            "required": ["original", "vocals", "drums", "bass", "other"],
        },
    },
    {
        "name": "inspect_wav_headers_and_clipping",
        "description": (
            "Pure-Python (zero FFmpeg dependency) inspection of one or more local uncompressed PCM WAV files. "
            "Verifies sample rate, bit depth, channels, duration consistency across stems, peak/RMS dBFS, "
            "DC offset, hard-clipped sample count, and stereo L/R phase correlation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of local 16-bit PCM WAV file paths to inspect and cross-check for alignment.",
                },
            },
            "required": ["paths"],
        },
    },
]


def _inspect_single_wav_stdlib(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {"path": str(path), "error": f"File not found: {path}"}

    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(min(nframes, sample_rate * 90))

    duration_sec = round(nframes / max(1, sample_rate), 4)
    result: Dict[str, Any] = {
        "file": path.name,
        "path": str(path),
        "channels": channels,
        "bit_depth": sampwidth * 8,
        "sample_rate": sample_rate,
        "total_frames": nframes,
        "duration_sec": duration_sec,
    }

    if sampwidth != 2:
        result["note"] = (
            f"Header read OK ({sampwidth * 8}-bit PCM). Sample-level peak/phase metrics in stdlib mode "
            "require 16-bit PCM WAV; use inspect_audio_track for 24-bit/32-bit/compressed formats."
        )
        return result

    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":
        samples.byteswap()

    frame_count = len(samples) // max(1, channels)
    if frame_count == 0:
        result["error"] = "Empty WAV file (0 frames)."
        return result

    peak = 0.0
    sum_sq = 0.0
    sum_val = 0.0
    clipped = 0
    l_sq = 0.0
    r_sq = 0.0
    lr_dot = 0.0

    scale = 1.0 / 32768.0
    if channels == 1:
        for s in samples:
            v = s * scale
            av = abs(v)
            if av > peak:
                peak = av
            if s >= 32767 or s <= -32768:
                clipped += 1
            sum_val += v
            sum_sq += v * v
        rms = math.sqrt(sum_sq / frame_count)
        dc_offset = sum_val / frame_count
        corr = 1.0
    else:
        for i in range(0, frame_count * channels, channels):
            lv = samples[i] * scale
            rv = samples[i + 1] * scale
            al = abs(lv)
            ar = abs(rv)
            if al > peak:
                peak = al
            if ar > peak:
                peak = ar
            if samples[i] >= 32767 or samples[i] <= -32768 or samples[i + 1] >= 32767 or samples[i + 1] <= -32768:
                clipped += 1
            sum_val += 0.5 * (lv + rv)
            sum_sq += 0.5 * (lv * lv + rv * rv)
            l_sq += lv * lv
            r_sq += rv * rv
            lr_dot += lv * rv
        rms = math.sqrt(sum_sq / frame_count)
        dc_offset = sum_val / frame_count
        denom = math.sqrt(l_sq * r_sq)
        corr = (lr_dot / denom) if denom > 1e-12 else 0.0

    peak_dbfs = round(lin_to_db(peak), 2)
    rms_dbfs = round(lin_to_db(rms), 2)
    clipped_pct = round((clipped / frame_count) * 100.0, 4)

    warnings: List[str] = []
    if clipped > 0:
        warnings.append(f"{clipped} hard-clipped frames ({clipped_pct}%). Leave >= 1.0 dB headroom before PCM export.")
    if channels >= 2 and corr < -0.1:
        warnings.append(f"Negative L/R stereo correlation ({corr:.3f}) — mono summing may cancel audio.")
    if abs(dc_offset) > 0.01:
        warnings.append(f"Noticeable DC offset ({dc_offset:+.4f}). Apply a 20 Hz high-pass filter.")

    result.update(
        {
            "peak_dbfs": peak_dbfs,
            "rms_dbfs": rms_dbfs,
            "crest_factor_db": round(peak_dbfs - rms_dbfs, 2),
            "dc_offset": round(dc_offset, 5),
            "clipped_frames": clipped,
            "clipped_pct": clipped_pct,
            "stereo_correlation": round(corr, 4),
            "warnings": warnings,
            "pass": len(warnings) == 0,
        }
    )
    return result


def inspect_wav_batch(paths: List[str]) -> Dict[str, Any]:
    if not paths:
        return {"error": "At least one WAV file path is required."}

    files = [_inspect_single_wav_stdlib(Path(p).expanduser()) for p in paths]
    valid = [f for f in files if "error" not in f]
    consistency_warnings: List[str] = []
    if len(valid) > 1:
        srs = sorted({f["sample_rate"] for f in valid})
        if len(srs) > 1:
            consistency_warnings.append(f"Sample rate mismatch across stems: {srs} Hz.")
        frames = [f["total_frames"] for f in valid]
        frame_drift = max(frames) - min(frames)
        if frame_drift > 0:
            ms = round(frame_drift * 1000.0 / max(1, valid[0]["sample_rate"]), 2)
            consistency_warnings.append(
                f"Frame length drift detected: {frame_drift} samples (~{ms} ms) between shortest and longest stem."
            )

    all_passed = all(f.get("pass", True) and "error" not in f for f in files) and not consistency_warnings
    return {
        "files": files,
        "consistency_warnings": consistency_warnings,
        "all_passed": all_passed,
    }


def _run_inspect_audio_track(args: Dict[str, Any]) -> Dict[str, Any]:
    path = Path(str(args.get("path", ""))).expanduser()
    if not path.is_file():
        return {"error": f"File not found: {path}"}
    max_sec_raw = float(args.get("max_seconds", 90.0))
    max_sec = None if max_sec_raw <= 0 else max_sec_raw
    return inspect_track(path, max_seconds=max_sec).to_dict()


def _run_audit_four_stems(args: Dict[str, Any]) -> Dict[str, Any]:
    keys = ("original", "vocals", "drums", "bass", "other")
    resolved: Dict[str, Path] = {}
    for k in keys:
        p = Path(str(args.get(k, ""))).expanduser()
        if not p.is_file():
            return {"error": f"File not found for '{k}': {p}"}
        resolved[k] = p
    max_sec_raw = float(args.get("max_seconds", 60.0))
    max_sec = None if max_sec_raw <= 0 else max_sec_raw
    return audit_four_stems(
        resolved["original"],
        {k: resolved[k] for k in ("vocals", "drums", "bass", "other")},
        max_seconds=max_sec,
    )


def send(msg: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def handle_request(req: Dict[str, Any]) -> None:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "initialize":
        send(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                },
            }
        )
    elif method == "notifications/initialized":
        return
    elif method == "ping":
        send({"jsonrpc": "2.0", "id": req_id, "result": {}})
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
    elif method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "inspect_audio_track":
                res = _run_inspect_audio_track(args)
            elif name == "audit_four_stems":
                res = _run_audit_four_stems(args)
            elif name == "inspect_wav_headers_and_clipping":
                res = inspect_wav_batch(list(args.get("paths") or []))
            else:
                send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"Unknown tool: {name}"},
                    }
                )
                return
        except Exception as exc:
            send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": json.dumps({"error": str(exc)}, indent=2)}],
                    },
                }
            )
            return

        send(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": "error" in res,
                    "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
                },
            }
        )
    elif req_id is not None:
        send(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        )


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        handle_request(req)


if __name__ == "__main__":
    main()
