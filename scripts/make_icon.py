"""Rebuild src/posture_checker/assets/hunch.ico (spec Stage 2 app icon, I2).

Run from the repo folder:  uv run python scripts/make_icon.py

The pixels come from ``posture_checker.icon.ico_bytes``, which draws the dot
from geometry alone; no camera, image library or file is read.
"""

from __future__ import annotations

import sys

from posture_checker import icon


def main() -> int:
    path = icon.ICON_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(icon.ico_bytes())
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
