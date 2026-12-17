"""Command-line interface for stem-split-qa."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Optional, Sequence

from .dsp import (
    MIX_PRESETS,
    STEM_NAMES,
    audit_four_stems,
    inspect_track,
    render_custom_wav_mix,
)


def _print_inspect(report: Dict[str, object]) -> None:
    p = report["probe"]
    m = report["metrics"]
    print(f"File:               {p['path']}")
    print(
        f"Format:             {p['codec_name']} | {p['sample_rate']} Hz | {p['channels']}ch | "
        f"{p['duration_sec']:.2f}s | {p['bitrate_kbps'] or 'lossless'} kbps"
    )
    print(f"Readiness Score:    {report['readiness_score']} / 100")
    print(
        f"Loudness:           Peak {m['peak_dbfs']} dBFS | RMS {m['rms_dbfs']} dBFS | "
        f"Crest {m['crest_factor_db']} dB | Clipped {m['clipped_pct']}%"
    )
    print(
        f"Stereo Geometry:    L/R Corr {m['stereo_correlation']} | "
        f"Mid {m['mid_energy_pct']}% / Side {m['side_energy_pct']}%"
    )
    print("4-Band Energy:")
    for band, pct in m["bands_pct"].items():
        db = m["bands_rms_dbfs"][band]
        print(f"  - {band:<26} {pct:>5.1f}%  ({db:>6.2f} dBFS)")
    warnings = report["warnings"]
    if warnings:
        print("Warnings:")
        for w in warnings:
            print(f"  ! {w}")
    else:
        print("Warnings:           None — clean source for 4-stem splitting.")


def _print_audit(report: Dict[str, object]) -> None:
    nt = report["null_test"]
    print(f"Original:           {report['original']['probe']['path']} (RMS {report['original']['rms_dbfs']} dBFS)")
    print("")
    print(f"{'Stem':<10} {'Share':>7} {'RMS':>9} {'Peak':>9} {'Mid%':>7} {'L/R Corr':>9}  Notes")
    print("-" * 82)
    for name in STEM_NAMES:
        st = report["stems"][name]
        m = st["metrics"]
        share = report["stem_energy_share_pct"][name]
        bp = st["bleed_probes"]
        note = ""
        if name == "vocals":
            note = f"<120Hz rumble: {bp['sub_120hz_rumble_dbfs']} dBFS ({bp['sub_120hz_below_vocal_rms_db']} dB rel)"
        elif name == "other":
            note = f">6kHz air: {bp['above_6khz_cymbal_air_dbfs']} dBFS"
        elif name == "bass":
            note = f">1kHz upper: {bp['above_1khz_upper_energy_dbfs']} dBFS"
        print(
            f"{name:<10} {share:>6.1f}% {m['rms_dbfs']:>7.2f}dB {m['peak_dbfs']:>7.2f}dB "
            f"{m['mid_energy_pct']:>6.1f}% {m['stereo_correlation']:>9.3f}  {note}"
        )
    print("")
    print("Reconstruction Null Test (sum(4 stems) vs original):")
    print(
        f"  Unaligned (lag 0):   Residual {nt['unaligned_residual_dbfs']} dBFS | "
        f"Reconstruction SNR {nt['unaligned_reconstruction_snr_db']} dB"
    )
    print(
        f"  Auto-aligned:        Lag {nt['detected_lag_samples']} samples ({nt['detected_lag_ms']} ms) | "
        f"Corr {nt['aligned_correlation']}"
    )
    print(
        f"  Aligned result:      Residual {nt['aligned_residual_dbfs']} dBFS | "
        f"Reconstruction SNR {nt['aligned_reconstruction_snr_db']} dB | "
        f"Energy ratio {nt['energy_conservation_ratio']}"
    )


def _print_mix(result: Dict[str, object]) -> None:
    print(f"Wrote WAV:          {result['output_path']} ({result['duration_sec']}s, {result['sample_rate']} Hz, {result['bit_depth']}-bit stereo)")
    g = result["gains"]
    print(f"Stem Gains:         vocals={g['vocals']} drums={g['drums']} bass={g['bass']} other={g['other']}")
    print(
        f"Headroom Guard:     Raw peak {result['raw_peak_dbfs']} dBFS -> Final peak {result['final_peak_dbfs']} dBFS "
        f"(attenuation {result['safety_attenuation_db']} dB, clipped samples prevented: {result['clipped_samples_prevented']})"
    )
    print(f"Final RMS:          {result['final_rms_dbfs']} dBFS")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stem-split-qa",
        description="Audit 4-stem audio separation quality (vocals/drums/bass/other) and render clipping-safe custom WAV mixes.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect a source track before 4-stem separation.")
    p_ins.add_argument("input", type=Path, help="Path to source audio or video file (MP3, WAV, FLAC, M4A, MP4, MOV).")
    p_ins.add_argument("--max-seconds", type=float, default=90.0, help="Seconds to analyze (default: 90; 0 = full track).")
    p_ins.add_argument("--json", action="store_true", help="Output raw JSON.")

    p_aud = sub.add_parser("audit", help="Audit 4 separated stems against the original mix.")
    p_aud.add_argument("--original", type=Path, required=True, help="Original full-mix file.")
    p_aud.add_argument("--vocals", type=Path, required=True, help="Separated vocals stem.")
    p_aud.add_argument("--drums", type=Path, required=True, help="Separated drums stem.")
    p_aud.add_argument("--bass", type=Path, required=True, help="Separated bass stem.")
    p_aud.add_argument("--other", type=Path, required=True, help="Separated other stem.")
    p_aud.add_argument("--max-seconds", type=float, default=60.0, help="Seconds to analyze (default: 60; 0 = full track).")
    p_aud.add_argument("--json", action="store_true", help="Output raw JSON.")

    p_mix = sub.add_parser("mix", help="Render a clipping-safe 16-bit PCM custom WAV mix from 4 stems.")
    p_mix.add_argument("--vocals", type=Path, required=True)
    p_mix.add_argument("--drums", type=Path, required=True)
    p_mix.add_argument("--bass", type=Path, required=True)
    p_mix.add_argument("--other", type=Path, required=True)
    p_mix.add_argument(
        "--preset",
        choices=sorted(MIX_PRESETS.keys()),
        default="full",
        help="Starting gain preset (overridable by --*-gain flags).",
    )
    p_mix.add_argument("--vocals-gain", type=float, default=None, help="Linear gain for vocals (e.g. 0, 0.25, 1.0).")
    p_mix.add_argument("--drums-gain", type=float, default=None, help="Linear gain for drums (e.g. 0, 1.12).")
    p_mix.add_argument("--bass-gain", type=float, default=None, help="Linear gain for bass (e.g. 0, 1.15).")
    p_mix.add_argument("--other-gain", type=float, default=None, help="Linear gain for other (e.g. 1.0).")
    p_mix.add_argument("--headroom", type=float, default=-1.0, help="Maximum true peak ceiling in dBFS (default: -1.0).")
    p_mix.add_argument("--max-seconds", type=float, default=0.0, help="Optional trim length in seconds (0 = full track).")
    p_mix.add_argument("-o", "--output", type=Path, required=True, help="Output WAV file path.")
    p_mix.add_argument("--json", action="store_true", help="Output raw JSON.")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "inspect":
        max_sec = None if args.max_seconds <= 0 else args.max_seconds
        rep = inspect_track(args.input, max_seconds=max_sec).to_dict()
        if args.json:
            print(json.dumps(rep, indent=2))
        else:
            _print_inspect(rep)
        return 0

    if args.command == "audit":
        max_sec = None if args.max_seconds <= 0 else args.max_seconds
        stems = {
            "vocals": args.vocals,
            "drums": args.drums,
            "bass": args.bass,
            "other": args.other,
        }
        rep = audit_four_stems(args.original, stems, max_seconds=max_sec)
        if args.json:
            print(json.dumps(rep, indent=2))
        else:
            _print_audit(rep)
        return 0

    if args.command == "mix":
        gains: Dict[str, float] = dict(MIX_PRESETS[args.preset])
        for name in STEM_NAMES:
            val = getattr(args, f"{name}_gain")
            if val is not None:
                gains[name] = val
        stems = {
            "vocals": args.vocals,
            "drums": args.drums,
            "bass": args.bass,
            "other": args.other,
        }
        max_sec = None if args.max_seconds <= 0 else args.max_seconds
        res = render_custom_wav_mix(
            stem_paths=stems,
            gains=gains,
            output_path=args.output,
            headroom_dbfs=args.headroom,
            max_seconds=max_sec,
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            _print_mix(res)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
