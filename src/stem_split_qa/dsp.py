"""Core FFmpeg + pure-Python DSP primitives for 4-stem audio QA and custom WAV mixing.

Zero third-party Python dependencies: relies only on Python 3.9+ stdlib and system
`ffmpeg` / `ffprobe` binaries so it runs anywhere.
"""

from __future__ import annotations

import array
import json
import math
import shutil
import subprocess
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

TARGET_SR = 44100
STEM_NAMES = ("vocals", "drums", "bass", "other")

MIX_PRESETS: Dict[str, Dict[str, float]] = {
    "full": {"vocals": 1.0, "drums": 1.0, "bass": 1.0, "other": 1.0},
    "instrumental": {"vocals": 0.0, "drums": 1.0, "bass": 1.0, "other": 1.0},
    "acapella": {"vocals": 1.0, "drums": 0.0, "bass": 0.0, "other": 0.0},
    "drumless": {"vocals": 1.0, "drums": 0.0, "bass": 1.12, "other": 1.0},
    "bassless": {"vocals": 1.0, "drums": 1.12, "bass": 0.0, "other": 1.0},
    "harmony-guide": {"vocals": 0.25, "drums": 1.0, "bass": 1.0, "other": 1.0},
    "rhythm-section": {"vocals": 0.0, "drums": 1.0, "bass": 1.0, "other": 0.0},
}


def require_binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(
            f"Required binary '{name}' was not found on PATH. Install FFmpeg first."
        )
    return path


def lin_to_db(value: float, floor_db: float = -96.0) -> float:
    if value <= 1e-12:
        return floor_db
    return max(floor_db, 20.0 * math.log10(value))


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


@dataclass
class ProbeInfo:
    path: str
    duration_sec: float
    sample_rate: int
    channels: int
    bitrate_kbps: Optional[int]
    codec_name: str


@dataclass
class SignalMetrics:
    peak_dbfs: float
    rms_dbfs: float
    crest_factor_db: float
    clipped_pct: float
    stereo_correlation: float
    mid_energy_pct: float
    side_energy_pct: float
    bands_pct: Dict[str, float]
    bands_rms_dbfs: Dict[str, float]


@dataclass
class InspectReport:
    probe: ProbeInfo
    metrics: SignalMetrics
    readiness_score: int
    warnings: List[str]

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def probe_audio(path: Path) -> ProbeInfo:
    ffprobe = require_binary("ffprobe")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=sample_rate,channels,codec_name,bit_rate",
        "-show_entries",
        "format=duration,bit_rate",
        "-of",
        "json",
        str(path),
    ]
    out = subprocess.check_output(cmd, text=True)
    data = json.loads(out)
    stream = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    br_raw = stream.get("bit_rate") or fmt.get("bit_rate")
    bitrate_kbps = round(int(br_raw) / 1000) if br_raw and str(br_raw).isdigit() else None
    return ProbeInfo(
        path=str(path),
        duration_sec=float(fmt.get("duration") or 0.0),
        sample_rate=int(stream.get("sample_rate") or TARGET_SR),
        channels=int(stream.get("channels") or 2),
        bitrate_kbps=bitrate_kbps,
        codec_name=str(stream.get("codec_name") or "unknown"),
    )


def decode_stereo_f32(
    path: Path,
    sample_rate: int = TARGET_SR,
    max_seconds: Optional[float] = None,
    af: Optional[str] = None,
) -> Tuple[array.array, array.array]:
    """Decode any audio/video file via FFmpeg into left/right float32 arrays."""
    ffmpeg = require_binary("ffmpeg")
    cmd = [ffmpeg, "-v", "error", "-i", str(path)]
    if max_seconds is not None and max_seconds > 0:
        cmd += ["-t", f"{max_seconds:.3f}"]
    if af:
        cmd += ["-af", af]
    cmd += ["-ac", "2", "-ar", str(sample_rate), "-f", "f32le", "pipe:1"]
    raw = subprocess.check_output(cmd)
    interleaved = array.array("f")
    interleaved.frombytes(raw)
    left = interleaved[0::2]
    right = interleaved[1::2]
    return left, right


def decode_mono_f32(
    path: Path,
    sample_rate: int = TARGET_SR,
    max_seconds: Optional[float] = None,
    af: Optional[str] = None,
) -> array.array:
    ffmpeg = require_binary("ffmpeg")
    cmd = [ffmpeg, "-v", "error", "-i", str(path)]
    if max_seconds is not None and max_seconds > 0:
        cmd += ["-t", f"{max_seconds:.3f}"]
    if af:
        cmd += ["-af", af]
    cmd += ["-ac", "1", "-ar", str(sample_rate), "-f", "f32le", "pipe:1"]
    raw = subprocess.check_output(cmd)
    samples = array.array("f")
    samples.frombytes(raw)
    return samples


def compute_rms(samples: Sequence[float], step: int = 1) -> float:
    n = len(samples)
    if n == 0:
        return 0.0
    total = 0.0
    count = 0
    for i in range(0, n, step):
        v = samples[i]
        total += v * v
        count += 1
    return math.sqrt(total / max(1, count))


def band_rms_dbfs(
    path: Path,
    band_filters: Dict[str, str],
    max_seconds: Optional[float] = 60.0,
) -> Dict[str, float]:
    """Measure per-band RMS (dBFS) using FFmpeg cascaded biquad filters."""
    results: Dict[str, float] = {}
    for label, af in band_filters.items():
        mono = decode_mono_f32(path, sample_rate=TARGET_SR, max_seconds=max_seconds, af=af)
        rms = compute_rms(mono, step=2)
        results[label] = round(lin_to_db(rms), 2)
    return results


FOUR_BAND_FILTERS: Dict[str, str] = {
    "sub_bass_20_250hz": "highpass=f=20,lowpass=f=250",
    "low_mid_250_800hz": "highpass=f=250,lowpass=f=800",
    "vocal_band_800_3500hz": "highpass=f=800,lowpass=f=3500",
    "air_cymbals_3500_16000hz": "highpass=f=3500,lowpass=f=16000",
}


def analyze_stereo_arrays(
    left: Sequence[float],
    right: Sequence[float],
    band_db: Dict[str, float],
    step: int = 1,
) -> SignalMetrics:
    n = min(len(left), len(right))
    if n == 0:
        raise ValueError("Decoded audio buffer is empty.")

    peak = 0.0
    sum_sq = 0.0
    clipped = 0
    mid_sq = 0.0
    side_sq = 0.0
    sum_ll = 0.0
    sum_rr = 0.0
    sum_lr = 0.0
    count = 0

    for i in range(0, n, step):
        l = left[i]
        r = right[i]
        al = abs(l)
        ar = abs(r)
        if al > peak:
            peak = al
        if ar > peak:
            peak = ar
        if al >= 0.995 or ar >= 0.995:
            clipped += 1
        sum_sq += 0.5 * (l * l + r * r)
        m = 0.5 * (l + r)
        s = 0.5 * (l - r)
        mid_sq += m * m
        side_sq += s * s
        sum_ll += l * l
        sum_rr += r * r
        sum_lr += l * r
        count += 1

    rms = math.sqrt(sum_sq / max(1, count))
    peak_db = lin_to_db(peak)
    rms_db = lin_to_db(rms)
    crest_db = peak_db - rms_db
    clip_pct = (clipped / max(1, count)) * 100.0
    denom = math.sqrt(sum_ll * sum_rr)
    corr = (sum_lr / denom) if denom > 1e-12 else 1.0
    corr = max(-1.0, min(1.0, corr))
    ms_total = max(1e-12, mid_sq + side_sq)
    mid_pct = (mid_sq / ms_total) * 100.0
    side_pct = (side_sq / ms_total) * 100.0

    # Convert per-band dBFS RMS to relative linear energy share (%)
    energies = {k: (db_to_lin(v) ** 2) for k, v in band_db.items()}
    e_total = max(1e-12, sum(energies.values()))
    bands_pct = {k: round((v / e_total) * 100.0, 1) for k, v in energies.items()}

    return SignalMetrics(
        peak_dbfs=round(peak_db, 2),
        rms_dbfs=round(rms_db, 2),
        crest_factor_db=round(crest_db, 2),
        clipped_pct=round(clip_pct, 3),
        stereo_correlation=round(corr, 3),
        mid_energy_pct=round(mid_pct, 1),
        side_energy_pct=round(side_pct, 1),
        bands_pct=bands_pct,
        bands_rms_dbfs=band_db,
    )


def inspect_track(path: Path, max_seconds: Optional[float] = 90.0) -> InspectReport:
    info = probe_audio(path)
    left, right = decode_stereo_f32(path, sample_rate=TARGET_SR, max_seconds=max_seconds)
    step = max(1, len(left) // 350_000)
    b_db = band_rms_dbfs(path, FOUR_BAND_FILTERS, max_seconds=max_seconds)
    metrics = analyze_stereo_arrays(left, right, b_db, step=step)

    score = 100
    warnings: List[str] = []

    if info.channels < 2 or metrics.side_energy_pct < 0.5:
        score -= 22
        warnings.append(
            "Mono or dual-mono source detected (side energy < 0.5%). Missing stereo panning cues increase vocal/instrument bleed."
        )
    if info.sample_rate < 44100:
        score -= 12
        warnings.append(
            f"Sample rate is {info.sample_rate} Hz (< 44.1 kHz). High-frequency cymbal/vocal separation will lose detail."
        )
    if info.bitrate_kbps is not None and info.bitrate_kbps < 160 and info.codec_name not in ("pcm_s16le", "pcm_s24le", "flac"):
        score -= 14
        warnings.append(
            f"Low lossy bitrate ({info.bitrate_kbps} kbps {info.codec_name}). Expect metallic high-frequency swish after stem splitting."
        )
    if metrics.clipped_pct > 0.25:
        score -= 15
        warnings.append(
            f"Hard clipping detected ({metrics.clipped_pct:.2f}% samples >= -0.04 dBFS). Brickwall limiting smears drums into guitars/vocals."
        )
    if metrics.crest_factor_db < 7.5:
        score -= 8
        warnings.append(
            f"Low crest factor ({metrics.crest_factor_db:.1f} dB). Heavily compressed masters tend to couple kick and sub-bass."
        )
    if metrics.bands_pct.get("air_cymbals_3500_16000hz", 0.0) < 1.5:
        warnings.append(
            "Very little energy above 3.5 kHz — check whether the source was transcoded from a low-bandwidth rip."
        )

    return InspectReport(
        probe=info,
        metrics=metrics,
        readiness_score=max(20, min(100, score)),
        warnings=warnings,
    )


def estimate_lag_samples(
    ref_mono: Sequence[float],
    test_mono: Sequence[float],
    sample_rate: int = TARGET_SR,
    max_lag_ms: float = 90.0,
) -> Tuple[int, float]:
    """Find the sample offset that best aligns `test_mono` to `ref_mono`.

    Returns `(lag_samples, best_corr)` where positive lag means `test_mono` is delayed
    relative to `ref_mono` (common with MP3 encoder padding: ~26–50 ms).
    Uses a fast coarse search (decimated by 8x) followed by a fine sample-level search.
    """
    n = min(len(ref_mono), len(test_mono))
    # Use first 12 seconds (or available audio) for fast alignment
    window = min(n, int(sample_rate * 12))
    max_lag = min(int(sample_rate * max_lag_ms / 1000.0), window // 4)
    if max_lag <= 0 or window < 2048:
        return 0, 0.0

    # Coarse search at 8x decimation
    dec = 8
    ref_c = ref_mono[:window:dec]
    test_c = test_mono[:window:dec]
    max_lag_c = max(1, max_lag // dec)
    len_c = min(len(ref_c), len(test_c))
    start_c = max_lag_c
    end_c = len_c - max_lag_c

    best_lag_c = 0
    best_dot_c = -1e30
    for lag in range(-max_lag_c, max_lag_c + 1):
        dot = 0.0
        for i in range(start_c, end_c):
            dot += ref_c[i] * test_c[i + lag]
        if dot > best_dot_c:
            best_dot_c = dot
            best_lag_c = lag

    # Fine search around coarse peak (+/- 24 samples) at full sample rate
    center = best_lag_c * dec
    fine_lo = max(-max_lag, center - 24)
    fine_hi = min(max_lag, center + 24)
    start_f = max_lag
    end_f = min(window - max_lag, start_f + sample_rate * 4)

    best_lag = center
    best_corr = -1.0
    ref_sq = 0.0
    for i in range(start_f, end_f, 2):
        ref_sq += ref_mono[i] * ref_mono[i]

    for lag in range(fine_lo, fine_hi + 1):
        dot = 0.0
        test_sq = 0.0
        for i in range(start_f, end_f, 2):
            tv = test_mono[i + lag]
            dot += ref_mono[i] * tv
            test_sq += tv * tv
        denom = math.sqrt(ref_sq * test_sq)
        corr = (dot / denom) if denom > 1e-12 else 0.0
        if corr > best_corr:
            best_corr = corr
            best_lag = lag

    return best_lag, round(best_corr, 4)


def audit_four_stems(
    original_path: Path,
    stem_paths: Dict[str, Path],
    max_seconds: Optional[float] = 60.0,
) -> Dict[str, object]:
    """Audit 4 separated stems against the original mix.

    Measures:
    - Individual stem RMS, Peak, Stereo Width, and targeted bleed indicators
      (e.g. vocals <120 Hz sub-rumble, other >6 kHz cymbal air, bass >1 kHz upper bleed).
    - Summed 4-stem reconstruction null test BEFORE and AFTER automatic MP3/codec lag alignment.
    """
    orig_l, orig_r = decode_stereo_f32(original_path, sample_rate=TARGET_SR, max_seconds=max_seconds)
    stems_lr: Dict[str, Tuple[array.array, array.array]] = {}
    stem_reports: Dict[str, Dict[str, object]] = {}

    min_len = len(orig_l)
    for name in STEM_NAMES:
        p = stem_paths[name]
        l, r = decode_stereo_f32(p, sample_rate=TARGET_SR, max_seconds=max_seconds)
        stems_lr[name] = (l, r)
        min_len = min(min_len, len(l), len(r))
        b_db = band_rms_dbfs(p, FOUR_BAND_FILTERS, max_seconds=max_seconds)
        step = max(1, len(l) // 250_000)
        m = analyze_stereo_arrays(l, r, b_db, step=step)

        # Stem-specific bleed probes
        extra: Dict[str, object] = {}
        if name == "vocals":
            sub_120 = decode_mono_f32(p, sample_rate=TARGET_SR, max_seconds=max_seconds, af="lowpass=f=120")
            sub_db = round(lin_to_db(compute_rms(sub_120, step=2)), 2)
            extra["sub_120hz_rumble_dbfs"] = sub_db
            extra["sub_120hz_below_vocal_rms_db"] = round(sub_db - m.rms_dbfs, 2)
        elif name == "other":
            hi_6k = decode_mono_f32(p, sample_rate=TARGET_SR, max_seconds=max_seconds, af="highpass=f=6000")
            hi_db = round(lin_to_db(compute_rms(hi_6k, step=2)), 2)
            extra["above_6khz_cymbal_air_dbfs"] = hi_db
        elif name == "bass":
            hi_1k = decode_mono_f32(p, sample_rate=TARGET_SR, max_seconds=max_seconds, af="highpass=f=1000")
            hi_db = round(lin_to_db(compute_rms(hi_1k, step=2)), 2)
            extra["above_1khz_upper_energy_dbfs"] = hi_db

        stem_reports[name] = {
            "path": str(p),
            "metrics": asdict(m),
            "bleed_probes": extra,
        }

    # Sum all 4 stems into stereo L/R and mono for null test
    sum_l = array.array("f", [0.0]) * min_len
    sum_r = array.array("f", [0.0]) * min_len
    orig_mono = array.array("f", [0.0]) * min_len
    sum_mono = array.array("f", [0.0]) * min_len

    vl, vr = stems_lr["vocals"]
    dl, dr = stems_lr["drums"]
    bl, br = stems_lr["bass"]
    ol, or_ = stems_lr["other"]

    for i in range(min_len):
        sl = vl[i] + dl[i] + bl[i] + ol[i]
        sr_ = vr[i] + dr[i] + br[i] + or_[i]
        sum_l[i] = sl
        sum_r[i] = sr_
        orig_mono[i] = 0.5 * (orig_l[i] + orig_r[i])
        sum_mono[i] = 0.5 * (sl + sr_)

    def null_test_at_lag(lag: int) -> Tuple[float, float, float]:
        start = max(0, -lag)
        end = min(min_len, min_len - lag)
        orig_sq = 0.0
        sum_sq = 0.0
        diff_sq = 0.0
        cnt = 0
        for i in range(start, end, 2):
            j = i + lag
            ol_v, or_v = orig_l[i], orig_r[i]
            sl_v, sr_v = sum_l[j], sum_r[j]
            dl_v = ol_v - sl_v
            dr_v = or_v - sr_v
            orig_sq += 0.5 * (ol_v * ol_v + or_v * or_v)
            sum_sq += 0.5 * (sl_v * sl_v + sr_v * sr_v)
            diff_sq += 0.5 * (dl_v * dl_v + dr_v * dr_v)
            cnt += 1
        orig_rms = math.sqrt(orig_sq / max(1, cnt))
        sum_rms = math.sqrt(sum_sq / max(1, cnt))
        diff_rms = math.sqrt(diff_sq / max(1, cnt))
        snr_db = lin_to_db(orig_rms / max(1e-12, diff_rms))
        return round(lin_to_db(diff_rms), 2), round(snr_db, 2), round(sum_rms / max(1e-12, orig_rms), 4)

    raw_res_db, raw_snr_db, raw_ratio = null_test_at_lag(0)
    best_lag, best_corr = estimate_lag_samples(orig_mono, sum_mono, sample_rate=TARGET_SR)
    aligned_res_db, aligned_snr_db, aligned_ratio = null_test_at_lag(best_lag)

    # Per-stem energy share across total 4-stem RMS^2
    total_stem_power = 0.0
    stem_powers: Dict[str, float] = {}
    for name in STEM_NAMES:
        rms_lin = db_to_lin(stem_reports[name]["metrics"]["rms_dbfs"])
        p_val = rms_lin * rms_lin
        stem_powers[name] = p_val
        total_stem_power += p_val
    energy_share = {
        name: round((stem_powers[name] / max(1e-12, total_stem_power)) * 100.0, 1)
        for name in STEM_NAMES
    }

    return {
        "original": {
            "probe": asdict(probe_audio(original_path)),
            "rms_dbfs": round(lin_to_db(compute_rms(orig_mono, step=2)), 2),
        },
        "stems": stem_reports,
        "stem_energy_share_pct": energy_share,
        "null_test": {
            "unaligned_residual_dbfs": raw_res_db,
            "unaligned_reconstruction_snr_db": raw_snr_db,
            "detected_lag_samples": best_lag,
            "detected_lag_ms": round(best_lag * 1000.0 / TARGET_SR, 2),
            "aligned_correlation": best_corr,
            "aligned_residual_dbfs": aligned_res_db,
            "aligned_reconstruction_snr_db": aligned_snr_db,
            "energy_conservation_ratio": aligned_ratio,
        },
    }


def render_custom_wav_mix(
    stem_paths: Dict[str, Path],
    gains: Dict[str, float],
    output_path: Path,
    headroom_dbfs: float = -1.0,
    max_seconds: Optional[float] = None,
) -> Dict[str, object]:
    """Sum 4 stems with custom linear gains, apply peak-safe headroom protection, and write 16-bit PCM WAV."""
    decoded: Dict[str, Tuple[array.array, array.array]] = {}
    max_len = 0
    for name in STEM_NAMES:
        if gains.get(name, 0.0) <= 0.0:
            continue
        l, r = decode_stereo_f32(stem_paths[name], sample_rate=TARGET_SR, max_seconds=max_seconds)
        decoded[name] = (l, r)
        max_len = max(max_len, len(l), len(r))

    if max_len == 0:
        raise ValueError("All stems are muted (gain <= 0). Nothing to render.")

    mix_l = array.array("f", [0.0]) * max_len
    mix_r = array.array("f", [0.0]) * max_len

    for name, (l, r) in decoded.items():
        g = float(gains[name])
        n = min(len(l), len(r))
        for i in range(n):
            mix_l[i] += l[i] * g
            mix_r[i] += r[i] * g

    raw_peak = 0.0
    clipped_before = 0
    for i in range(max_len):
        al = abs(mix_l[i])
        ar = abs(mix_r[i])
        if al > raw_peak:
            raw_peak = al
        if ar > raw_peak:
            raw_peak = ar
        if al >= 1.0 or ar >= 1.0:
            clipped_before += 1

    ceiling = db_to_lin(headroom_dbfs)
    scale = (ceiling / raw_peak) if raw_peak > ceiling else 1.0
    attenuation_db = round(lin_to_db(scale), 2)

    # Encode 16-bit signed PCM stereo WAV
    pcm = array.array("h")
    final_peak = 0.0
    sum_sq = 0.0
    for i in range(max_len):
        lv = max(-1.0, min(1.0, mix_l[i] * scale))
        rv = max(-1.0, min(1.0, mix_r[i] * scale))
        final_peak = max(final_peak, abs(lv), abs(rv))
        sum_sq += 0.5 * (lv * lv + rv * rv)
        pcm.append(int(round(lv * 32767.0)))
        pcm.append(int(round(rv * 32767.0)))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(TARGET_SR)
        wf.writeframes(pcm.tobytes())

    return {
        "output_path": str(output_path),
        "duration_sec": round(max_len / TARGET_SR, 2),
        "sample_rate": TARGET_SR,
        "bit_depth": 16,
        "gains": gains,
        "raw_peak_dbfs": round(lin_to_db(raw_peak), 2),
        "clipped_samples_prevented": clipped_before,
        "safety_attenuation_db": attenuation_db,
        "final_peak_dbfs": round(lin_to_db(final_peak), 2),
        "final_rms_dbfs": round(lin_to_db(math.sqrt(sum_sq / max(1, max_len))), 2),
    }
