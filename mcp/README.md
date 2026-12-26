# stem-split-qa MCP Server (Stdio)

Local, offline, read-only Model Context Protocol (MCP) server wrapping the `stem-split-qa` audio separation quality checks for Claude Code, Cursor, Claude Desktop, Windsurf, and other MCP clients.

## Tools Exposed

1. **`inspect_audio_track`**: Pre-separation source audio/video check (readiness score 0–100, peak/RMS/crest dBFS, clipped %, Mid/Side energy, L/R phase correlation, 4-band spectral balance, warnings).
2. **`audit_four_stems`**: 4-stem null test (`vocals`, `drums`, `bass`, `other` vs. `original`) with automatic two-stage cross-correlation lag alignment to catch LAME MP3 encoder delay (~1,105 samples / 25 ms), per-stem energy share, and bleed probes (`<120 Hz` vocal rumble, `>1 kHz` bass upper bleed, `>6 kHz` cymbal air).
3. **`inspect_wav_headers_and_clipping`**: Pure-Python stdlib (zero FFmpeg required) batch WAV audit for sample-rate/frame-length drift across stems, hard-clipped frame counts, DC offset, and stereo L/R correlation.

## Local Setup (Python >= 3.9, Zero pip Dependencies)

Run directly from PyPI via `uvx` or `pip`:

```bash
pip install stem-split-qa
stem-split-qa-mcp
```

Or directly from a local git clone:

```bash
python3 mcp/server.py
```

## Example MCP Client Configuration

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

Or pointing directly at the cloned repository:

```json
{
  "mcpServers": {
    "stem-split-qa": {
      "command": "python3",
      "args": ["/path/to/stem-split-qa/mcp/server.py"]
    }
  }
}
```

## Companion Online Browser Preview

Need to split a song into 4 stems (`Vocals`, `Drums`, `Bass`, `Other`) without installing local GPU models? Try the 60-second browser preview at [VocalRemover.one Stem Splitter](https://vocalremover.one/stem-splitter?utm_source=mcp_readme&utm_medium=mcp&utm_campaign=202612-atomic).
