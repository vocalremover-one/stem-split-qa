"""Unit tests for the zero-dependency stdio MCP server in stem-split-qa."""

from __future__ import annotations

import array
import json
import math
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MCP_ENTRY = REPO_ROOT / "mcp" / "server.py"


def _write_stereo_wav(path: Path, left: list[float], right: list[float], sr: int = 44100) -> None:
    pcm = array.array("h")
    for lv, rv in zip(left, right):
        pcm.append(int(round(max(-1.0, min(1.0, lv)) * 32767.0)))
        pcm.append(int(round(max(-1.0, min(1.0, rv)) * 32767.0)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


class MCPServerTests(unittest.TestCase):
    def _run_rpc(self, requests: list[dict]) -> list[dict]:
        payload = "\n".join(json.dumps(r) for r in requests) + "\n"
        proc = subprocess.run(
            [sys.executable, str(MCP_ENTRY)],
            input=payload,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        return [json.loads(ln) for ln in lines]

    def test_initialize_list_and_call_all_tools(self) -> None:
        sr = 44100
        n = sr  # 1 second
        v = [0.25 * math.sin(2 * math.pi * 880.0 * i / sr) for i in range(n)]
        d = [0.20 * math.sin(2 * math.pi * 120.0 * i / sr) for i in range(n)]
        b = [0.20 * math.sin(2 * math.pi * 70.0 * i / sr) for i in range(n)]
        ol = [0.15 * math.sin(2 * math.pi * 440.0 * i / sr) for i in range(n)]
        or_ = [0.15 * math.sin(2 * math.pi * 554.37 * i / sr + 0.5) for i in range(n)]
        orig_l = [v[i] + d[i] + b[i] + ol[i] for i in range(n)]
        orig_r = [v[i] + d[i] + b[i] + or_[i] for i in range(n)]

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            orig = td / "original.wav"
            vocals = td / "vocals.wav"
            drums = td / "drums.wav"
            bass = td / "bass.wav"
            other = td / "other.wav"
            _write_stereo_wav(orig, orig_l, orig_r, sr)
            _write_stereo_wav(vocals, v, v, sr)
            _write_stereo_wav(drums, d, d, sr)
            _write_stereo_wav(bass, b, b, sr)
            _write_stereo_wav(other, ol, or_, sr)

            responses = self._run_rpc(
                [
                    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {
                            "name": "inspect_wav_headers_and_clipping",
                            "arguments": {"paths": [str(vocals), str(drums), str(bass), str(other)]},
                        },
                    },
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {
                            "name": "inspect_audio_track",
                            "arguments": {"path": str(orig), "max_seconds": 1.0},
                        },
                    },
                    {
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "tools/call",
                        "params": {
                            "name": "audit_four_stems",
                            "arguments": {
                                "original": str(orig),
                                "vocals": str(vocals),
                                "drums": str(drums),
                                "bass": str(bass),
                                "other": str(other),
                                "max_seconds": 1.0,
                            },
                        },
                    },
                    {
                        "jsonrpc": "2.0",
                        "id": 6,
                        "method": "tools/call",
                        "params": {"name": "nonexistent_tool", "arguments": {}},
                    },
                ]
            )

            self.assertEqual(len(responses), 6)
            self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "stem-split-qa-mcp")
            tool_names = [t["name"] for t in responses[1]["result"]["tools"]]
            self.assertEqual(
                tool_names,
                ["inspect_audio_track", "audit_four_stems", "inspect_wav_headers_and_clipping"],
            )

            wav_res = json.loads(responses[2]["result"]["content"][0]["text"])
            self.assertTrue(wav_res["all_passed"])
            self.assertEqual(len(wav_res["files"]), 4)

            ins_res = json.loads(responses[3]["result"]["content"][0]["text"])
            self.assertGreaterEqual(ins_res["readiness_score"], 85)

            aud_res = json.loads(responses[4]["result"]["content"][0]["text"])
            self.assertGreater(aud_res["null_test"]["aligned_reconstruction_snr_db"], 30.0)

            self.assertEqual(responses[5]["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
