# stem-split-qa

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25512922.svg)](https://doi.org/10.5281/zenodo.25512922) [![PyPI](https://img.shields.io/pypi/v/stem-split-qa.svg)](https://pypi.org/project/stem-split-qa/) [![Crates.io](https://img.shields.io/crates/v/stem-split-qa.svg)](https://crates.io/crates/stem-split-qa) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

English | [Español](./README.es.md)

A zero-dependency Python + FFmpeg CLI for auditing **4-stem audio separation** (`vocals`, `drums`, `bass`, `other`) before you drop the stems into a DAW, DJ deck, or practice loop — and for rendering clipping-safe custom 16-bit PCM WAV mixes.

Most stem-splitting bugs do not show up until it is too late:
- You run a quick `original - sum(4 stems)` null test on MP3 exports and get a scary `-2.5 dB` SNR — only to realize later it was a **25 ms LAME MP3 encoder delay**, not model failure.
- You solo the vocals stem on headphones and it sounds clean, then play it on a PA subwoofer and hear `-27 dBFS` of `<120 Hz` rumble leaking underneath.
- You mute bass for a bassless practice track, nudge drums up by `+2.5 dB` so the kick feels right again, and naive PCM summing silently hard-clips nearly two thousand samples in the chorus.

`stem-split-qa` catches those three problems in one small CLI with **no NumPy, no PyTorch, no pip dependency tree** — just Python 3.9+ and `ffmpeg`/`ffprobe`.

> **Don't have separated stems yet?** This CLI audits and mixes stems you already split (from Demucs, HTDemucs, BS-RoFormer, UVR, or any online splitter). If you want to split a song into 4 stems (`Vocals`, `Drums`, `Bass`, `Other`) in the browser first with a 60-second preview, you can run it on [VocalRemover.one Stem Splitter](https://vocalremover.one/stem-splitter) and feed the downloaded stems straight into this tool.

---

## Install

Requires **Python 3.9+** and **`ffmpeg` / `ffprobe`** on your `PATH`.

```bash
git clone https://github.com/vocalremover-one/stem-split-qa.git stem-split-qa
cd stem-split-qa
pip install -e .
```

Or run directly without installing:

```bash
PYTHONPATH=src python3 -m stem_split_qa.cli --help
```

---

## Real-World Walkthrough (Measured Output, No Cherry-Picking)

Every chart and terminal block below was generated on a real 94.8-second stereo mix (`original.mp3`, 44.1 kHz, 256 kbps) and its four separated stems (`vocals.mp3`, `drums.mp3`, `bass.mp3`, `other.mp3`).

### 1. Catching the MP3 Encoder-Delay Trap in 4-Stem Null Tests (`audit`)

```bash
stem-split-qa audit \
  --original original.mp3 \
  --vocals vocals.mp3 \
  --drums drums.mp3 \
  --bass bass.mp3 \
  --other other.mp3
```

Actual output:

```text
Original:           original.mp3 (RMS -12.48 dBFS)

Stem         Share       RMS      Peak    Mid%  L/R Corr  Notes
----------------------------------------------------------------------------------
vocals       37.1%  -17.39dB   -0.64dB   93.1%     0.862  <120Hz rumble: -27.56 dBFS (-10.17 dB rel)
drums        22.0%  -19.66dB   -0.60dB   99.2%     0.983  
bass         24.4%  -19.21dB   -4.65dB   99.7%     0.996  >1kHz upper: -55.26 dBFS
other        16.4%  -20.93dB   -0.95dB   74.7%     0.494  >6kHz air: -49.42 dBFS

Reconstruction Null Test (sum(4 stems) vs original):
  Unaligned (lag 0):   Residual -9.62 dBFS | Reconstruction SNR -2.56 dB
  Auto-aligned:        Lag 1105 samples (25.06 ms) | Corr 0.999
  Aligned result:      Residual -30.58 dBFS | Reconstruction SNR 18.4 dB | Energy ratio 0.9178
```

![Null-Test Trap: MP3 Encoder Padding Before vs After Lag Alignment](assets/01-null-test-mp3-delay.svg)

**What is actually happening here:**
- When separated stems are re-encoded to MP3 (LAME), the encoder prepends a standard **1,105-sample (`25.06 ms` at 44.1 kHz)** delay.
- If you subtract `sum(stems)` from `original` at sample index `0`, the two waveforms are shifted by a quarter-beat of phase and produce a huge `-9.62 dBFS` error (`-2.56 dB` SNR).
- `stem-split-qa audit` runs a two-stage cross-correlation lag search (8x coarse scan followed by sample-accurate fine alignment), locks onto `+1105 samples` (`r = 0.999`), and reveals the real reconstruction residual: **`-30.58 dBFS` (`+18.4 dB` SNR)**.

---

### 2. Per-Stem Spectral Footprint & Stereo Field Width

![Real 4-Stem Spectral Footprint and Mid/Side Stereo Geometry](assets/02-four-stem-energy-stereo-map.svg)

Looking at the numbers side by side immediately explains three common listening surprises:
1. **`bass` (`99.7% Mid`) and `drums` (`99.2% Mid`) sit dead-center**, which is why classic Mid-Side (`L − R`) vocal removers destroy kick and bass whenever they try to cancel a centered vocal.
2. **`other` carries almost all the stereo width (`25.3% Side`, `L/R Corr 0.494`)**. When a song has wide stereo vocal reverb, that reverb tail naturally lands inside `other` rather than `vocals`.
3. **`vocals` still holds `-27.56 dBFS` below `120 Hz`** (`-10.17 dB` relative to the vocal RMS). On laptop speakers you will never hear it; on a club PA or studio sub, always put a gentle `100–120 Hz` high-pass filter on an extracted acapella.

---

### 3. Pre-Separation Source Check (`inspect`)

Run this *before* spending GPU time or credits on a questionable file:

```bash
stem-split-qa inspect original.mp3
```

```text
File:               original.mp3
Format:             mp3 | 44100 Hz | 2ch | 94.78s | 256 kbps
Readiness Score:    100 / 100
Loudness:           Peak 0.23 dBFS | RMS -12.18 dBFS | Crest 12.42 dB | Clipped 0.02%
Stereo Geometry:    L/R Corr 0.867 | Mid 93.3% / Side 6.7%
4-Band Energy:
  - sub_bass_20_250hz           65.1%  (-11.34 dBFS)
  - low_mid_250_800hz           26.7%  (-15.21 dBFS)
  - vocal_band_800_3500hz        6.7%  (-21.19 dBFS)
  - air_cymbals_3500_16000hz     1.4%  (-28.07 dBFS)
Warnings:
  ! Very little energy above 3.5 kHz — check whether the source was transcoded from a low-bandwidth rip.
```

Notice the `Peak 0.23 dBFS` reading: even a clean commercial MP3 routinely produces slight inter-sample overs above `0 dBFS` upon floating-point decode. Add `--json` to pipe `inspect`, `audit`, or `mix` into CI scripts or batch notebooks.

---

### 4. Clipping-Safe Custom 4-Stem WAV Mixing (`mix`)

Why not just run `ffmpeg -filter_complex amix=inputs=4`?
- By default, FFmpeg's `amix` divides every input by `4` (`-12 dB`), making your backing track way too quiet.
- If you disable normalization (`normalize=0`) and boost drums or bass by even `+1.5` to `+2.5 dB`, loud choruses silently slam into `±1.0` and hard-clip in 16-bit PCM.

`stem-split-qa mix` sums in 32-bit float, measures the true sample peak across the full track, and only attenuates uniformly if the sum exceeds your ceiling (default **`-1.0 dBFS`**):

```bash
stem-split-qa mix \
  --vocals vocals.mp3 --drums drums.mp3 --bass bass.mp3 --other other.mp3 \
  --vocals-gain 1.05 --drums-gain 1.33 --bass-gain 0 --other-gain 1.05 \
  --headroom -1.0 \
  -o bassless-practice.wav
```

```text
Wrote WAV:          bassless-practice.wav (30.0s, 44100 Hz, 16-bit stereo)
Stem Gains:         vocals=1.05 drums=1.33 bass=0.0 other=1.05
Headroom Guard:     Raw peak 1.69 dBFS -> Final peak -1.0 dBFS (attenuation -2.69 dB, clipped samples prevented: 1876)
Final RMS:          -17.19 dBFS
```

![Headroom Guard: Naive Hot Sum vs Peak-Protected 16-bit WAV](assets/03-headroom-guard-comparison.svg)

---

## Ready-to-Use 4-Stem Mix Presets

Every preset can be run directly via `--preset <name>` and overridden with `--vocals-gain`, `--drums-gain`, `--bass-gain`, or `--other-gain`:

| Preset | Gains (`V / D / B / O`) | Typical Use | Practical Mixing Note |
| --- | --- | --- | --- |
| `instrumental` | `0 / 1.0 / 1.0 / 1.0` | Cover recording & karaoke | Check quiet choruses for wide stereo vocal reverb tails left inside `other`. |
| `acapella` | `1.0 / 0 / 0 / 0` | DJ mashups & vocal study | High-pass at `100–120 Hz` in your DAW/DJ deck if `audit` flags `<120 Hz` rumble. |
| `drumless` | `1.0 / 0 / 1.12 / 1.0` | Drummer play-along | Nudging bass up `+1 dB` (`1.12`) makes the groove far easier to lock onto without drums. |
| `bassless` | `1.0 / 1.12 / 0 / 1.0` | Bassist practice | Muting bass often thins out the kick fundamental; `+1 dB` on drums restores punch. |
| `harmony-guide` | `0.25 / 1.0 / 1.0 / 1.0` | Live rehearsal / choir cues | Keeping vocals at `-12 dB` (`0.25`) preserves pitch and entrance cues without competing with you. |
| `rhythm-section` | `0 / 1.0 / 1.0 / 0` | Guitar / keys jamming | Clean pocket of just drums + bass for practicing chord voicings and solos. |

Example:

```bash
stem-split-qa mix \
  --vocals vocals.mp3 --drums drums.mp3 --bass bass.mp3 --other other.mp3 \
  --preset drumless \
  -o drumless-playalong.wav
```

---

## Field Notes: 6 Things That Actually Ruin a 4-Stem Split

Notes accumulated from running real mixes through 4-stem separation and auditing the output:

1. **Dual-mono files disguised as stereo.** Many ripped tracks report `2 channels` in `ffprobe`, but `L == R` (`side_energy_pct < 0.5%`). Without stereo panning cues, vocal/guitar separation degrades sharply. Check `inspect` first.
2. **Double lossy compression.** Splitting a `128 kbps` YouTube rip and re-exporting stems to MP3 creates metallic high-frequency swish above `6 kHz` (especially on cymbals). Feed WAV/FLAC/320k when you have it, and export your custom mix to WAV.
3. **Forgetting encoder delay in evaluation scripts.** Comparing a WAV original against MP3 stems (or two differently encoded MP3s) without lag alignment invalidates SDR/null-test numbers by 15–20 dB.
4. **Assuming "zero vocal" means zero reverb.** Standard 4-stem models separate the dry lead voice cleanly, while wide stereo hall/plate reverb can partially stay in `other`. In a full backing track with a live singer over it, that faint tail is usually completely masked.
5. **Judging isolated bass on laptop speakers.** Laptop drivers roll off sharply below `150 Hz`. Always check `bass` and `bassless` mixes on headphones or monitors.
6. **Boosting stems without a headroom ceiling.** Commercial masters already sit near `-0.3 dBFS`. Even a `+1 dB` bump on drums or bass pushes chorus peaks over `0 dBFS` unless you guard headroom before quantizing to 16-bit PCM.

---

## MCP Server (Claude Code / Cursor / Claude Desktop)

`stem-split-qa` includes a zero-dependency, read-only stdio **Model Context Protocol (MCP)** server (`mcp/server.py` or `stem-split-qa-mcp` from PyPI) exposing three offline audio QA tools:

- `inspect_audio_track` — pre-separation readiness score, peak/RMS/crest, Mid/Side stereo geometry, and 4-band energy balance.
- `audit_four_stems` — 4-stem null test with automatic LAME MP3 encoder-delay alignment (`~1,105 samples / 25 ms`) and bleed probes.
- `inspect_wav_headers_and_clipping` — pure-Python stdlib WAV batch audit (no FFmpeg required) for sample-rate/frame drift, clipping, DC offset, and stereo phase.

```json
{
  "mcpServers": {
    "stem-split-qa": {
      "command": "uvx",
      "args": ["--from", "stem-split-qa", "stem-split-qa-mcp"]
    }
  }
}
```

## GitHub Action (CI Audio QA)

```yaml
- uses: vocalremover-one/stem-split-qa@v0.1.2
  with:
    command: inspect
    path: ./fixtures/mix.wav
    json: "true"
```

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The test suite synthesizes a stereo 4-stem fixture with an injected `1,543-sample` (`35 ms`) codec delay and verifies `inspect`, lag-aligned `audit` recovery, headroom-guarded `mix` clipping prevention, and the stdio MCP JSON-RPC server end-to-end.

## Related Online Tool

If you want to run browser-based 4-stem separation (`Vocals`, `Drums`, `Bass`, `Other`) with a 60-second preview and custom WAV mix export without setting up local GPU models: <https://vocalremover.one/stem-splitter>

## License

MIT

<!-- mcp-name: io.github.vocalremover-one/stem-split-qa -->
