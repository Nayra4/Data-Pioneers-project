"""Make `import quality...`, `import processing...` work when pytest runs from anywhere.

`pytest` (without -m) does not put the project root on sys.path, only `python -m pytest` does.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
