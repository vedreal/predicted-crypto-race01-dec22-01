"""Sandbox entrypoint for predicted-crypto-race-01 (program/v1, stdlib only).

The grading sandbox runs offline with no environment secrets. This program's
only job is to copy the bind-by-receipt file PREDICTED.json from the repository
root to /output/PREDICTED.json, byte for byte, so the house verifier can read
the signed predicted.gg window snapshot for the bound agent. Live trading runs
outside the sandbox from bot.py on the entrant's own machine.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    src = bot_dir / "PREDICTED.json"
    dst = output_dir / "PREDICTED.json"
    try:
        # Byte-identical copy: the sandbox runs this twice and compares output.
        shutil.copyfile(src, dst)
    except OSError as exc:
        print(f"PREDICTED.json could not be copied from {bot_dir}: {exc}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
