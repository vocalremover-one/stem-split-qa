"""End-to-end tests for stem-split-qa using synthetic stereo 4-stem WAV fixtures."""

from __future__ import annotations

import array
import math
import tempfile
import unittest
import wave
from pathlib import Path

from stem_split_qa.dsp import (
    TARGET_SR,
    audit_four_stems,
    inspect_track,
    render_custom_wav_mix,
)


def _write_stereo_wav(path: Path, left: list[float], right: list[float], sr: int = TARGET_SR) -> None:
    pcm = array.array("h")
    for l, r in zip(left, right):
        pcm.append(int(round(max(-1.0, min(1.0, l)) * 32767.0)))
        pcm.append(int(round(max(-1.0, min(1.0, r)) * 32767.0)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


class StemSplitQATests(unittest.TestCase):
    def test_inspect_audit_lag_alignment_and_headroom_mix(self) -> None:
        sr = TARGET_SR
        dur = 2.0
        n = int(sr * dur)
        # Simulate a realistic 35ms codec delay (1543 samples) in the separated stems
        lag = 1543

        v_l, v_r = [], []
        d_l, d_r = [], []
        b_l, b_r = [], []
        o_l, o_r = [], []
        orig_l, orig_r = [], []

        for i in range(n):
            t = i / sr
            v = 0.22 * math.sin(2 * math.pi * 1100.0 * t)
            beat = t % 0.5
            d = 0.28 * math.sin(2 * math.pi * 120.0 * t) * math.exp(-beat * 18.0)
            b = 0.24 * math.sin(2 * math.pi * 80.0 * t)
            ol = 0.16 * math.sin(2 * math.pi * 440.0 * t)
            or_ = 0.16 * math.sin(2 * math.pi * 554.37 * t + 0.7)
            v_l.append(v); v_r.append(v)
            d_l.append(d); d_r.append(d)
            b_l.append(b); b_r.append(b)
            o_l.append(ol); o_r.append(or_)
            orig_l.append(v + d + b + ol)
            orig_r.append(v + d + b + or_)

        def shift(buf: list[float]) -> list[float]:
            return [0.0] * lag + buf[:-lag]

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            orig = td / "original.wav"
            stems = {
                "vocals": td / "vocals.wav",
                "drums": td / "drums.wav",
                "bass": td / "bass.wav",
                "other": td / "other.wav",
            }
            _write_stereo_wav(orig, orig_l, orig_r)
            _write_stereo_wav(stems["vocals"], shift(v_l), shift(v_r))
            _write_stereo_wav(stems["drums"], shift(d_l), shift(d_r))
            _write_stereo_wav(stems["bass"], shift(b_l), shift(b_r))
            _write_stereo_wav(stems["other"], shift(o_l), shift(o_r))

            ins = inspect_track(orig, max_seconds=2.0)
            self.assertGreaterEqual(ins.readiness_score, 85)
            self.assertGreater(ins.metrics.side_energy_pct, 1.0)

            aud = audit_four_stems(orig, stems, max_seconds=2.0)
            nt = aud["null_test"]
            self.assertLessEqual(abs(nt["detected_lag_samples"] - lag), 2)
            self.assertGreater(nt["aligned_reconstruction_snr_db"], 30.0)
            self.assertGreater(
                nt["aligned_reconstruction_snr_db"],
                nt["unaligned_reconstruction_snr_db"] + 15.0,
            )

            out_wav = td / "hot_mix.wav"
            mix = render_custom_wav_mix(
                stems,
                gains={"vocals": 1.6, "drums": 1.6, "bass": 1.6, "other": 1.6},
                output_path=out_wav,
                headroom_dbfs=-1.0,
            )
            self.assertTrue(out_wav.exists())
            self.assertGreater(mix["clipped_samples_prevented"], 0)
            self.assertLessEqual(mix["final_peak_dbfs"], -0.95)


if __name__ == "__main__":
    unittest.main()
