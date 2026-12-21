# stem-split-qa Documentation

> **Disclosure:** Built alongside [VocalRemover.one](https://vocalremover.one/?utm_source=readthedocs&utm_medium=docs&utm_campaign=stem_split_qa_202612&utm_content=rtd-overview). Every CLI, library, and GitHub Action documented here runs 100% locally on your own audio files without uploading anything.

`stem-split-qa` is a zero-dependency multi-language audio QA toolkit (Python on PyPI, Go on `pkg.go.dev`, pure Rust on `crates.io`, and a composite GitHub Action) designed to catch clipping, stereo phase issues, bleed, and 25 ms MP3 encoder-delay traps in 4-stem audio separation workflows.

## Quick Install

=== "Python (PyPI)"

    ```bash
    pip install stem-split-qa
    stem-split-qa inspect song.wav
    ```

=== "Go (`pkg.go.dev`)"

    ```bash
    go install github.com/vocalremover-one/stem-split-qa/go/cmd/stem-split-qa@latest
    stem-split-qa inspect song.wav
    ```

=== "Rust (`crates.io`)"

    ```bash
    cargo install stem-split-qa
    stem-split-qa inspect song.wav
    ```

## Core Checks

| Metric | What It Catches | Healthy Baseline |
|---|---|---|
| Peak dBFS & Clipped % | Hard digital clipping before or after stem summing | Peak `<= -1.0 dBFS`, Clipped `0.00%` |
| RMS dBFS & Crest Factor | Over-compressed loudness-war masters that confuse separation models | Crest `>= 6.0 dB` |
| Stereo L/R Correlation | Out-of-phase stereo mixes (`< 0.0`) or mono-collapsed tracks (`~1.0`) | `+0.20` to `+0.90` |
| Lag-Aligned Null Test | False reconstruction failure caused by 20–30 ms MP3 encoder delay | Auto-aligned lag compensated |

## Official Technical References

- [FFmpeg Documentation — Audio Filters & `amix`](https://ffmpeg.org/ffmpeg-filters.html#amix)
- [EBU R128 — Loudness Normalisation and Permitted Maximum Level](https://tech.ebu.ch/docs/r/r128.pdf)
- [Microsoft / IBM RIFF WAVE PCM Format Specification](https://mmsp.ece.mcgill.ca/Documents/AudioFormats/WAVE/WAVE.html)
