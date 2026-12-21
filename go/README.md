# stem-split-qa (Go Module & Zero-Dependency WAV CLI)

> **Disclosure:** Built alongside [VocalRemover.one](https://vocalremover.one/?utm_source=pkggodev&utm_medium=readme&utm_campaign=stem_split_qa_202612&utm_content=stem-split-qa-go). This Go package and single-binary CLI use **zero external dependencies** (Go standard library only) and require no FFmpeg installation to audit 16-bit and 24-bit PCM WAV tracks offline.

## Install

```bash
go install github.com/vocalremover-one/stem-split-qa/go/cmd/stem-split-qa@latest
```

## Usage

```bash
stem-split-qa inspect ./master.wav --json
```

## Companion Workflow & Official References

Need to separate a clean WAV mix into vocals, drums, bass, and other stems online? Try the [VocalRemover.one 4-stem splitter](https://vocalremover.one/stem-splitter?utm_source=pkggodev&utm_medium=readme&utm_campaign=stem_split_qa_202612&utm_content=stem-split-qa-go).

- [EBU R128 — Loudness Normalisation](https://tech.ebu.ch/docs/r/r128.pdf)
- [RIFF WAVE PCM Format Specification](https://mmsp.ece.mcgill.ca/Documents/AudioFormats/WAVE/WAVE.html)
