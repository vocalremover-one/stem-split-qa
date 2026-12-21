# stem-split-qa (Zero-Dependency Rust Crate & CLI)

> **Disclosure:** Built alongside [VocalRemover.one](https://vocalremover.one/?utm_source=cratesio&utm_medium=readme&utm_campaign=stem_split_qa_202612&utm_content=stem-split-qa-rust). This crate uses **zero external dependencies** (Rust `std` only) and audits 16-bit and 24-bit PCM WAV files completely offline.

## Install

```bash
cargo install stem-split-qa
```

## CLI Usage

```bash
stem-split-qa inspect ./master.wav
```

## Library Example

```rust,no_run
use std::path::Path;
use stem_split_qa::inspect_wav;

fn main() -> Result<(), String> {
    let report = inspect_wav(Path::new("master.wav"))?;
    println!(
        "score={}/100 peak={:.2}dBFS clip={:.3}% corr={:.3}",
        report.readiness_score, report.peak_dbfs, report.clipped_pct, report.stereo_correlation
    );
    Ok(())
}
```

## Companion Workflow & References

- [VocalRemover.one 4-Stem Splitter](https://vocalremover.one/stem-splitter?utm_source=cratesio&utm_medium=readme&utm_campaign=stem_split_qa_202612&utm_content=stem-split-qa-rust)
- [EBU R128 Loudness Specification](https://tech.ebu.ch/docs/r/r128.pdf)
- [RIFF WAVE PCM Format Reference](https://mmsp.ece.mcgill.ca/Documents/AudioFormats/WAVE/WAVE.html)
