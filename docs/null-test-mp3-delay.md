# 4-Stem Null Test & The 25 ms MP3 Encoder Delay Trap

A naive null test (`original - sum(vocals + drums + bass + other)`) almost always fails when either the source or any stem passed through an MP3 encoder, because LAME/MP3 frames introduce roughly `1105` samples (~`25 ms` at `44.1 kHz`) of leading encoder delay.

## How `stem-split-qa audit` Handles It

1. Measures the **unaligned (lag 0)** residual dBFS and reconstruction SNR.
2. Runs cross-correlation to detect the exact sample offset (`detected_lag_samples` and `detected_lag_ms`).
3. Re-computes the **aligned** residual dBFS, reconstruction SNR, and energy conservation ratio so you measure true separation fidelity rather than codec padding.

```bash
stem-split-qa audit original.wav --stems-dir ./stems/
```
