#!/usr/bin/env python3
"""Standalone entrypoint for the stem-split-qa stdio MCP Server."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from stem_split_qa.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()
