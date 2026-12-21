# Track Readiness & Clipping Audit

Before feeding a track into a 4-stem splitter (vocals, drums, bass, other), inspecting peak headroom, clipping percentage, crest factor, and stereo correlation immediately predicts whether separation artifacts will occur.

## Command

```bash
stem-split-qa inspect ./mix.wav --json
```

## Warning Thresholds

- **Clipped samples (`> 0.05%`)**: Digital clipping flattens transient peaks and smears harmonic overtones across vocal and cymbal stems.
- **Peak headroom (`> -0.3 dBFS`)**: Leaves almost no margin for inter-sample peaks when re-encoding to MP3/AAC.
- **Negative stereo correlation (`< 0.0`)**: Indicates phase cancellation between left and right channels, which degrades center-panned vocal extraction.

Need to split a clean track into vocals, drums, bass, and other stems online? Try the [VocalRemover.one 4-stem splitter](https://vocalremover.one/stem-splitter?utm_source=readthedocs&utm_medium=docs&utm_campaign=stem_split_qa_202612&utm_content=rtd-readiness).
