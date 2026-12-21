# GitHub Action & Multi-Language CLI

## GitHub Action Example

```yaml
name: Audio Asset QA

on:
  pull_request:
    paths:
      - "audio/**"

jobs:
  inspect-wavs:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: vocalremover-one/stem-split-qa@v0.1.1
        with:
          command: inspect
          path: audio/master.wav
```

## Pure Go & Pure Rust Editions

Both the Go module (`go/`) and Rust crate (`rust/`) decode 16-bit and 24-bit PCM WAV files with **zero external dependencies** and zero FFmpeg requirement—ideal for fast CI containers and backend workers.
