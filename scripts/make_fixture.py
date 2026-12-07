"""Generate the synthetic Facebook export used by tests and dev. Usage: make_fixture.py OUT_DIR"""

import sys
from pathlib import Path

from fbviewer.fixture import make_fixture

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = make_fixture(Path(sys.argv[1]))
    print(f"fixture written to {out}")
